"""질문 수준에 따라 모델 고르기 테스트.

1. choose_tier 규칙 (지시서의 표 그대로)
2. 가짜 claude로 흐름 확인: --model 인자, --resume 중 모델 바꾸기, [더 깊게], 해결 표시, 모델 오류 대체
3. 예전 버전(0.3.x) 기기가 보낸 동기화 데이터 받기

임시 데이터 폴더를 쓰고, 실제 Claude는 부르지 않아요. 지금 쓰는 실제 데이터는 건드리지 않아요.

    .venv\\Scripts\\python.exe tests\\test_model_routing.py
"""
from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path

APP = Path(__file__).resolve().parent.parent
_TMP = Path(tempfile.mkdtemp(prefix="sp_route_test_"))
os.environ["STUDYPIN_DATA"] = str(_TMP / "data")  # studypin 을 불러오기 전에 정해야 해요
sys.path.insert(0, str(APP))

from studypin import ai, config, db, library, server, sync  # noqa: E402


def tearDownModule():
    os.environ.pop("STUDYPIN_DATA", None)
    shutil.rmtree(_TMP, ignore_errors=True)


def make_pdf(path: Path, pages: int = 3) -> None:
    import pypdfium2 as pdfium

    pdf = pdfium.PdfDocument.new()
    for _ in range(pages):
        pdf.new_page(595, 842)
    pdf.save(str(path))
    pdf.close()


def user(text: str) -> dict:
    return {"role": "user", "content": text}


class ChooseTierTest(unittest.TestCase):
    def tier(self, question, asked=0, requested=None, pin=None):
        prior = []
        for i in range(asked):
            prior += [user(f"질문 {i}"), {"role": "assistant", "content": f"답 {i}"}]
        return ai.choose_tier(question, prior, requested, pin or {})[0]

    def test_table(self):
        cases = [
            ("ω 뜻", 0, "light"),
            ("이 기호 뭐야?", 0, "light"),
            ("이 부분 설명해줘", 0, "normal"),
            ("왜 폐루프 극점이 1+GH의 영점이야?", 0, "normal"),
            ("이 식 유도 과정 단계별로 보여줘", 0, "deep"),
            ("증명해줘", 0, "deep"),
            ("아직도 이해가 안 돼요", 2, "deep"),
            ("아직도 이해가 안 돼요", 0, "normal"),
            ("가" * 310, 0, "deep"),
            ("뜻이 뭐야? 그리고 유도 과정도", 0, "deep"),  # 깊게 키워드가 우선
        ]
        for question, asked, want in cases:
            self.assertEqual(self.tier(question, asked), want, question[:30])

    def test_requested_wins(self):
        self.assertEqual(ai.choose_tier("증명해줘", [], "light", {}), ("light", "직접 선택"))
        self.assertEqual(ai.choose_tier("ω 뜻", [], "deep", {}), ("deep", "직접 선택"))
        self.assertEqual(ai.choose_tier("ω 뜻", [], "normal", {"deep_sticky": 1}), ("normal", "직접 선택"))

    def test_deeper_and_sticky(self):
        self.assertEqual(ai.choose_tier(ai.DEEPER_TEXT, [], "deeper", {}), ("deep", "더 깊게 요청"))
        self.assertEqual(ai.choose_tier("ω 뜻", [], None, {"deep_sticky": 1}), ("deep", "이 핀은 깊게 답하는 중"))
        self.assertEqual(ai.choose_tier("ω 뜻", [], None, {"deep_sticky": 0})[0], "light")

    def test_keywords_ignore_case_and_spaces(self):
        self.assertEqual(self.tier("Step  By Step 으로 알려줘"), "deep")
        self.assertEqual(self.tier("풀이과정 보여줘"), "deep")
        self.assertEqual(self.tier("이거 PROOF 있어?"), "deep")
        self.assertEqual(self.tier("이 약어 풀 네임 알려줘"), "light")

    def test_deeper_requests_do_not_count_as_questions(self):
        prior = [user("질문"), {"role": "assistant", "content": "답"},
                 {"role": "user", "content": ai.DEEPER_TEXT, "kind": "deeper"}, {"role": "assistant", "content": "답"}]
        self.assertEqual(ai.choose_tier("아직도 이해가 안 돼요", prior, None, {})[0], "normal")

    def test_light_needs_short_question(self):
        self.assertEqual(self.tier("이 식에서 ω 가 무엇을 뜻하는지 그리고 왜 여기에 곱해지는지 알려 주세요"), "normal")

    def test_model_error_detection(self):
        self.assertTrue(ai.is_model_error('API Error: 404 {"type":"not_found_error","message":"model: haikuu"}'))
        self.assertTrue(ai.is_model_error("There's an issue with the selected model (opus). It may not exist or you "
                                          "may not have access to it."))
        self.assertTrue(ai.is_model_error("모델 이름을 확인해 주세요. (404)"))
        self.assertFalse(ai.is_model_error("Invalid API key · Please run /login"))
        self.assertFalse(ai.is_model_error("Claude usage limit reached for this model"))
        self.assertFalse(ai.is_model_error("연결이 끊겼어요"))

    def test_settings_defaults_and_validation(self):
        s = config._validate({})
        self.assertEqual((s["model_mode"], s["summary_tier"]), ("auto", "normal"))
        self.assertEqual((s["cc_model_light"], s["cc_model_normal"], s["cc_model_deep"]), ("haiku", "sonnet", "opus"))
        s = config._validate({"model_mode": "x", "cc_model_deep": "  ", "api_model_light": "a" * 200,
                              "summary_tier": "huge"})
        self.assertEqual((s["model_mode"], s["cc_model_deep"], s["summary_tier"]), ("auto", "opus", "normal"))
        self.assertEqual(s["api_model_light"], config.DEFAULTS["api_model_light"])
        self.assertEqual(config._validate({"model_mode": "fixed"})["model_mode"], "fixed")


class RoutingFlowTest(unittest.TestCase):
    """서버를 이 프로세스 안에서 띄우고, Claude Code 실행 부분만 가짜로 바꿔서 확인해요."""

    @classmethod
    def setUpClass(cls):
        # 다른 테스트가 먼저 config 를 불러왔더라도 임시 폴더만 쓰도록 경로를 직접 바꿔요
        cls.saved = {k: getattr(config, k) for k in
                     ("DATA_DIR", "CONFIG_PATH", "DB_PATH", "WORK_DIR", "PIN_IMG_DIR", "LOG_PATH", "_settings")}
        data = _TMP / "data"
        config.DATA_DIR = data
        config.CONFIG_PATH = data / "config.json"
        config.DB_PATH = data / "studypin.db"
        config.WORK_DIR = data / "claude_work"
        config.PIN_IMG_DIR = config.WORK_DIR / "pin_images"
        config.LOG_PATH = data / "studypin.log"
        config._settings = None
        config.ensure_dirs()

        lib = _TMP / "lib"
        lib.mkdir(exist_ok=True)
        pdf = lib / "테스트 교안.pdf"
        make_pdf(pdf)
        cls.doc_id = library.hash_file(pdf)
        db.init(config.DB_PATH)
        # claude_path 는 '있는 파일'이기만 하면 돼요. 실제로 실행하지는 않아요.
        config.update({"library_dir": str(lib), "backend": "claude_code", "claude_path": sys.executable,
                       "claude_model": "", "model_mode": "auto"})
        library.scan()

        cls.calls: list[list[str]] = []
        cls.errors: dict[str, str] = {}  # 모델 별칭 -> 그 모델을 부르면 돌려줄 오류
        cls.real_invoke = ai._invoke_claude

        def fake_invoke(job, cmd, payload):
            cls.calls.append(list(cmd))
            model = cmd[cmd.index("--model") + 1] if "--model" in cmd else ""
            if model in cls.errors:
                return ai._CCResult(error=ai._friendly_cc_error(cls.errors[model]))
            job.model = f"claude-{model}-5-5" if model else "claude-default"
            sid = cmd[cmd.index("--resume") + 1] if "--resume" in cmd else cmd[cmd.index("--session-id") + 1]
            return ai._CCResult(ok=True, text=f"{model or 'default'} 의 답", session_id=sid)

        ai._invoke_claude = fake_invoke
        cls.httpd = server.make_server(0)
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()
        cls.base = f"http://127.0.0.1:{server.PORT}"

    @classmethod
    def tearDownClass(cls):
        ai._invoke_claude = cls.real_invoke
        cls.httpd.shutdown()
        cls.httpd.server_close()
        db.close()
        for k, v in cls.saved.items():
            setattr(config, k, v)

    def setUp(self):
        self.calls.clear()
        self.errors.clear()

    # ---- 도우미
    def api(self, path: str, body: dict | None = None):
        data = json.dumps(body).encode("utf-8") if body is not None else None
        req = urllib.request.Request(self.base + path, data=data, method="POST" if data is not None else "GET",
                                     headers={"X-StudyPin-Token": server.TOKEN, "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return r.status, json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read().decode("utf-8") or "{}")

    def wait(self, job_id: str) -> dict:
        for _ in range(300):
            status, job = self.api(f"/api/jobs/{job_id}")
            self.assertEqual(status, 200, job)
            if job["status"] != "running":
                return job
            time.sleep(0.05)
        self.fail("답변 작업이 끝나지 않았어요")

    def new_pin(self, question: str, tier: str = "auto") -> tuple[int, dict]:
        status, r = self.api("/api/pins", {"doc_id": self.doc_id, "page": 0, "x": 0.5, "y": 0.5,
                                           "question": question, "tier": tier})
        self.assertEqual(status, 200, r)
        return r["pin"]["id"], self.wait(r["job_id"])

    def ask(self, pin_id: int, question: str, tier: str = "auto") -> dict:
        status, r = self.api(f"/api/pins/{pin_id}/ask", {"question": question, "tier": tier})
        self.assertEqual(status, 200, r)
        return self.wait(r["job_id"])

    def model_of(self, cmd: list[str]) -> str:
        return cmd[cmd.index("--model") + 1] if "--model" in cmd else ""

    def last_answer(self, pin_id: int) -> dict:
        msgs = self.api(f"/api/pins/{pin_id}")[1]["messages"]
        return [m for m in msgs if m["role"] == "assistant"][-1]

    # ---- 테스트
    def test_1_model_follows_tier(self):
        for question, model, tier in (("ω 뜻", "haiku", "light"), ("이 부분 설명해줘", "sonnet", "normal"),
                                      ("증명해줘", "opus", "deep")):
            self.calls.clear()
            pin_id, job = self.new_pin(question)
            self.assertEqual(job["status"], "done", job)
            self.assertEqual([self.model_of(c) for c in self.calls], [model])
            self.assertEqual((job["tier"], job["model"]), (tier, f"claude-{model}-5-5"))
            m = self.last_answer(pin_id)
            self.assertEqual((m["tier"], m["model"], m["ai"]),
                             (tier, f"claude-{model}-5-5", f"claude_code:claude-{model}-5-5"))
        self.assertEqual(self.last_answer(pin_id)["tier_reason"], "증명·유도 질문")

    def test_2_model_changes_while_resuming(self):
        pin_id, _ = self.new_pin("이 부분 설명해줘")
        first = self.calls[-1]
        self.assertIn("--session-id", first)
        sid = first[first.index("--session-id") + 1]
        self.ask(pin_id, "이 식 유도 과정 단계별로 보여줘")
        cmd = self.calls[-1]
        self.assertEqual(cmd[cmd.index("--resume") + 1], sid)  # 세션은 그대로 이어가고
        self.assertEqual(self.model_of(cmd), "opus")  # 모델만 바뀌어요
        self.assertEqual(len(self.calls), 2)

    def test_3_manual_choice_wins(self):
        pin_id, job = self.new_pin("증명해줘", tier="light")
        self.assertEqual(self.model_of(self.calls[-1]), "haiku")
        self.assertEqual((job["tier"], job["tier_reason"]), ("light", "직접 선택"))
        self.ask(pin_id, "ω 뜻", tier="deep")
        self.assertEqual(self.model_of(self.calls[-1]), "opus")

    def test_4_deeper_sticks_until_resolved(self):
        pin_id, _ = self.new_pin("이 부분 설명해줘")
        self.assertEqual(self.model_of(self.calls[-1]), "sonnet")
        status, r = self.api(f"/api/pins/{pin_id}/deeper", {})
        self.assertEqual(status, 200, r)
        self.assertEqual(r["message"]["kind"], "deeper")
        job = self.wait(r["job_id"])
        self.assertEqual(self.model_of(self.calls[-1]), "opus")
        self.assertEqual((job["tier"], job["tier_reason"]), ("deep", "더 깊게 요청"))
        _, data = self.api(f"/api/pins/{pin_id}")
        self.assertEqual(data["pin"]["deep_sticky"], 1)
        self.assertEqual(data["pin"]["q_count"], 1)  # [더 깊게] 요청은 질문 수에 넣지 않아요
        self.assertEqual([m.get("kind") for m in data["messages"]], [None, None, "deeper", None])
        # 이미 깊게 답한 뒤에는 다시 누를 수 없어요
        self.assertEqual(self.api(f"/api/pins/{pin_id}/deeper", {})[0], 400)
        # 그 뒤의 자동 질문도 깊게
        job = self.ask(pin_id, "ω 뜻")
        self.assertEqual(self.model_of(self.calls[-1]), "opus")
        self.assertEqual(job["tier_reason"], "이 핀은 깊게 답하는 중")
        # 해결로 표시하면 다시 자동으로 돌아와요
        self.assertEqual(self.api(f"/api/pins/{pin_id}/status", {"status": "resolved"})[0], 200)
        self.assertEqual(self.api(f"/api/pins/{pin_id}")[1]["pin"]["deep_sticky"], 0)
        self.ask(pin_id, "ω 뜻")
        self.assertEqual(self.model_of(self.calls[-1]), "haiku")

    def test_5_model_error_falls_back_to_normal_once(self):
        self.errors["haiku"] = 'API Error: 404 {"type":"not_found_error","message":"model: haiku"}'
        pin_id, job = self.new_pin("ω 뜻")
        self.assertEqual(job["status"], "done", job)
        self.assertEqual([self.model_of(c) for c in self.calls], ["haiku", "sonnet"])
        m = self.last_answer(pin_id)
        self.assertEqual((m["tier"], m["model"]), ("normal", "claude-sonnet-5-5"))
        self.assertIn("(haiku를 쓸 수 없어서 sonnet으로 답했어요)", m["content"])
        # 보통 단계 모델까지 안 되면 한 번만 다시 해 보고 오류를 보여 줘요
        self.calls.clear()
        self.errors["sonnet"] = self.errors["haiku"]
        _, job = self.new_pin("ω 뜻")
        self.assertEqual(job["status"], "error", job)
        self.assertEqual([self.model_of(c) for c in self.calls], ["haiku", "sonnet"])

    def test_6_auth_and_limit_errors_do_not_fall_back(self):
        for err in ("Invalid API key · Please run /login", "Claude usage limit reached"):
            self.calls.clear()
            self.errors["opus"] = err
            _, job = self.new_pin("증명해줘")
            self.assertEqual(job["status"], "error", job)
            self.assertEqual([self.model_of(c) for c in self.calls], ["opus"])

    def test_7_fixed_mode_uses_single_model(self):
        try:
            config.update({"model_mode": "fixed", "claude_model": "sonnet"})
            pin_id, job = self.new_pin("증명해줘", tier="deep")
            self.assertEqual(self.model_of(self.calls[-1]), "sonnet")
            self.assertEqual(job["tier"], "")
            self.assertIsNone(self.last_answer(pin_id)["tier"])
            self.assertEqual(self.api(f"/api/pins/{pin_id}/deeper", {})[0], 400)
            config.update({"claude_model": ""})
            self.new_pin("ω 뜻")
            self.assertNotIn("--model", self.calls[-1])  # Claude Code 기본값
        finally:
            config.update({"model_mode": "auto", "claude_model": ""})

    def test_8_usage_counts_by_tier(self):
        before = self.api("/api/usage")[1]["tiers"]
        self.new_pin("ω 뜻")
        self.new_pin("증명해줘")
        after = self.api("/api/usage")[1]["tiers"]
        self.assertEqual((after["light"] - before["light"], after["normal"] - before["normal"],
                          after["deep"] - before["deep"]), (1, 0, 1))

    def test_9_sync_with_old_version_data(self):
        # 보내는 변경 묶음에 새 칸이 들어 있어요
        pin_id, _ = self.new_pin("증명해줘")
        batch = sync.changes_since(0, limit=100000)
        pin_uid = db.get_pin(pin_id)["uid"]
        sent_pin = next(p for p in batch["pins"] if p["uid"] == pin_uid)
        self.assertIn("deep_sticky", sent_pin)
        sent_msg = next(m for m in batch["messages"] if m["pin_uid"] == pin_uid and m["role"] == "assistant")
        self.assertEqual((sent_msg["tier"], sent_msg["model"]), ("deep", "claude-opus-5-5"))

        # 0.3.x 기기가 보낸 것처럼 새 칸이 없는 핀과 메시지도 오류 없이 받아요
        old_pin, old_msg = db.new_uid(), db.new_uid()
        now = time.time()
        res = sync.apply_changes({
            "pins": [{"uid": old_pin, "doc_id": self.doc_id, "page": 1, "x": 0.2, "y": 0.2, "status": "open",
                      "title": "옛 버전 핀", "deleted": 0, "created_at": now, "updated_at": now, "origin": "a" * 32,
                      "flag": 0}],
            "messages": [{"uid": old_msg, "pin_uid": old_pin, "role": "assistant", "content": "옛 답",
                          "created_at": now, "origin": "a" * 32, "ai": "claude_code:claude-opus-5-5", "kind": None,
                          "verdict": None, "review_of": None}],
        })
        self.assertEqual(res["applied"], 2)
        local = db.get_pin_by_uid(old_pin)
        self.assertEqual(local["deep_sticky"], 0)
        m = db.one("SELECT * FROM messages WHERE uid=?", (old_msg,))
        self.assertEqual((m["tier"], m["model"], m["tier_reason"]), (None, None, None))

        # deep_sticky 는 핀의 '더 나중 것이 이김' 규칙을 따라요. 새 칸이 없는 변경은 이 기기의 값을 바꾸지 않아요
        newer = {"uid": old_pin, "doc_id": self.doc_id, "status": "open", "title": "옛 버전 핀", "deleted": 0,
                 "updated_at": now + 10, "origin": "a" * 32, "flag": 0, "deep_sticky": 1}
        sync.apply_changes({"pins": [newer]})
        self.assertEqual(db.get_pin_by_uid(old_pin)["deep_sticky"], 1)
        sync.apply_changes({"pins": [dict(newer, updated_at=now + 5, deep_sticky=0)]})  # 더 옛 변경은 무시
        self.assertEqual(db.get_pin_by_uid(old_pin)["deep_sticky"], 1)
        old_format = {k: v for k, v in newer.items() if k != "deep_sticky"}
        sync.apply_changes({"pins": [dict(old_format, updated_at=now + 20, title="제목 바뀜")]})
        local = db.get_pin_by_uid(old_pin)
        self.assertEqual((local["title"], local["deep_sticky"]), ("제목 바뀜", 1))
        # [더 깊게] 요청 메시지도 종류를 지킨 채로 받아요
        deeper = db.new_uid()
        sync.apply_changes({"messages": [{"uid": deeper, "pin_uid": old_pin, "role": "user", "content": ai.DEEPER_TEXT,
                                          "created_at": now + 1, "origin": "a" * 32, "kind": "deeper"}]})
        self.assertEqual(db.one("SELECT kind FROM messages WHERE uid=?", (deeper,))["kind"], "deeper")


class SummaryMemoTest(unittest.TestCase):
    """요약 노트 자료에 메모가 들어가고, 길면 답변 → 메모 → 오래된 핀 순서로 줄어요."""

    @classmethod
    def setUpClass(cls):
        db.init(_TMP / "summary.db")

    @classmethod
    def tearDownClass(cls):
        db.close()

    def fill(self, doc, answers, memos, answer_len, memo_len):
        db.upsert_document(doc, None, doc, 9)
        for i in range(answers):
            pin = db.create_pin(doc, i % 9, .5, .5, "q")
            db.add_message(pin["id"], "user", f"질문{i}")
            db.add_message(pin["id"], "assistant", "답" * answer_len)
        for i in range(memos):
            db.create_memo_pin(doc, 2, .5, .5, "메" * memo_len)

    def test_memo_included(self):
        self.fill("aa01", 1, 2, 10, 700)
        text, pins, questions, memos = ai.build_summary_input("aa01")
        self.assertEqual((pins, questions, memos), (1, 1, 2))
        self.assertIn("메모 2개", text)
        self.assertEqual(text.count("## 메모 · 3쪽"), 2)
        self.assertIn("메" * 600 + "…", text)
        self.assertNotIn("메" * 601, text)

    def test_trim_order(self):
        self.fill("aa02", 60, 20, 2000, 700)  # 답변만 줄이면 들어가요
        text = ai.build_summary_input("aa02")[0]
        self.assertLessEqual(len(text), ai.SUMMARY_MAX_CHARS)
        self.assertIn("메" * 600, text)
        self.fill("aa03", 60, 80, 2000, 700)  # 메모도 줄여야 해요
        text = ai.build_summary_input("aa03")[0]
        self.assertLessEqual(len(text), ai.SUMMARY_MAX_CHARS)
        self.assertNotIn("메" * 600, text)
        self.assertNotIn("(답변 생략)", text)


if __name__ == "__main__":
    unittest.main(verbosity=2)
