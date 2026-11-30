"""기기 간 동기화 테스트.

임시 데이터 폴더 두 개로 기준(host)과 맞추기(client) 인스턴스를 한 컴퓨터에 띄워서 확인해요.
지금 쓰는 실제 데이터는 건드리지 않아요. AI 호출은 하지 않아요 (API 키 없는 API 방식으로 두면
질문은 저장되고 답변 작업만 바로 실패해요).

    .venv\\Scripts\\python.exe tests\\test_sync.py
"""
from __future__ import annotations

import json
import os
import secrets
import shutil
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path

APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP))

from studypin import db, library, sync  # noqa: E402

BULK_PINS = 320  # 핀 320개 + 메시지 320개 = 640행 → 500행씩 나눠 받아야 해요


def free_port() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def make_pdf(path: Path, pages: int = 10) -> None:
    import pypdfium2 as pdfium

    pdf = pdfium.PdfDocument.new()
    for _ in range(pages):
        pdf.new_page(595, 842)
    pdf.save(str(path))
    pdf.close()


class Instance:
    """임시 데이터 폴더로 띄운 StudyPin 서버 하나."""

    def __init__(self, data: Path):
        self.data = data
        self.db_path = data / "studypin.db"
        data.mkdir(parents=True, exist_ok=True)
        env = dict(os.environ, STUDYPIN_DATA=str(data), PYTHONIOENCODING="utf-8")
        self.proc = subprocess.Popen([sys.executable, str(APP / "app.py"), "--server"], cwd=str(APP), env=env,
                                     stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        url = self.proc.stdout.readline().decode("utf-8").strip()
        if "/?t=" not in url:
            raise RuntimeError(f"서버를 띄우지 못했어요: {url!r}")
        self.base, self.token = url.split("/?t=")

    def api(self, path: str, body: dict | None = None, ok_only: bool = True):
        data = json.dumps(body).encode("utf-8") if body is not None else None
        req = urllib.request.Request(self.base + path, data=data, method="POST" if data is not None else "GET",
                                     headers={"X-StudyPin-Token": self.token, "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return r.status, json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            if ok_only:
                raise AssertionError(f"{path} -> {e.code} {e.read()[:300]!r}")
            return e.code, json.loads(e.read().decode("utf-8") or "{}")

    def get(self, path):
        return self.api(path)[1]

    def post(self, path, body=None):
        return self.api(path, body if body is not None else {})[1]

    def rows(self, sql: str, params: tuple = ()) -> list[dict]:
        con = sqlite3.connect(f"file:{self.db_path}?mode=ro", uri=True, timeout=10)
        con.row_factory = sqlite3.Row
        try:
            return [dict(r) for r in con.execute(sql, params).fetchall()]
        finally:
            con.close()

    def pin_id(self, uid: str) -> int:
        return self.rows("SELECT id FROM pins WHERE uid=?", (uid,))[0]["id"]

    def pin_uid(self, pin_id: int) -> str:
        return self.rows("SELECT uid FROM pins WHERE id=?", (pin_id,))[0]["uid"]

    def snapshot(self) -> dict:
        return {
            "pins": sorted((r["uid"], r["status"], r["deleted"], r["title"], r["page"])
                           for r in self.rows("SELECT * FROM pins")),
            "messages": sorted((r["uid"], r["pin_uid"], r["role"], r["content"])
                               for r in self.rows("SELECT * FROM messages")),
            "notes": sorted((r["uid"], r["deleted"]) for r in self.rows("SELECT * FROM notes")),
            "documents": sorted((r["id"], r["last_page"], r["max_page"]) for r in self.rows("SELECT * FROM documents")),
        }

    def stop(self):
        if self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(10)
            except subprocess.TimeoutExpired:
                self.proc.kill()
        if self.proc.stdout:
            self.proc.stdout.close()


class SyncTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="sp_sync_test_"))
        lib = cls.tmp / "lib"
        lib.mkdir()
        pdf = lib / "테스트 교안.pdf"
        make_pdf(pdf)
        cls.doc_id = library.hash_file(pdf)

        # 기준 컴퓨터 DB에 미리 많은 변경을 넣어 둬요 (나눠 받기 확인용)
        host_data = cls.tmp / "sp_host"
        host_data.mkdir()
        db.init(host_data / "studypin.db")
        db.upsert_document(cls.doc_id, str(pdf), pdf.stem, 10)
        with db.transaction():
            for i in range(BULK_PINS):
                p = db.create_pin(cls.doc_id, i % 10, 0.1, 0.1, f"bulk {i}")
                db.add_message(p["id"], "user", f"bulk question {i}")
        db.close()

        cls.port = free_port()
        cls.host = Instance(host_data)
        cls.client = Instance(cls.tmp / "sp_client")
        common = {"library_dir": str(lib), "backend": "api", "api_key": ""}
        cls.host.post("/api/settings", dict(common, sync_role="host", sync_port=cls.port, device_name="맥미니"))
        cls.key = cls.host.post("/api/sync/new_key")["key"]
        cls.client.post("/api/settings", dict(common, sync_role="client", sync_host=f"127.0.0.1:{cls.port}",
                                              sync_key=cls.key, device_name="그램"))
        cls.host.get("/api/library")
        cls.client.get("/api/library")

    @classmethod
    def tearDownClass(cls):
        for inst in (getattr(cls, "client", None), getattr(cls, "host", None)):
            if inst:
                inst.stop()
        db.close()
        shutil.rmtree(cls.tmp, ignore_errors=True)

    # ---- 도우미
    def sync(self) -> dict:
        r = self.client.post("/api/sync/now")
        self.assertTrue(r["result"]["ok"], r["result"])
        return r["result"]

    def new_pin(self, inst: Instance, question: str, page: int = 1) -> str:
        r = inst.post("/api/pins", {"doc_id": self.doc_id, "page": page, "x": 0.5, "y": 0.5, "question": question})
        return inst.pin_uid(r["pin"]["id"])

    def assert_same(self):
        self.assertEqual(self.host.snapshot(), self.client.snapshot())

    def signed(self, method: str, path: str, body: bytes = b"", key: str | None = None, ts: int | None = None,
               dev: str = "0" * 32, sig: str | None = None, nonce: str | None = None):
        ts = str(int(time.time()) if ts is None else ts)
        nonce = nonce or secrets.token_hex(16)
        sig = sig or sync.sign(key or self.key, method, path, ts, body, nonce)
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", data=body if method == "POST" else None,
                                     method=method, headers={"X-SP-Device": dev, "X-SP-Time": ts, "X-SP-Nonce": nonce,
                                                             "X-SP-Sign": sig})
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                return r.status, json.loads(r.read()), sig, ts, nonce
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read() or b"{}"), sig, ts, nonce

    # ---- 테스트 (번호 순서대로 실행돼요)
    def test_01_first_sync_pages_all_changes(self):
        res = self.sync()
        self.assertGreaterEqual(res["recv"], BULK_PINS * 2)  # 핀 + 메시지 (500행씩 나눠서)
        pins = self.client.get(f"/api/doc?id={self.doc_id}&pins_only=1")["pins"]
        self.assertEqual(len(pins), BULK_PINS)
        self.assertEqual(len(self.client.rows("SELECT * FROM messages")), BULK_PINS)
        self.assert_same()

    def test_02_both_sides_merge_without_duplicates(self):
        a = self.new_pin(self.host, "기준 컴퓨터에서 만든 질문")
        b = self.new_pin(self.client, "그램에서 만든 질문")
        self.sync()
        for inst in (self.host, self.client):
            for uid, q in ((a, "기준 컴퓨터에서 만든 질문"), (b, "그램에서 만든 질문")):
                msgs = inst.get(f"/api/pins/{inst.pin_id(uid)}")["messages"]
                self.assertEqual([m["content"] for m in msgs], [q])
            dup = inst.rows("SELECT uid FROM pins GROUP BY uid HAVING COUNT(*) > 1")
            self.assertEqual(dup, [])
            dup = inst.rows("SELECT uid FROM messages GROUP BY uid HAVING COUNT(*) > 1")
            self.assertEqual(dup, [])
        self.assert_same()
        type(self).pin_a, type(self).pin_b = a, b

    def test_03_idempotent(self):
        before = self.host.snapshot()
        res = self.sync()
        self.assertEqual((res["recv"], res["sent"]), (0, 0))
        res = self.sync()
        self.assertEqual((res["recv"], res["sent"]), (0, 0))
        self.assertEqual(self.host.snapshot(), before)
        self.assert_same()
        # 같은 변경 묶음 전체를 기준 컴퓨터에 두 번 더 보내도 아무것도 바뀌지 않아요
        db.init(self.client.db_path)
        batch = sync.changes_since(0, limit=100000)
        dev = db.device_id()
        db.close()
        body = json.dumps({"from": dev, "from_name": "그램", "changes": batch, "since": 10 ** 9}).encode("utf-8")
        for _ in range(2):
            status, out, *_ = self.signed("POST", "/sync/exchange", body, dev=dev)
            self.assertEqual(status, 200, out)
            self.assertEqual(out["applied"], 0)
        self.assertEqual(self.host.snapshot(), before)

    def test_04_status_propagates_and_later_change_wins(self):
        a, b = self.pin_a, self.pin_b
        self.host.post(f"/api/pins/{self.host.pin_id(a)}/status", {"status": "resolved"})
        self.sync()
        self.assertEqual(self.client.rows("SELECT status FROM pins WHERE uid=?", (a,))[0]["status"], "resolved")
        # 양쪽에서 다르게 바꾸면 더 나중에 바꾼 쪽이 이겨요
        self.host.post(f"/api/pins/{self.host.pin_id(b)}/status", {"status": "resolved"})
        time.sleep(0.05)
        self.client.post(f"/api/pins/{self.client.pin_id(b)}/status", {"status": "open"})
        self.sync()
        for inst in (self.host, self.client):
            self.assertEqual(inst.rows("SELECT status FROM pins WHERE uid=?", (b,))[0]["status"], "open")
        self.client.post(f"/api/pins/{self.client.pin_id(b)}/status", {"status": "open"})
        time.sleep(0.05)
        self.host.post(f"/api/pins/{self.host.pin_id(b)}/status", {"status": "resolved"})
        self.sync()
        for inst in (self.host, self.client):
            self.assertEqual(inst.rows("SELECT status FROM pins WHERE uid=?", (b,))[0]["status"], "resolved")
        self.assert_same()

    def test_05_delete_propagates_and_stays_deleted(self):
        a = self.pin_a
        host_id = self.host.pin_id(a)
        self.client.post(f"/api/pins/{self.client.pin_id(a)}/delete")
        time.sleep(0.05)
        self.host.post(f"/api/pins/{host_id}/status", {"status": "open"})  # 삭제보다 나중에 바꿔도 살아나지 않아요
        self.sync()
        self.sync()
        for inst in (self.host, self.client):
            pins = inst.get(f"/api/doc?id={self.doc_id}&pins_only=1")["pins"]
            self.assertNotIn(inst.pin_id(a), [p["id"] for p in pins])
            code, _ = inst.api(f"/api/pins/{inst.pin_id(a)}", ok_only=False)
            self.assertEqual(code, 404)
        self.assert_same()

    def test_06_progress_latest_last_page_and_max_page(self):
        self.host.post("/api/progress", {"id": self.doc_id, "page": 7})
        time.sleep(0.05)
        self.client.post("/api/progress", {"id": self.doc_id, "page": 2})
        self.sync()
        for inst in (self.host, self.client):
            d = inst.rows("SELECT last_page, max_page FROM documents WHERE id=?", (self.doc_id,))[0]
            self.assertEqual((d["last_page"], d["max_page"]), (2, 7))

    def test_07_notes(self):
        # 노트는 AI로 만들어서 여기서는 DB에 직접 넣어요 (앱을 잠깐 멈추지 않아도 되게 기준 컴퓨터 쪽 서버를 거치지 않고)
        self.host.stop()
        db.init(self.host.db_path)
        note_id = db.add_note(self.doc_id, "# 요약", 2, 3)
        uid = db.one("SELECT uid FROM notes WHERE id=?", (note_id,))["uid"]
        db.close()
        type(self).host = Instance(self.host.data)
        self.sync()
        self.assertEqual(len(self.client.get(f"/api/docs/{self.doc_id}/notes")["notes"]), 1)
        self.client.post(f"/api/notes/{self.client.rows('SELECT id FROM notes WHERE uid=?', (uid,))[0]['id']}/delete")
        self.sync()
        self.assertEqual(self.host.get(f"/api/docs/{self.doc_id}/notes")["notes"], [])
        self.assert_same()

    def test_08_auth(self):
        status, out, *_ = self.signed("GET", "/sync/hello")
        self.assertEqual(status, 200, out)
        self.assertEqual(out["device_name"], "맥미니")
        # 같은 초에 연달아 보내도 (nonce가 달라서) 통과해요
        self.assertEqual(self.signed("GET", "/sync/hello")[0], 200)
        # 키가 틀리면 401
        status, out, *_ = self.signed("GET", "/sync/hello", key=sync.generate_key())
        self.assertEqual(status, 401)
        self.assertNotIn("key", json.dumps(out))
        # 시간 차이가 크면 거부
        status, out, *_ = self.signed("GET", "/sync/hello", ts=int(time.time()) - 1000)
        self.assertEqual((status, out.get("error")), (403, "clock"))
        # 같은 서명을 다시 보내면 거부
        status, _o, sig, ts, nonce = self.signed("GET", "/sync/hello")
        self.assertEqual(status, 200)
        status, *_ = self.signed("GET", "/sync/hello", ts=int(ts), sig=sig, nonce=nonce)
        self.assertEqual(status, 401)
        # 화면 API, 페이지 이미지, 화면 파일은 동기화 서버에서 보이지 않아요
        for path in ("/api/state", f"/api/page?id={self.doc_id}&p=0", "/", "/static/app.js", "/sync/other"):
            status, *_ = self.signed("GET", path)
            self.assertEqual(status, 404, path)
        # 화면 쪽 연결 테스트도 키 오류를 알려줘요
        r = self.client.post("/api/sync/test", {"host": f"127.0.0.1:{self.port}", "key": sync.generate_key()})
        self.assertEqual((r["ok"], r.get("kind")), (False, "auth"))
        r = self.client.post("/api/sync/test", {})
        self.assertTrue(r["ok"], r)

    def test_10_files(self):
        # 그램은 자기 교안 폴더를 따로 써요: 과목 폴더 안에 맥미니에 없는 교안이 하나 있어요
        lib2 = self.tmp / "lib_client"
        (lib2 / "과목A").mkdir(parents=True)
        mine = lib2 / "과목A" / "그램 교안.pdf"
        make_pdf(mine, pages=3)
        mine_id = library.hash_file(mine)
        self.client.post("/api/settings", {"library_dir": str(lib2)})
        host_lib = self.tmp / "lib"

        res = self.sync()
        self.assertEqual((res["files_recv"], res["files_sent"]), (1, 1), res)
        got = lib2 / "테스트 교안.pdf"
        self.assertTrue(got.is_file())
        self.assertEqual(library.hash_file(got), self.doc_id)
        sent = host_lib / "과목A" / "그램 교안.pdf"
        self.assertTrue(sent.is_file())
        self.assertEqual(library.hash_file(sent), mine_id)
        # 양쪽 목록에 바로 보이고, 그램에서도 기존 핀이 그 교안에 붙어 있어요
        self.assertIn(mine_id, {d["id"] for d in self.host.get("/api/library")["docs"]})
        self.assertIn(self.doc_id, {d["id"] for d in self.client.get("/api/library")["docs"]})
        d = self.client.get(f"/api/doc?id={self.doc_id}")
        self.assertEqual((d["file"], len(d["pages"])), ("테스트 교안.pdf", 10))
        self.assertEqual(len(d["pins"]), len(self.host.get(f"/api/doc?id={self.doc_id}&pins_only=1")["pins"]))
        # 다시 맞춰도 또 보내지 않아요
        res = self.sync()
        self.assertEqual((res["files_recv"], res["files_sent"]), (0, 0), res)
        self.assertEqual(sorted(p.name for p in lib2.rglob("*.pdf")), ["그램 교안.pdf", "테스트 교안.pdf"])
        self.assertFalse([p for p in host_lib.rglob(".~*")] + [p for p in lib2.rglob(".~*")])

        # 내용이 id와 다른 파일, 폴더 밖으로 나가려는 경로는 받지 않아요
        body = mine.read_bytes()
        for query in (f"id={'0' * 24}&folder=&name=fake.pdf",
                      f"id={mine_id}&folder=..%2F..%2Fescape&name=x.pdf"):
            path = "/sync/file?" + query
            ts, nonce = str(int(time.time())), secrets.token_hex(16)
            import hashlib
            sig = sync.sign_hash(self.key, "POST", path, ts, hashlib.sha256(body).hexdigest(), nonce)
            req = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", data=body, method="POST",
                                         headers={"X-SP-Device": "0" * 32, "X-SP-Time": ts, "X-SP-Nonce": nonce,
                                                  "X-SP-Sign": sig, "Content-Type": "application/pdf"})
            try:
                with urllib.request.urlopen(req, timeout=10) as r:
                    status, out = r.status, json.loads(r.read())
            except urllib.error.HTTPError as e:
                status, out = e.code, json.loads(e.read() or b"{}")
            if query.startswith("id=" + "0"):
                self.assertEqual(status, 400, out)
            else:  # 이미 있는 교안이라 저장하지 않아요
                self.assertEqual((status, out.get("result")), (200, "exists"), out)
        self.assertFalse((self.tmp / "escape").exists())
        self.assertFalse(list(host_lib.rglob("fake*.pdf")))
        # 서명 없이 교안을 받아 가거나 목록을 볼 수 없어요
        for path in (f"/sync/file?id={self.doc_id}", "/sync/files"):
            try:
                urllib.request.urlopen(f"http://127.0.0.1:{self.port}{path}", timeout=5)
                self.fail(path)
            except urllib.error.HTTPError as e:
                self.assertEqual(e.code, 401, path)

    def test_99_digit_key_and_lockout(self):
        k = sync.generate_key()
        self.assertRegex(k, r"^\d{4}-\d{4}-\d{4}$")
        self.assertTrue(sync.valid_key(k) and sync.valid_key(k.replace("-", " ")))
        self.assertTrue(sync.valid_key("A" * 52))  # 예전 52글자 키도 받아요
        for bad in ("12345678901", "1234567890123", "abcd-efgh-ijkl", ""):
            self.assertFalse(sync.valid_key(bad), bad)
        self.assertEqual(sync.format_key("482913750614"), "4829-1375-0614")
        # 숫자 키는 그대로 쓰지 않고 늘려서 써요
        self.assertNotEqual(sync._mac_key(k), sync.normalize_key(k).encode())
        self.assertEqual(len(sync._mac_key(k)), 32)
        # 틀린 키가 계속 들어오면 잠그고, 잠긴 동안은 맞는 키도 막아요.
        # 기준 컴퓨터는 따로 떠 있어서 앞 테스트에서 틀린 횟수가 남아 있을 수 있어요. 그래서 맨 마지막 테스트로 둬요.
        statuses = []
        for _ in range(sync.FAIL_LIMIT):
            statuses.append(self.signed("GET", "/sync/hello", key=sync.generate_key())[0])
            if statuses[-1] == 429:
                break
        self.assertEqual(statuses[-1], 429, statuses)
        self.assertTrue(set(statuses[:-1]) <= {401}, statuses)
        status, out, *_ = self.signed("GET", "/sync/hello")
        self.assertEqual((status, out.get("error")), (429, "locked"))
        r = self.client.post("/api/sync/test", {})
        self.assertEqual((r["ok"], r.get("kind")), (False, "auth"))
        self.assertIn("10분", r["message"])

    def test_09_migration_from_v02(self):
        path = self.tmp / "v02" / "studypin.db"
        path.parent.mkdir()
        con = sqlite3.connect(str(path))
        con.executescript("""
            CREATE TABLE documents (id TEXT PRIMARY KEY, path TEXT, title TEXT, page_count INTEGER DEFAULT 0,
              last_page INTEGER DEFAULT 0, max_page INTEGER DEFAULT 0, opened_at REAL, created_at REAL);
            CREATE TABLE file_hashes (path TEXT PRIMARY KEY, size INTEGER, mtime REAL, doc_id TEXT);
            CREATE TABLE pins (id INTEGER PRIMARY KEY AUTOINCREMENT, doc_id TEXT NOT NULL, num INTEGER NOT NULL,
              page INTEGER NOT NULL, x REAL NOT NULL, y REAL NOT NULL, status TEXT NOT NULL DEFAULT 'open',
              title TEXT DEFAULT '', session_id TEXT, session_backend TEXT, session_msgs INTEGER DEFAULT 0,
              created_at REAL, updated_at REAL);
            CREATE TABLE messages (id INTEGER PRIMARY KEY AUTOINCREMENT, pin_id INTEGER NOT NULL REFERENCES pins(id)
              ON DELETE CASCADE, role TEXT NOT NULL, content TEXT NOT NULL, created_at REAL);
            CREATE TABLE notes (id INTEGER PRIMARY KEY AUTOINCREMENT, doc_id TEXT NOT NULL, content TEXT NOT NULL,
              pin_count INTEGER DEFAULT 0, q_count INTEGER DEFAULT 0, created_at REAL);
            INSERT INTO documents VALUES ('abc123', 'C:/x.pdf', 'x', 12, 4, 9, 1000.0, 900.0);
            INSERT INTO pins(doc_id, num, page, x, y, status, title, session_id, session_backend, session_msgs,
              created_at, updated_at) VALUES ('abc123', 1, 2, .2, .3, 'resolved', '질문1', 's1', 'claude_code', 2, 1, 2),
              ('abc123', 2, 5, .5, .5, 'open', '질문2', NULL, NULL, 0, 3, 4);
            INSERT INTO messages(pin_id, role, content, created_at) VALUES (1, 'user', 'q1', 1), (1, 'assistant', 'a1', 2),
              (2, 'user', 'q2', 3);
            INSERT INTO notes(doc_id, content, pin_count, q_count, created_at) VALUES ('abc123', '# 노트', 2, 2, 5);
        """)
        con.commit()
        con.close()
        db.init(path)
        try:
            self.assertTrue(path.with_name("studypin.pre-v3.db").exists())
            pins = db.query("SELECT * FROM pins ORDER BY id")
            self.assertEqual([(p["title"], p["status"], p["session_id"]) for p in pins],
                             [("질문1", "resolved", "s1"), ("질문2", "open", None)])
            self.assertTrue(all(p["uid"] and p["rev"] > 0 and p["deleted"] == 0 for p in pins))
            msgs = db.query("SELECT m.*, p.uid AS real_pin_uid FROM messages m JOIN pins p ON p.id = m.pin_id")
            self.assertEqual(len(msgs), 3)
            self.assertTrue(all(m["uid"] and m["pin_uid"] == m["real_pin_uid"] for m in msgs))
            doc = db.get_document("abc123")
            self.assertEqual((doc["last_page"], doc["max_page"], doc["progress_updated_at"]), (4, 9, 1000.0))
            note = db.one("SELECT * FROM notes")
            self.assertEqual(note["updated_at"], 5)
            revs = [r["rev"] for t in ("documents", "pins", "messages", "notes") for r in db.query(f"SELECT rev FROM {t}")]
            self.assertEqual(sorted(revs), list(range(1, 8)))
            self.assertEqual(db.current_rev(), 7)
            # 한 번만 실행돼요
            db.init(path)
            self.assertEqual(db.current_rev(), 7)
            self.assertEqual(len(db.list_pins("abc123")), 2)
        finally:
            db.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
