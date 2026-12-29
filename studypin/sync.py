"""기기 간 동기화: 진도, 핀, 대화, 요약 노트를 두 컴퓨터 사이에서 합쳐요.

- 기준 컴퓨터(host, 맥미니)는 /sync/* 만 처리하는 별도 서버를 열어요.
- 맞추기 컴퓨터(client, 그램)는 기준 컴퓨터가 보이면 주기적으로 접속해서 변경을 주고받아요.
- 각 기기는 바뀐 행마다 자기 변경 카운터(rev)를 매기고, 상대의 rev를 어디까지 받았는지 기억해요.
- 합치기 규칙은 멱등이라 같은 변경을 두 번 받아도 결과가 같아요.
"""
from __future__ import annotations

import functools
import hashlib
import hmac
import ipaddress
import json
import logging
import os
import re
import secrets
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, urlparse

from . import ai, config, db, library, pdfdoc, updater

log = logging.getLogger("studypin.sync")

PROTOCOL = 1
BATCH_LIMIT = 500  # 한 번에 보내는 최대 행 수
MAX_ROUNDS = 20  # 한 번 동기화할 때 최대 주고받기 횟수
MAX_BODY = 20 * 1024 * 1024  # 요청 본문 최대 크기
CLOCK_SKEW = 300  # 허용하는 시계 차이 (초)
KEY_SALT = b"StudyPin-sync-key-v1"
FAIL_LIMIT = 10  # 틀린 키가 이만큼 들어오면
FAIL_WINDOW = 600  # (이 시간 안에)
LOCK_SECONDS = 600  # 이 시간 동안 그 기기의 요청을 막아요
HELLO_TIMEOUT = 2.0
REQUEST_TIMEOUT = 15.0
FIRST_DELAY = 10  # 앱 시작 후 첫 동기화까지
INTERVAL = 60  # 평소 동기화 간격
MAX_INTERVAL = 300  # 계속 실패할 때 최대 간격
FILE_TIMEOUT = 60.0  # 교안 파일을 주고받을 때 (한 번 읽고 쓰는 데 기다리는 시간)
FILE_RETRY = 1800  # 받거나 보내지 못한 교안은 30분 뒤에 다시 해 봐요

# 보내는 칸 (정수 id, path, session_* 은 보내지 않아요)
_COLUMNS = {
    "documents": "id, title, page_count, last_page, max_page, opened_at, progress_updated_at",
    "pins": "uid, doc_id, page, x, y, status, title, deleted, created_at, updated_at, origin, flag, deep_sticky, "
            "kind, memo",
    "messages": "uid, pin_uid, role, content, created_at, origin, ai, kind, verdict, review_of, model, tier, "
                "tier_reason",
    "notes": "uid, doc_id, content, pin_count, q_count, memo_count, deleted, created_at, updated_at, origin",
}
_TABLES = tuple(_COLUMNS)
_DOC_ID = re.compile(r"^[0-9a-f]{1,64}$")
_UID = re.compile(r"^[0-9a-f]{32}$")


class SyncError(Exception):
    """kind: offline | auth | clock | setup | error"""

    def __init__(self, kind: str, message: str):
        super().__init__(message)
        self.kind = kind
        self.message = message


# ================================================================== 키와 서명

def generate_key() -> str:
    """숫자 12자리 키를 4자리씩 끊어 보여 줘요 (예: 4829-1375-0614)."""
    raw = f"{secrets.randbelow(10 ** 12):012d}"
    return "-".join(raw[i:i + 4] for i in range(0, 12, 4))


def normalize_key(key: str) -> str:
    return re.sub(r"[^A-Za-z0-9]", "", key or "").upper()


def _is_digit_key(k: str) -> bool:
    return len(k) == 12 and k.isdigit()


def valid_key(key: str) -> bool:
    """숫자 12자리 키, 또는 예전(0.3.0 처음 버전)의 52글자 키를 받아요."""
    k = normalize_key(key)
    return _is_digit_key(k) or (len(k) == 52 and re.fullmatch(r"[A-Z2-7]+", k) is not None)


def format_key(key: str) -> str:
    k = normalize_key(key)
    return "-".join(k[i:i + 4] for i in range(0, len(k), 4))


@functools.lru_cache(maxsize=8)
def _mac_key(key: str) -> bytes:
    """서명에 쓰는 비밀값.

    숫자 12자리 키는 짧아서, 엿본 요청 하나로 컴퓨터가 모든 숫자를 맞혀 볼 수 있어요.
    그래서 scrypt로 한 번 계산하는 데 0.1초쯤 걸리게 만들어요. 그러면 다 맞혀 보는 데 수천 년이 걸려요.
    키마다 한 번만 계산하고 기억해 두니까 평소 동기화는 느려지지 않아요.
    """
    k = normalize_key(key)
    if _is_digit_key(k):
        return hashlib.scrypt(k.encode("ascii"), salt=KEY_SALT, n=2 ** 16, r=8, p=1,
                              maxmem=256 * 1024 * 1024, dklen=32)
    return k.encode("ascii")


def sign_hash(key: str, method: str, path: str, ts: str, body_hash: str, nonce: str = "") -> str:
    """같은 초에 같은 요청을 두 번 보내도 서명이 달라지도록 매번 새 nonce를 함께 서명해요.

    path는 쿼리(?id=…)까지 포함해요. 본문은 sha256 값으로 서명해서, 큰 교안 파일도 한 번에 메모리에 올리지 않아요.
    """
    msg = f"{method}\n{path}\n{ts}\n{nonce}\n{body_hash}".encode("utf-8")
    return hmac.new(_mac_key(key), msg, hashlib.sha256).hexdigest()


def sign(key: str, method: str, path: str, ts: str, body: bytes, nonce: str = "") -> str:
    return sign_hash(key, method, path, ts, hashlib.sha256(body).hexdigest(), nonce)


def sign_response_hash(key: str, req_sig: str, body_hash: str) -> str:
    """응답에도 서명해서, 다른 기기가 기준 컴퓨터인 척 가짜 데이터를 보내지 못하게 해요."""
    msg = f"RESP\n{req_sig}\n{body_hash}".encode("utf-8")
    return hmac.new(_mac_key(key), msg, hashlib.sha256).hexdigest()


def sign_response(key: str, req_sig: str, body: bytes) -> str:
    return sign_response_hash(key, req_sig, hashlib.sha256(body).hexdigest())


# ------------------------------------------------------------ 틀린 키 잠금
_fail_lock = threading.Lock()
_fails: dict[str, list[float]] = {}  # 보낸 곳 IP -> 최근 틀린 시각들
_locked_until: dict[str, float] = {}


def _is_locked(ip: str, now: float) -> bool:
    with _fail_lock:
        until = _locked_until.get(ip, 0)
        if until > now:
            return True
        _locked_until.pop(ip, None)
        return False


def _record_fail(ip: str, now: float) -> None:
    with _fail_lock:
        if len(_fails) > 1000:  # 이상하게 많아지면 오래된 기록을 비워요
            _fails.clear()
        recent = [t for t in _fails.get(ip, []) if now - t < FAIL_WINDOW]
        recent.append(now)
        if len(recent) >= FAIL_LIMIT:
            _locked_until[ip] = now + LOCK_SECONDS
            _fails.pop(ip, None)
            log.warning("틀린 동기화 키가 %s에서 %d번 들어와서 %d분 동안 막았어요", ip, FAIL_LIMIT, LOCK_SECONDS // 60)
        else:
            _fails[ip] = recent


def device_name() -> str:
    return config.get().get("device_name") or socket.gethostname().split(".")[0] or "StudyPin"


# ================================================================== 변경 묶음 만들기

def changes_since(since: int, limit: int = BATCH_LIMIT) -> dict:
    """rev > since 인 행을 rev 순으로 최대 limit개 모아요.

    표마다 따로 자르면 rev가 건너뛰어 빠지는 행이 생기니까, 모든 표를 합쳐 rev 순으로 자른 뒤
    그 안의 최대 rev를 묶음의 rev로 돌려줘요.
    """
    since = max(0, int(since or 0))
    with db._lock:
        cand: list[tuple[int, str, dict]] = []
        for table in _TABLES:
            rows = db.query(
                f"SELECT {_COLUMNS[table]}, rev FROM {table} WHERE rev > ? ORDER BY rev LIMIT ?",
                (since, limit + 1),
            )
            cand.extend((r.pop("rev"), table, r) for r in rows)
    cand.sort(key=lambda c: c[0])
    has_more = len(cand) > limit
    taken = cand[:limit]
    out: dict = {
        "device_id": db.device_id(), "device_name": device_name(),
        "rev": taken[-1][0] if taken else since, "has_more": has_more,
    }
    for table in _TABLES:
        out[table] = []
    for _rev, table, row in taken:
        out[table].append(row)
    return out


def batch_size(batch: dict) -> int:
    return sum(len(batch.get(t) or []) for t in _TABLES)


# ================================================================== 받은 변경 합치기

def _num(v, default=0.0) -> float:
    if v is None:
        return default
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        raise ValueError("숫자가 아니에요")
    return float(v)


def _int(v, default=0) -> int:
    return int(_num(v, default))


def _str(v, limit: int = 2_000_000) -> str:
    if v is None:
        return ""
    if not isinstance(v, str):
        raise ValueError("글자가 아니에요")
    return v[:limit]


def _uid(v) -> str:
    if not isinstance(v, str) or not _UID.match(v):
        raise ValueError("uid가 잘못됐어요")
    return v


def _doc(v) -> str:
    if not isinstance(v, str) or not _DOC_ID.match(v):
        raise ValueError("문서 id가 잘못됐어요")
    return v


def _apply_document(d: dict) -> bool:
    doc_id = _doc(d.get("id"))
    max_page = max(0, _int(d.get("max_page")))
    last_page = max(0, _int(d.get("last_page")))
    pu = _num(d.get("progress_updated_at"))
    opened = d.get("opened_at")
    opened = _num(opened) if opened is not None else None
    page_count = max(0, _int(d.get("page_count")))
    local = db.get_document(doc_id)
    if local is None:
        # 이 기기에 아직 PDF가 없어도 진도는 저장해 둬요 (path는 비워 둬요)
        db.execute(
            "INSERT INTO documents(id, path, title, page_count, last_page, max_page, opened_at, created_at, "
            "progress_updated_at, rev) VALUES(?,?,?,?,?,?,?,?,?,?)",
            (doc_id, None, _str(d.get("title"), 300), page_count, last_page, max_page, opened, time.time(), pu,
             db.next_rev()),
        )
        return True
    upd: dict = {}
    if max_page > (local["max_page"] or 0):
        upd["max_page"] = max_page
    if pu > (local["progress_updated_at"] or 0):
        upd["last_page"] = last_page
        upd["progress_updated_at"] = pu
        if opened is not None:
            upd["opened_at"] = opened
    if page_count and not local["page_count"]:
        upd["page_count"] = page_count
    if not upd:
        return False
    sets = ", ".join(f"{k}=?" for k in upd)
    db.execute(f"UPDATE documents SET {sets}, rev=? WHERE id=?", (*upd.values(), db.next_rev(), doc_id))
    return True


def _apply_pin(p: dict, deleted_ids: list) -> bool:
    uid = _uid(p.get("uid"))
    status = p.get("status") if p.get("status") in ("open", "resolved") else "open"
    deleted = 1 if p.get("deleted") else 0
    title = _str(p.get("title"), 500)
    updated = _num(p.get("updated_at"))
    origin = _str(p.get("origin"), 64)
    # 0.3.1 이하 기기는 flag를 보내지 않아요. 그때는 이 기기의 값을 그대로 둬요.
    has_flag = "flag" in p
    flag = 1 if p.get("flag") else 0
    # 0.3.x 기기는 deep_sticky 를 보내지 않아요. 그때도 이 기기의 값을 그대로 둬요.
    has_sticky = "deep_sticky" in p
    sticky = 1 if p.get("deep_sticky") else 0
    # 0.4.x 기기는 kind, memo 를 보내지 않아요. 또 0.4.x 에서 올라온 기기는 메모 핀을 빈 질문 핀으로 알고 있을 수 있어요.
    # 그래서 상대가 메모 핀이라고 보낼 때만 메모를 받고, 아니면 이 기기의 메모를 그대로 둬요.
    kind = "memo" if p.get("kind") == "memo" else "question"
    has_memo = kind == "memo" and "memo" in p
    memo = _str(p.get("memo"), db.MEMO_MAX) if has_memo else ""
    local = db.get_pin_by_uid(uid)
    if local is None:
        doc_id = _doc(p.get("doc_id"))
        n = db.one("SELECT COALESCE(MAX(num), 0) + 1 AS n FROM pins WHERE doc_id=?", (doc_id,))["n"]
        db.execute(
            "INSERT INTO pins(doc_id, num, page, x, y, status, title, created_at, updated_at, uid, rev, deleted, "
            "origin, flag, deep_sticky, kind, memo) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (doc_id, n, max(0, _int(p.get("page"))), min(1.0, max(0.0, _num(p.get("x")))),
             min(1.0, max(0.0, _num(p.get("y")))), status, title, _num(p.get("created_at"), updated), updated,
             uid, db.next_rev(), deleted, origin, flag, sticky, kind, memo),
        )
        return True
    # 상태, 제목, 빨간 핀 표시는 더 나중에 바뀐 쪽을 따라요 (LWW). 삭제는 한 번 되면 되돌리지 않아요.
    new = {
        "status": local["status"], "title": local["title"], "updated_at": local["updated_at"],
        "origin": local["origin"], "deleted": max(local["deleted"] or 0, deleted), "flag": local["flag"] or 0,
        "deep_sticky": local["deep_sticky"] or 0, "kind": local["kind"], "memo": local["memo"] or "",
    }
    # kind 는 바꾸지 않아요. 딱 하나, 이 기기가 0.4.x 일 때 질문 핀으로 잘못 받아 둔 메모 핀은 메모 핀으로 바로잡아요.
    if has_memo and local["kind"] != "memo":
        new.update(kind="memo", memo=memo, title=title)
    if (updated, origin) > (local["updated_at"] or 0, local["origin"] or ""):
        new.update(status=status, title=title, updated_at=updated, origin=origin)
        if has_flag:
            new["flag"] = flag
        if has_sticky:
            new["deep_sticky"] = sticky
        if has_memo:
            new["memo"] = memo
    if all(new[k] == ((local[k] or 0) if k in ("flag", "deep_sticky") else local[k]) for k in new):
        return False
    db.execute(
        "UPDATE pins SET status=?, title=?, updated_at=?, origin=?, deleted=?, flag=?, deep_sticky=?, "
        "kind=?, memo=?, rev=? WHERE id=?",
        (new["status"], new["title"], new["updated_at"], new["origin"], new["deleted"], new["flag"],
         new["deep_sticky"], new["kind"], new["memo"], db.next_rev(), local["id"]),
    )
    if new["deleted"] and not local["deleted"]:
        db.clear_session(local["id"])
        deleted_ids.append(local["id"])
    return True


def _apply_message(m: dict, touched_pins: set) -> str:
    """돌려주는 값: 'added' | 'exists' | 'pending'"""
    uid = _uid(m.get("uid"))
    pin_uid = _uid(m.get("pin_uid"))
    if db.one("SELECT 1 AS x FROM messages WHERE uid=?", (uid,)):
        return "exists"
    pin = db.get_pin_by_uid(pin_uid)
    if pin is None:
        return "pending"
    role = m.get("role") if m.get("role") in ("user", "assistant") else "user"
    kind = "review" if m.get("kind") == "review" and role == "assistant" else None
    verdict = m.get("verdict") if kind and m.get("verdict") in ("ok", "bad") else None
    review_of = m.get("review_of") if kind and isinstance(m.get("review_of"), str) and _UID.match(m["review_of"]) else None
    if m.get("kind") == "deeper" and role == "user":  # [더 깊게] 요청
        kind = "deeper"
    ai_name = _str(m.get("ai"), 200) if m.get("ai") else None
    # 0.3.x 기기가 보낸 메시지에는 아래 세 칸이 없어요. 없으면 비워 둬요.
    model = _str(m.get("model"), 200) if m.get("model") else None
    tier = m.get("tier") if m.get("tier") in config.TIERS else None
    tier_reason = _str(m.get("tier_reason"), 100) if tier and m.get("tier_reason") else None
    db.execute(
        "INSERT INTO messages(pin_id, role, content, created_at, uid, pin_uid, rev, origin, ai, kind, verdict, "
        "review_of, model, tier, tier_reason) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (pin["id"], role, _str(m.get("content")), _num(m.get("created_at"), time.time()), uid, pin_uid,
         db.next_rev(), _str(m.get("origin"), 64), ai_name, kind, verdict, review_of, model, tier, tier_reason),
    )
    if kind == "review":  # 검토 결과가 들어오면 Claude Code 대화를 새로 시작해요 (고친 내용을 반영하도록)
        db.clear_session(pin["id"])
    touched_pins.add(pin["id"])
    return "added"


def _apply_note(n: dict) -> bool:
    uid = _uid(n.get("uid"))
    deleted = 1 if n.get("deleted") else 0
    updated = _num(n.get("updated_at"))
    local = db.one("SELECT id, deleted, updated_at FROM notes WHERE uid=?", (uid,))
    if local is None:
        created = _num(n.get("created_at"), updated)
        db.execute(
            "INSERT INTO notes(doc_id, content, pin_count, q_count, memo_count, created_at, updated_at, uid, rev, "
            "deleted, origin) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
            (_doc(n.get("doc_id")), _str(n.get("content")), _int(n.get("pin_count")), _int(n.get("q_count")),
             _int(n.get("memo_count")),
             created, updated or created, uid, db.next_rev(), deleted, _str(n.get("origin"), 64)),
        )
        return True
    if deleted and not local["deleted"]:
        db.execute("UPDATE notes SET deleted=1, updated_at=?, rev=? WHERE id=?",
                   (max(updated, local["updated_at"] or 0), db.next_rev(), local["id"]))
        return True
    return False


def apply_changes(batch: dict) -> dict:
    """받은 변경 묶음을 한 트랜잭션에서 합쳐요. 반영된 행 수를 돌려줘요."""
    if not isinstance(batch, dict):
        raise SyncError("error", "변경 묶음 형식이 잘못됐어요.")
    applied = 0
    deleted_ids: list[int] = []
    touched: set[int] = set()

    def rows(table):
        v = batch.get(table) or []
        return [r for r in v if isinstance(r, dict)] if isinstance(v, list) else []

    def safe(fn, row, *args):
        try:
            return fn(row, *args)
        except (ValueError, TypeError, KeyError) as e:
            log.warning("받은 %s 행을 건너뛰었어요: %s", fn.__name__, e)
            return None

    with db.transaction():
        for d in rows("documents"):
            applied += bool(safe(_apply_document, d))
        for p in rows("pins"):
            applied += bool(safe(_apply_pin, p, deleted_ids))
        for m in rows("messages"):
            r = safe(_apply_message, m, touched)
            if r == "added":
                applied += 1
            elif r == "pending":
                db.execute("INSERT OR REPLACE INTO sync_pending(uid, data, added) VALUES(?,?,?)",
                           (m["uid"], json.dumps(m, ensure_ascii=False), time.time()))
        # 전에 핀이 없어서 보류한 메시지를 다시 시도해요
        for row in db.query("SELECT uid, data FROM sync_pending"):
            try:
                r = _apply_message(json.loads(row["data"]), touched)
            except (ValueError, TypeError, KeyError):
                r = "exists"  # 고칠 수 없는 행은 버려요
            if r == "added":
                applied += 1
            if r != "pending":
                db.execute("DELETE FROM sync_pending WHERE uid=?", (row["uid"],))
        for n in rows("notes"):
            applied += bool(safe(_apply_note, n))
        # 다른 기기의 대화가 끼어든 핀은 다음 질문 때 이전 대화를 함께 보내는 새 세션으로 시작해요
        for pin_id in touched:
            db.clear_session(pin_id)
        if applied:
            db.bump_data_version()
    for pin_id in deleted_ids:
        _cleanup_deleted_pin(pin_id)
    return {"applied": applied}


def _cleanup_deleted_pin(pin_id: int) -> None:
    job = ai.running_job(pin_id)
    if job:
        ai.cancel_job(job.id)
    for f in config.PIN_IMG_DIR.glob(f"pin_{pin_id}_*.png"):
        try:
            f.unlink()
        except OSError:
            pass


# ================================================================== 상태

_status_lock = threading.RLock()
_status: dict = {
    "state": "off",  # off | idle | syncing | ok | offline | auth | clock | setup | error
    "message": "",
    "last_sync": None,
    "last_attempt": None,
    "recv": 0,
    "sent": 0,
    "peer_name": "",
    "peer_version": "",  # 상대 기기의 앱 버전
    "syncing": False,
}


def _set_status(**kw) -> None:
    with _status_lock:
        _status.update(kw)


def status() -> dict:
    s = config.get()
    role = s.get("sync_role", "off")
    with _status_lock:
        out = dict(_status)
    out.update(role=role, device_id=db.device_id(), device_name=device_name(), data_version=db.data_version(),
               key_set=bool(s.get("sync_key")))
    if role == "host":
        peers = [{"name": p["name"] or "이름 없는 기기", "last_sync": p["last_sync"]} for p in db.list_peers()]
        last = max((p["last_sync"] or 0 for p in peers), default=0) or None
        out.update(
            listening=_host is not None, port=s.get("sync_port"), addresses=local_addresses(),
            hostname=local_hostname(), peers=peers, last_sync=last,
        )
        if _host is None:
            out.update(state="error", message=_host_error or "동기화 서버를 열지 못했어요.")
        elif not s.get("sync_key"):
            out.update(state="setup", message="동기화 키를 만들어 주세요.")
        else:
            out.update(state="ok" if last else "idle",
                       message="다른 기기가 접속하기를 기다리는 중이에요." if not last else "")
    elif role == "off":
        out.update(state="off", message="동기화가 꺼져 있어요.")
    return out


# ================================================================== 주소

def local_addresses() -> list[str]:
    """이 컴퓨터의 사설 IP 목록 (같은 와이파이의 다른 기기가 접속할 주소)."""
    ips: list[str] = []

    def add(ip):
        try:
            a = ipaddress.ip_address(ip)
        except ValueError:
            return
        if a.version == 4 and a.is_private and not a.is_loopback and not a.is_link_local and ip not in ips:
            ips.append(ip)

    try:  # 기본 경로로 나가는 주소 (실제로 패킷을 보내지는 않아요)
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            s.connect(("10.255.255.255", 1))
            add(s.getsockname()[0])
        finally:
            s.close()
    except OSError:
        pass
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            add(info[4][0])
    except OSError:
        pass
    return ips


def local_hostname() -> str:
    name = ""
    if sys.platform == "darwin":
        try:
            name = subprocess.run(["scutil", "--get", "LocalHostName"], capture_output=True, text=True,
                                  timeout=3).stdout.strip()
        except (OSError, subprocess.SubprocessError):
            name = ""
    if not name:
        name = socket.gethostname().split(".")[0]
    return f"{name}.local" if name else ""


def parse_host(text: str, default_port: int) -> tuple[str, int]:
    """'192.168.0.23', '192.168.0.23:47321', '맥미니.local', 'http://…' 를 모두 받아요."""
    t = (text or "").strip()
    t = re.sub(r"^[a-zA-Z]+://", "", t).split("/", 1)[0].strip()
    if not t:
        raise SyncError("setup", "기준 컴퓨터 주소를 입력해 주세요.")
    host, port = t, default_port
    if t.startswith("["):  # [IPv6]:port
        end = t.find("]")
        host = t[1:end]
        rest = t[end + 1:]
        if rest.startswith(":"):
            port = rest[1:]
    elif t.count(":") == 1:
        host, port = t.split(":")
    try:
        port = int(port)
    except ValueError:
        raise SyncError("setup", "주소의 포트 번호가 잘못됐어요.")
    if not 1 <= port <= 65535 or not host:
        raise SyncError("setup", "기준 컴퓨터 주소가 잘못됐어요.")
    return host, port


# ================================================================== 기준 컴퓨터 (host)

_host: ThreadingHTTPServer | None = None
_host_port = 0
_host_error = ""
_host_lock = threading.RLock()
_exchange_lock = threading.Lock()
_seen_sigs: dict[str, float] = {}
_seen_lock = threading.Lock()


class _HostHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "StudyPinSync"
    timeout = 60  # 느린 연결이 서버를 붙잡지 않게

    def log_message(self, fmt, *args):
        pass

    def do_GET(self):
        self._handle("GET")

    def do_POST(self):
        self._handle("POST")

    def do_PUT(self):
        self._handle("PUT")

    def do_DELETE(self):
        self._handle("DELETE")

    def do_HEAD(self):
        self._handle("HEAD")

    def _reply(self, status: int, obj: dict, req_sig: str = "", key: str = ""):
        data = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        if req_sig and key:
            self.send_header("X-SP-Sign", sign_response(key, req_sig, data))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(data)

    def _handle(self, method: str):
        tmp: Path | None = None
        try:
            parsed = urlparse(self.path)
            path = parsed.path
            route = {("GET", "/sync/hello"): _host_hello, ("POST", "/sync/exchange"): _host_exchange,
                     ("GET", "/sync/files"): _host_files, ("GET", "/sync/file"): "file_get",
                     ("POST", "/sync/file"): "file_put"}.get((method, path))
            if route is None:  # 화면 API와 페이지 이미지는 절대 내보내지 않아요
                self.close_connection = True
                return self._reply(404, {"error": "not found"})
            try:
                length = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                length = -1
            limit = library.MAX_PDF_BYTES if route == "file_put" else MAX_BODY
            if length < 0 or length > limit:
                self.close_connection = True
                return self._reply(413, {"error": "too large"})
            # 본문을 받기 전에 확인할 수 있는 것부터 봐요 (모르는 기기가 큰 파일을 밀어 넣지 못하게)
            key = config.get().get("sync_key") or ""
            dev = self.headers.get("X-SP-Device") or ""
            ts = self.headers.get("X-SP-Time") or ""
            nonce = self.headers.get("X-SP-Nonce") or ""
            sig = (self.headers.get("X-SP-Sign") or "").lower()
            now = time.time()
            ip = self.client_address[0] if self.client_address else ""
            early = None
            if not key or not dev or not ts.isdigit() or not sig or not re.fullmatch(r"[0-9a-f]{16,64}", nonce):
                early = (401, {"error": "unauthorized"})
            elif _is_locked(ip, now):
                early = (429, {"error": "locked"})
            elif route == "file_put" and abs(now - int(ts)) > CLOCK_SKEW:
                early = (403, {"error": "clock", "server_time": now})
            if early:
                self.close_connection = True
                return self._reply(*early)
            if route == "file_put":  # 교안 파일은 임시 파일로 받으면서 해시를 계산해요
                tmp, body_hash = _receive_stream(self.rfile, length)
                body = b""
            else:
                body = self.rfile.read(length) if length else b""
                body_hash = hashlib.sha256(body).hexdigest()
            if not hmac.compare_digest(sign_hash(key, method, self.path, ts, body_hash, nonce), sig):
                _record_fail(ip, now)
                return self._reply(401, {"error": "unauthorized"})
            if abs(now - int(ts)) > CLOCK_SKEW:
                return self._reply(403, {"error": "clock", "server_time": now})
            with _seen_lock:
                for s, exp in list(_seen_sigs.items()):
                    if exp < now:
                        del _seen_sigs[s]
                if sig in _seen_sigs:  # 같은 요청을 다시 보내는 재사용 공격
                    return self._reply(401, {"error": "unauthorized"})
                _seen_sigs[sig] = now + CLOCK_SKEW * 2 + 60
            query = {k: v[0] for k, v in parse_qs(parsed.query).items()}
            if route == "file_get":
                return self._send_file(query.get("id") or "", sig, key)
            if route == "file_put":
                result = _host_put_file(query, tmp, body_hash)
                tmp = None
                return self._reply(200 if result.get("ok") else 400, result, sig, key)
            try:
                req = json.loads(body.decode("utf-8")) if body else {}
            except ValueError:
                return self._reply(400, {"error": "bad request"}, sig, key)
            if not isinstance(req, dict):
                return self._reply(400, {"error": "bad request"}, sig, key)
            result = route(dev, req)
            self._reply(200, result, sig, key)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, socket.timeout):
            pass
        except Exception as e:
            log.exception("동기화 요청 처리 실패")
            try:
                self._reply(500, {"error": f"기준 컴퓨터에서 오류가 났어요: {e}"})
            except Exception:
                pass
        finally:
            _unlink(tmp)

    def _send_file(self, doc_id: str, req_sig: str, key: str):
        path = library.resolve(doc_id) if _DOC_ID.match(doc_id or "") else None
        if not path:
            return self._reply(404, {"error": "no file"}, req_sig, key)
        size = os.path.getsize(path)
        file_hash = _hash_path(path)
        self.send_response(200)
        self.send_header("Content-Type", "application/pdf")
        self.send_header("Content-Length", str(size))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-SP-Sign", sign_response_hash(key, req_sig, file_hash))
        self.end_headers()
        with open(path, "rb") as f:
            shutil.copyfileobj(f, self.wfile, 1 << 20)


def _host_hello(dev: str, req: dict) -> dict:
    return {"device_id": db.device_id(), "device_name": device_name(), "app_version": config.APP_VERSION,
            "protocol": PROTOCOL, "rev": db.current_rev(), "time": time.time()}


def _host_exchange(dev: str, req: dict) -> dict:
    peer_id = str(req.get("from") or "")
    if peer_id != dev or not _UID.match(peer_id):
        raise SyncError("error", "보낸 기기 정보가 잘못됐어요.")
    changes = req.get("changes") or {}
    since = max(0, int(req.get("since") or 0))
    with _exchange_lock:
        res = apply_changes(changes)
        out = changes_since(since)
        db.save_peer(peer_id, name=str(req.get("from_name") or "")[:40], recv_rev=int(changes.get("rev") or 0),
                     sent_rev=since, last_sync=time.time(), last_error=None)
    _set_status(last_sync=time.time(), recv=res["applied"], peer_name=str(req.get("from_name") or ""),
                peer_version=str(req.get("app_version") or "")[:20])
    return {"device_id": db.device_id(), "device_name": device_name(), "changes": out,
            "ack_rev": int(changes.get("rev") or 0), "applied": res["applied"]}


# ================================================================== 교안 파일 주고받기
# 교안 id는 파일 내용의 sha256 앞 24자리라서, 받은 파일이 그 id와 맞는지 확인하면 중간에 바뀌거나 깨지지 않은 걸 알 수 있어요.

_tmp_lock = threading.Lock()


def _tmp_dir() -> Path:
    d = config.DATA_DIR / "sync_tmp"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _unlink(p: Path | None) -> None:
    if p is not None:
        try:
            p.unlink()
        except OSError:
            pass


def _hash_path(path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _receive_stream(stream, length: int) -> tuple[Path, str]:
    """stream에서 length 바이트를 임시 파일로 받으면서 sha256을 계산해요."""
    tmp = _tmp_dir() / f"recv-{secrets.token_hex(8)}.part"
    h = hashlib.sha256()
    remaining = length
    try:
        with open(tmp, "wb") as f:
            while remaining > 0:
                chunk = stream.read(min(1 << 20, remaining))
                if not chunk:
                    raise SyncError("offline", "교안 파일을 끝까지 받지 못했어요.")
                f.write(chunk)
                h.update(chunk)
                remaining -= len(chunk)
    except BaseException:
        _unlink(tmp)
        raise
    return tmp, h.hexdigest()


def library_files() -> list[dict]:
    """이 컴퓨터 교안 폴더의 PDF 목록 (id, 폴더, 파일 이름, 크기). 교안 폴더가 없으면 빈 목록."""
    try:
        res = library.scan()
    except Exception:
        log.exception("교안 폴더를 읽지 못했어요")
        return []
    if not res.get("ok"):
        return []
    return [{"id": d["id"], "folder": d["folder"], "name": d["file"], "size": d["size"]}
            for d in res["docs"] if not d.get("error")]


def _clean_folder(folder) -> str:
    """받은 폴더 경로를 이 컴퓨터에서 써도 되는 이름들로만 남겨요. 이상하면 맨 위 폴더에 둬요."""
    parts = []
    for part in str(folder or "").replace("\\", "/").split("/")[:8]:
        if not part:
            continue
        try:
            parts.append(library.validate_name(part))
        except library.ApiError:
            return ""
    return "/".join(parts)


def save_received_pdf(tmp: Path, body_hash: str, doc_id: str, folder: str, name: str) -> str:
    """받은 임시 파일을 교안 폴더의 같은 위치에 넣어요. 돌려주는 값: 'saved' | 'exists'. 문제가 있으면 SyncError.

    tmp는 이 함수가 옮기거나 지워요.
    """
    try:
        if not _DOC_ID.match(doc_id or "") or body_hash[:24] != doc_id:
            raise SyncError("error", "받은 교안 파일이 깨졌어요 (내용이 id와 달라요).")
        with open(tmp, "rb") as f:
            if not f.read(5).startswith(b"%PDF-"):
                raise SyncError("error", "받은 파일이 PDF가 아니에요.")
        try:
            root = library.root_dir()
        except library.ApiError:
            raise SyncError("setup", "이 컴퓨터에 교안 폴더가 정해지지 않았어요.")
        with _tmp_lock:
            if library.resolve(doc_id):
                return "exists"
            dest = library.safe_join(root, _clean_folder(folder))
            dest.mkdir(parents=True, exist_ok=True)
            fname = library.safe_filename(Path(str(name or "").replace("\\", "/")).name)
            if not fname.lower().endswith(".pdf"):
                fname += ".pdf"
            target = library.unique_dest(dest, fname)
            part = dest / f".~sync-{secrets.token_hex(6)}.part"
            try:
                shutil.move(str(tmp), str(part))
                os.replace(part, target)
            finally:
                _unlink(part)
            try:
                pdfdoc.page_count(str(target))
            except pdfdoc.PdfError:
                _unlink(target)
                raise SyncError("error", "받은 교안 파일을 열 수 없어요.")
            log.info("교안을 받았어요: %s", library.rel_of(root, target))
        return "saved"
    finally:
        _unlink(tmp)


def _after_files_saved() -> None:
    try:
        library.scan()
    except Exception:
        log.exception("교안 폴더를 다시 읽지 못했어요")
    db.bump_data_version()


def _host_files(dev: str, req: dict) -> dict:
    try:
        library.root_dir()
        can_receive = True
    except library.ApiError:
        can_receive = False
    return {"files": library_files(), "can_receive": can_receive, "max_bytes": library.MAX_PDF_BYTES}


def _host_put_file(query: dict, tmp: Path, body_hash: str) -> dict:
    try:
        r = save_received_pdf(tmp, body_hash, query.get("id") or "", query.get("folder") or "", query.get("name") or "")
    except SyncError as e:
        return {"ok": False, "error": e.message}
    if r == "saved":
        _after_files_saved()
    return {"ok": True, "result": r}


class _DualStackServer(ThreadingHTTPServer):
    """IPv4와 IPv6를 함께 받아요 (맥미니.local 이 IPv6로 풀려도 접속되게)."""
    address_family = socket.AF_INET6
    daemon_threads = True

    def server_bind(self):
        try:
            self.socket.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 0)
        except (OSError, AttributeError):
            pass
        super().server_bind()


class _V4Server(ThreadingHTTPServer):
    daemon_threads = True


def start_host(port: int) -> None:
    global _host, _host_port, _host_error
    with _host_lock:
        if _host is not None and _host_port == port:
            return
        stop_host()
        try:
            try:
                srv = _DualStackServer(("::", port), _HostHandler)
            except OSError:
                srv = _V4Server(("0.0.0.0", port), _HostHandler)
        except OSError as e:
            _host_error = f"포트 {port}를 열지 못했어요. 다른 프로그램이 쓰고 있을 수 있어요. ({e})"
            log.warning("동기화 서버 시작 실패: %s", e)
            return
        _host, _host_port, _host_error = srv, port, ""
        threading.Thread(target=srv.serve_forever, name="sync-host", daemon=True).start()
        log.info("동기화 서버를 열었어요: 포트 %s", port)


def stop_host() -> None:
    global _host, _host_port
    with _host_lock:
        if _host is None:
            return
        try:
            _host.shutdown()
            _host.server_close()
        except Exception:
            log.exception("동기화 서버 종료 실패")
        _host, _host_port = None, 0
        log.info("동기화 서버를 닫았어요")


# ================================================================== 맞추기 컴퓨터 (client)

_opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))  # 집 와이파이 안이라 프록시를 쓰지 않아요
_client_lock = threading.Lock()


def _request(host: str, port: int, key: str, method: str, path: str, obj: dict | None, timeout: float) -> dict:
    body = json.dumps(obj, ensure_ascii=False).encode("utf-8") if obj is not None else b""
    ts = str(int(time.time()))
    nonce = secrets.token_hex(16)
    sig = sign(key, method, path, ts, body, nonce)
    netloc = f"[{host}]" if ":" in host else host
    req = urllib.request.Request(
        f"http://{netloc}:{port}{path}", data=body if method == "POST" else None, method=method,
        headers={"Content-Type": "application/json", "X-SP-Device": db.device_id(), "X-SP-Time": ts,
                 "X-SP-Nonce": nonce, "X-SP-Sign": sig},
    )
    try:
        with _opener.open(req, timeout=timeout) as resp:
            data = resp.read(MAX_BODY + 1)
            rsig = resp.headers.get("X-SP-Sign") or ""
    except urllib.error.HTTPError as e:
        try:
            info = json.loads(e.read(65536).decode("utf-8"))
        except Exception:
            info = {}
        if e.code == 401:
            raise SyncError("auth", "동기화 키가 맞지 않아요.")
        if e.code == 429:
            raise SyncError("auth", "틀린 키가 여러 번 들어와서 기준 컴퓨터가 잠깐 막았어요. 키를 확인하고 10분 뒤에 다시 해 주세요.")
        if e.code == 403 and info.get("error") == "clock":
            diff = abs(time.time() - float(info.get("server_time") or 0))
            raise SyncError("clock", f"두 컴퓨터의 시계를 맞춰 주세요. (차이 약 {int(diff // 60)}분)")
        if e.code == 404:
            raise SyncError("error", "그 주소에는 StudyPin 동기화가 없어요. 주소와 포트를 확인해 주세요.")
        raise SyncError("error", info.get("error") or f"기준 컴퓨터가 오류를 돌려줬어요 ({e.code}).")
    except (urllib.error.URLError, socket.timeout, TimeoutError, ConnectionError, OSError):
        raise SyncError("offline", "기준 컴퓨터에 연결되지 않음")
    if not hmac.compare_digest(sign_response(key, sig, data), rsig.lower()):
        raise SyncError("auth", "기준 컴퓨터의 응답을 확인하지 못했어요. 동기화 키를 확인해 주세요.")
    try:
        out = json.loads(data.decode("utf-8"))
    except ValueError:
        raise SyncError("error", "기준 컴퓨터의 응답을 읽지 못했어요.")
    if not isinstance(out, dict):
        raise SyncError("error", "기준 컴퓨터의 응답을 읽지 못했어요.")
    return out


def _signed_headers(key: str, method: str, path: str, body_hash: str) -> tuple[dict, str]:
    ts = str(int(time.time()))
    nonce = secrets.token_hex(16)
    sig = sign_hash(key, method, path, ts, body_hash, nonce)
    return {"X-SP-Device": db.device_id(), "X-SP-Time": ts, "X-SP-Nonce": nonce, "X-SP-Sign": sig}, sig


def _url(host: str, port: int, path: str) -> str:
    netloc = f"[{host}]" if ":" in host else host
    return f"http://{netloc}:{port}{path}"


def _http_error(e: urllib.error.HTTPError) -> SyncError:
    try:
        info = json.loads(e.read(65536).decode("utf-8"))
    except Exception:
        info = {}
    if e.code in (401, 429):
        return SyncError("auth", "동기화 키가 맞지 않아요." if e.code == 401 else "기준 컴퓨터가 잠깐 막았어요.")
    if e.code == 404:
        return SyncError("error", "기준 컴퓨터에 그 교안이 없어요." if info.get("error") == "no file"
                         else "기준 컴퓨터가 교안 주고받기를 지원하지 않아요. 기준 컴퓨터의 StudyPin을 업데이트해 주세요.")
    if e.code == 413:
        return SyncError("error", "교안 파일이 너무 커요.")
    return SyncError("error", info.get("error") or f"기준 컴퓨터가 오류를 돌려줬어요 ({e.code}).")


def download_file(host: str, port: int, key: str, f: dict) -> str:
    path = "/sync/file?id=" + quote(f["id"], safe="")
    headers, sig = _signed_headers(key, "GET", path, hashlib.sha256(b"").hexdigest())
    req = urllib.request.Request(_url(host, port, path), method="GET", headers=headers)
    try:
        with _opener.open(req, timeout=FILE_TIMEOUT) as resp:
            length = int(resp.headers.get("Content-Length") or -1)
            if length < 0 or length > library.MAX_PDF_BYTES:
                raise SyncError("error", "교안 파일 크기를 알 수 없거나 너무 커요.")
            rsig = (resp.headers.get("X-SP-Sign") or "").lower()
            tmp, body_hash = _receive_stream(resp, length)
    except urllib.error.HTTPError as e:
        raise _http_error(e)
    except (urllib.error.URLError, socket.timeout, TimeoutError, ConnectionError, OSError):
        raise SyncError("offline", "교안을 받는 중에 연결이 끊겼어요.")
    if not hmac.compare_digest(sign_response_hash(key, sig, body_hash), rsig):
        _unlink(tmp)
        raise SyncError("auth", "기준 컴퓨터의 응답을 확인하지 못했어요.")
    return save_received_pdf(tmp, body_hash, f["id"], f.get("folder") or "", f.get("name") or "")


def upload_file(host: str, port: int, key: str, f: dict, local_path: str) -> str:
    path = ("/sync/file?id=" + quote(f["id"], safe="") + "&folder=" + quote(f.get("folder") or "", safe="")
            + "&name=" + quote(f.get("name") or "", safe=""))
    size = os.path.getsize(local_path)
    headers, sig = _signed_headers(key, "POST", path, _hash_path(local_path))
    headers.update({"Content-Type": "application/pdf", "Content-Length": str(size)})
    try:
        with open(local_path, "rb") as body:
            req = urllib.request.Request(_url(host, port, path), data=body, method="POST", headers=headers)
            with _opener.open(req, timeout=FILE_TIMEOUT) as resp:
                data = resp.read(65536)
                rsig = (resp.headers.get("X-SP-Sign") or "").lower()
    except urllib.error.HTTPError as e:
        raise _http_error(e)
    except (urllib.error.URLError, socket.timeout, TimeoutError, ConnectionError, OSError):
        raise SyncError("offline", "교안을 보내는 중에 연결이 끊겼어요.")
    if not hmac.compare_digest(sign_response(key, sig, data), rsig):
        raise SyncError("auth", "기준 컴퓨터의 응답을 확인하지 못했어요.")
    out = json.loads(data.decode("utf-8"))
    return str(out.get("result") or "")


_file_failed: dict[str, float] = {}  # 교안 id -> 마지막으로 실패한 시각


def sync_files(host: str, port: int, key: str) -> dict:
    """기준 컴퓨터와 교안 PDF를 맞춰요. 한쪽에만 있는 파일을 같은 폴더, 같은 이름으로 복사해요.

    지우거나 옮긴 것은 따라가지 않아요 (없는 쪽에 다시 복사돼요).
    """
    try:
        library.root_dir()
    except library.ApiError:
        return {"got": 0, "gave": 0, "errors": 0, "skipped": "이 컴퓨터에 교안 폴더가 정해지지 않았어요."}
    try:
        remote = _request(host, port, key, "GET", "/sync/files", None, REQUEST_TIMEOUT)
    except SyncError as e:
        if e.kind == "error":  # 예전 버전 기준 컴퓨터 (교안 주고받기 없음)
            return {"got": 0, "gave": 0, "errors": 0, "skipped": "기준 컴퓨터의 StudyPin이 교안 주고받기를 지원하지 않아요."}
        raise
    theirs = [f for f in (remote.get("files") or []) if isinstance(f, dict) and _DOC_ID.match(str(f.get("id") or ""))]
    mine = library_files()
    my_ids = {f["id"] for f in mine}
    their_ids = {f["id"] for f in theirs}
    now = time.time()
    todo_get = [f for f in theirs if f["id"] not in my_ids and now - _file_failed.get(f["id"], 0) > FILE_RETRY]
    todo_put = [] if not remote.get("can_receive") else \
        [f for f in mine if f["id"] not in their_ids and now - _file_failed.get(f["id"], 0) > FILE_RETRY]
    got = gave = errors = 0
    total = len(todo_get) + len(todo_put)
    done = 0
    for kind, f in [("get", f) for f in todo_get] + [("put", f) for f in todo_put]:
        done += 1
        _set_status(message=f"교안 {'받는' if kind == 'get' else '보내는'} 중 ({done}/{total}): {f.get('name')}")
        try:
            if kind == "get":
                if int(f.get("size") or 0) > library.MAX_PDF_BYTES:
                    raise SyncError("error", "300MB보다 큰 교안이에요.")
                got += download_file(host, port, key, f) == "saved"
            else:
                local = library.resolve(f["id"])
                if local:
                    gave += upload_file(host, port, key, f, local) == "saved"
                    log.info("교안을 보냈어요: %s", f"{f['folder']}/{f['name']}".lstrip("/"))
        except SyncError as e:
            if e.kind in ("offline", "auth"):
                raise
            errors += 1
            _file_failed[f["id"]] = time.time()
            log.warning("교안 %s 실패 (%s): %s", "받기" if kind == "get" else "보내기", f.get("name"), e.message)
    if got:
        _after_files_saved()
    return {"got": got, "gave": gave, "errors": errors}


def _client_target(host_text: str | None = None, key: str | None = None) -> tuple[str, int, str]:
    s = config.get()
    key = key if key is not None else s.get("sync_key") or ""
    if not valid_key(key):
        raise SyncError("setup", "동기화 키를 입력해 주세요." if not key else "동기화 키 형식이 맞지 않아요.")
    host, port = parse_host(host_text if host_text is not None else s.get("sync_host") or "",
                            int(s.get("sync_port") or config.DEFAULTS["sync_port"]))
    return host, port, key


def hello(host_text: str | None = None, key: str | None = None, timeout: float = HELLO_TIMEOUT) -> dict:
    host, port, key = _client_target(host_text, key)
    info = _request(host, port, key, "GET", "/sync/hello", None, timeout)
    if info.get("device_id") == db.device_id():
        raise SyncError("error", "이 컴퓨터 자신이에요. 기준 컴퓨터의 주소를 입력해 주세요.")
    return info


def sync_once(timeout: float = REQUEST_TIMEOUT) -> dict:
    """기준 컴퓨터와 한 번 주고받아요. 실패하면 SyncError. 실패해도 cursor는 그대로라 다음에 다시 보내요."""
    if config.get().get("sync_role") != "client":
        raise SyncError("setup", "이 컴퓨터는 '기준 컴퓨터와 맞추기'로 설정되어 있지 않아요.")
    with _client_lock:
        _set_status(syncing=True, last_attempt=time.time())
        try:
            host, port, key = _client_target()
            info = hello(timeout=min(HELLO_TIMEOUT, timeout))
            peer_id = str(info.get("device_id") or "")
            if not _UID.match(peer_id):
                raise SyncError("error", "기준 컴퓨터의 응답이 잘못됐어요.")
            peer = db.get_peer(peer_id) or {}
            recv = int(peer.get("recv_rev") or 0)
            sent = int(peer.get("sent_rev") or 0)
            # 어느 쪽이든 DB를 예전 백업으로 되돌렸다면 처음부터 다시 맞춰요 (합치기가 멱등이라 안전해요)
            if recv > int(info.get("rev") or 0):
                recv = 0
            if sent > db.current_rev():
                sent = 0
            # 기준 컴퓨터가 0.4.x 일 때 보낸 메모는 내용이 버려졌어요. 0.5.0 이상으로 올라오면 처음부터 다시 보내요
            memo_key = f"memo_ok:{peer_id}"
            memo_ok = updater.version_tuple(str(info.get("app_version") or "0")) >= (0, 5, 0)
            if memo_ok and db.get_meta(memo_key) != "1":
                sent = 0
            name = str(info.get("device_name") or "기준 컴퓨터")
            _set_status(peer_version=str(info.get("app_version") or "")[:20])
            got = given = 0
            for _ in range(MAX_ROUNDS):
                out = changes_since(sent)
                resp = _request(host, port, key, "POST", "/sync/exchange",
                                {"from": db.device_id(), "from_name": device_name(), "changes": out, "since": recv,
                                 "app_version": config.APP_VERSION},
                                timeout)
                incoming = resp.get("changes") or {}
                res = apply_changes(incoming)
                recv = int(incoming.get("rev") or recv)
                sent = int(resp.get("ack_rev") or sent)
                got += res["applied"]
                given += int(resp.get("applied") or 0)
                db.save_peer(peer_id, name=name, recv_rev=recv, sent_rev=sent, last_sync=time.time(), last_error=None)
                if not (out.get("has_more") or incoming.get("has_more")):
                    break
            db.set_meta(memo_key, 1 if memo_ok else 0)
            files = sync_files(host, port, key)
            msg = files.get("skipped") or (f"교안 {files['errors']}개를 주고받지 못했어요. 30분 뒤에 다시 해 봐요."
                                            if files["errors"] else "")
            _set_status(state="ok", message=msg, last_sync=time.time(), recv=got, sent=given, peer_name=name,
                        files_recv=files["got"], files_sent=files["gave"])
            if got or given:
                log.info("동기화: 받은 변경 %s, 보낸 변경 %s", got, given)
            return {"ok": True, "recv": got, "sent": given, "peer_name": name,
                    "files_recv": files["got"], "files_sent": files["gave"], "files_note": msg}
        except SyncError as e:
            _set_status(state=e.kind, message=e.message)
            raise
        except Exception as e:
            log.exception("동기화 실패")
            _set_status(state="error", message=f"동기화 중 오류가 났어요: {e}")
            raise SyncError("error", f"동기화 중 오류가 났어요: {e}")
        finally:
            _set_status(syncing=False)


class _ClientLoop:
    def __init__(self):
        self.stop_event = threading.Event()
        self.wake_event = threading.Event()
        self.thread = threading.Thread(target=self.run, name="sync-client", daemon=True)

    def run(self):
        delay = FIRST_DELAY
        while not self.stop_event.is_set():
            self.wake_event.wait(delay)
            self.wake_event.clear()
            if self.stop_event.is_set():
                break
            try:
                sync_once()
                delay = INTERVAL
            except SyncError as e:
                if e.kind != "offline":
                    log.info("동기화 실패 (%s): %s", e.kind, e.message)
                delay = INTERVAL if delay < INTERVAL else min(MAX_INTERVAL, delay * 2)
            except Exception:
                log.exception("동기화 루프 오류")
                delay = MAX_INTERVAL


_loop: _ClientLoop | None = None


def _start_client() -> None:
    global _loop
    if _loop is None:
        _loop = _ClientLoop()
        _loop.thread.start()
        _set_status(state="idle", message="곧 동기화해요.")
    else:
        _loop.wake_event.set()


def _stop_client() -> None:
    global _loop
    if _loop is not None:
        _loop.stop_event.set()
        _loop.wake_event.set()
        _loop = None


# ================================================================== 시작, 설정 변경, 종료

def reconfigure() -> None:
    """설정의 역할에 맞게 서버/클라이언트를 켜고 꺼요. 앱 시작과 설정 저장 때 불러요."""
    s = config.get()
    role = s.get("sync_role", "off")
    if role == "host":
        _stop_client()
        start_host(int(s.get("sync_port") or config.DEFAULTS["sync_port"]))
    elif role == "client":
        stop_host()
        _start_client()
    else:
        stop_host()
        _stop_client()
        _set_status(state="off", message="")


def shutdown(final_sync_seconds: float = 5.0) -> None:
    """앱을 끌 때: 클라이언트면 마지막으로 한 번 (최대 5초) 동기화해요."""
    if config.get().get("sync_role") == "client" and _loop is not None:
        t = threading.Thread(target=lambda: _quiet(sync_once, min(REQUEST_TIMEOUT, final_sync_seconds)), daemon=True)
        t.start()
        t.join(final_sync_seconds)
    _stop_client()
    stop_host()


def _quiet(fn, *args):
    try:
        fn(*args)
    except Exception:
        pass
