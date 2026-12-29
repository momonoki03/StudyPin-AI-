"""앱 화면과 파이썬 사이를 잇는 로컬 서버 (내 컴퓨터 안에서만 열려요).

127.0.0.1에만 열리고, 실행할 때마다 바뀌는 비밀 토큰이 있어야 API를 쓸 수 있어요.
"""
from __future__ import annotations

import hmac
import json
import logging
import os
import re
import secrets
import subprocess
import sys
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from . import ai, config, db, library, pdfdoc, sync, updater

log = logging.getLogger("studypin.server")

TOKEN = secrets.token_urlsafe(24)
PORT = 0
WINDOW = None  # pywebview 창 (네이티브 모드일 때)
RESTART = False  # True면 앱이 꺼진 뒤 새로 켜요 (업데이트 후)
NATIVE = False
LAST_HEARTBEAT = 0.0

_ROUTES: list = []


def route(method: str, pattern: str):
    rx = re.compile("^" + pattern + "$")

    def deco(fn):
        _ROUTES.append((method, rx, fn))
        return fn

    return deco


ApiError = library.ApiError  # 화면에 보여 줄 오류 (library.py에서 함께 써요)


STATIC_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".ico": "image/x-icon",
}


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "StudyPin"

    def log_message(self, fmt, *args):  # 콘솔 없이 실행해도 문제없게 조용히
        pass

    def do_GET(self):
        self._handle("GET")

    def do_POST(self):
        self._handle("POST")

    # ---- 응답 도우미
    def _send(self, status: int, data: bytes, ctype: str, cache: str = "no-store"):
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", cache)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(data)

    def json(self, obj, status: int = 200):
        self._send(status, json.dumps(obj, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")

    def _body(self) -> dict:
        length = int(self.headers.get("Content-Length") or 0)
        if length <= 0:
            return {}
        raw = self.rfile.read(length)
        try:
            data = json.loads(raw.decode("utf-8"))
        except ValueError:
            raise ApiError(400, "잘못된 요청이에요.")
        return data if isinstance(data, dict) else {}

    def _static(self, rel: str):
        web = config.WEB_DIR.resolve()
        target = (web / rel).resolve()
        if web not in target.parents or not target.is_file():
            return self.json({"error": "not found"}, 404)
        ctype = STATIC_TYPES.get(target.suffix.lower(), "application/octet-stream")
        self._send(200, target.read_bytes(), ctype, cache="no-cache")

    def _handle(self, method: str):
        try:
            host = (self.headers.get("Host") or "").lower()
            if host not in (f"127.0.0.1:{PORT}", f"localhost:{PORT}"):
                return self.json({"error": "forbidden"}, 403)
            u = urlparse(self.path)
            path = u.path
            self.q = parse_qs(u.query)
            if method == "GET" and path in ("/", "/index.html"):
                return self._static("index.html")
            if method == "GET" and path.startswith("/static/"):
                return self._static(path[len("/static/"):])
            if not path.startswith("/api/"):
                return self.json({"error": "not found"}, 404)
            token = self.headers.get("X-StudyPin-Token") or (self.q.get("t") or [""])[0]
            if not hmac.compare_digest(token.encode(), TOKEN.encode()):
                return self.json({"error": "unauthorized"}, 401)
            # 업로드는 본문이 PDF 바이트라서 JSON으로 읽지 않고 라우트에서 직접 읽어요
            body = self._body() if method == "POST" and path != "/api/upload" else {}
            for m, rx, fn in _ROUTES:
                if m != method:
                    continue
                match = rx.match(path)
                if match:
                    result = fn(self, body, *match.groups())
                    if result is not None:
                        self.json(result)
                    return
            self.json({"error": "not found"}, 404)
        except ApiError as e:
            self.json({"error": e.message}, e.status)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass
        except pdfdoc.PdfError as e:
            self.json({"error": str(e)}, 422)
        except Exception as e:
            log.exception("요청 처리 실패: %s", self.path.split("?", 1)[0])
            try:
                self.json({"error": f"앱 내부 오류: {e}"}, 500)
            except Exception:
                pass

    def qp(self, name: str, default: str = "") -> str:
        return (self.q.get(name) or [default])[0]


def make_server(port: int = 0) -> ThreadingHTTPServer:
    global PORT
    httpd = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    httpd.daemon_threads = True
    PORT = httpd.server_address[1]
    return httpd


def app_url() -> str:
    return f"http://127.0.0.1:{PORT}/?t={TOKEN}"


# ------------------------------------------------------------------ 도우미

def _int(value, name: str) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        raise ApiError(400, f"{name} 값이 잘못됐어요.")


def _float01(value, name: str) -> float:
    try:
        v = float(value)
    except (TypeError, ValueError):
        raise ApiError(400, f"{name} 값이 잘못됐어요.")
    return min(1.0, max(0.0, v))


def _doc_path(doc_id: str) -> str:
    path = library.resolve(doc_id)
    if not path:
        raise ApiError(404, "PDF 파일을 찾을 수 없어요. 폴더에서 옮겨졌거나 내용이 바뀌었을 수 있어요.")
    return path


def _pin_out(p: dict) -> dict:
    if p.get("kind") == "memo":  # 메모 핀에는 질문, 답, 해결 표시가 없어요
        p = {k: p.get(k) for k in ("id", "num", "page", "x", "y", "title", "kind", "memo", "updated_at")}
        p["status"] = "open"
    job = ai.running_job(p["id"])
    return {
        "id": p["id"], "num": p["num"], "page": p["page"], "x": p["x"], "y": p["y"],
        "status": p["status"], "title": p.get("title") or "",
        "kind": p.get("kind") or "question", "memo": p.get("memo") or "",
        "msg_count": p.get("msg_count") or 0,
        "q_count": p.get("q_count") or 0,
        "answered": p.get("last_role") == "assistant",
        "answer_count": p.get("answer_count") or 0,
        "unreviewed": p.get("unreviewed") or 0,
        "flag": 1 if p.get("flag") else 0,
        "deep_sticky": 1 if p.get("deep_sticky") else 0,
        "running": bool(job), "job_id": job.id if job else None,
        "updated_at": p.get("updated_at"),
    }


def _get_pin(pin_id: str) -> dict:
    pin = db.get_pin(int(pin_id))
    if not pin or pin.get("deleted"):
        raise ApiError(404, "핀을 찾을 수 없어요. 다른 기기에서 삭제됐을 수 있어요.")
    return pin


def _question_pin(pin_id: str) -> dict:
    pin = _get_pin(pin_id)
    if pin["kind"] == "memo":
        raise ApiError(400, "메모 핀에는 질문할 수 없어요.")
    return pin


def _memo_text(body: dict) -> str:
    memo = body.get("memo")
    if not isinstance(memo, str):
        raise ApiError(400, "메모 값이 잘못됐어요.")
    memo = memo.strip()
    if len(memo) > db.MEMO_MAX:
        raise ApiError(400, f"메모는 {db.MEMO_MAX:,}자까지 쓸 수 있어요.")
    return memo


def _tier(body: dict) -> str | None:
    """화면에서 고른 단계. 'auto' 나 모르는 값이면 None (서버가 질문을 보고 골라요)."""
    tier = body.get("tier")
    return tier if tier in ai.TIERS else None


def _open_in_os(path: str) -> None:
    if sys.platform.startswith("win"):
        os.startfile(path)  # type: ignore[attr-defined]
    elif sys.platform == "darwin":
        subprocess.Popen(["open", path])
    else:
        subprocess.Popen(["xdg-open", path])


def _choose_folder(initial: str) -> str | None:
    if WINDOW is not None:
        import webview  # type: ignore

        kind = getattr(getattr(webview, "FileDialog", None), "FOLDER", None)
        if kind is None:
            kind = getattr(webview, "FOLDER_DIALOG")
        result = WINDOW.create_file_dialog(kind, directory=initial or "")
        if not result:
            return None
        return result[0] if isinstance(result, (list, tuple)) else str(result)
    # 브라우저 창 모드: tkinter 대화상자를 별도 프로세스로 띄워요
    script = (
        "import sys, tkinter as tk\n"
        "from tkinter import filedialog\n"
        "r = tk.Tk(); r.withdraw()\n"
        "try:\n    r.attributes('-topmost', True)\nexcept Exception:\n    pass\n"
        "p = filedialog.askdirectory(initialdir=sys.argv[1] or None, title='PDF 폴더 선택')\n"
        "sys.stdout.buffer.write((p or '').encode('utf-8'))\n"
    )
    kwargs: dict = dict(capture_output=True, timeout=900)
    if os.name == "nt":
        kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
    out = subprocess.run([sys.executable, "-c", script, initial or ""], **kwargs)
    if out.returncode != 0:
        raise ApiError(501, "폴더 선택 창을 열 수 없어요. 경로를 직접 붙여넣어 주세요.")
    path = out.stdout.decode("utf-8", "replace").strip()
    return path or None


def _choose_pdfs() -> list[str]:
    """PDF 파일 선택 창 (여러 개 선택 가능). 경로만 돌려주고 복사는 하지 않아요."""
    downloads = Path.home() / "Downloads"
    initial = str(downloads) if downloads.is_dir() else ""
    if WINDOW is not None:
        import webview  # type: ignore

        kind = getattr(getattr(webview, "FileDialog", None), "OPEN", None) or webview.OPEN_DIALOG
        try:
            result = WINDOW.create_file_dialog(kind, directory=initial, allow_multiple=True,
                                               file_types=("PDF 파일 (*.pdf)",))
        except ValueError:  # 오래된 pywebview가 한글 설명을 못 읽을 때
            result = WINDOW.create_file_dialog(kind, directory=initial, allow_multiple=True,
                                               file_types=("PDF files (*.pdf)",))
        if not result:
            return []
        return [str(p) for p in result] if isinstance(result, (list, tuple)) else [str(result)]
    # 브라우저 창 모드: tkinter 대화상자를 별도 프로세스로 띄워요
    script = (
        "import sys, tkinter as tk\n"
        "from tkinter import filedialog\n"
        "r = tk.Tk(); r.withdraw()\n"
        "try:\n    r.attributes('-topmost', True)\nexcept Exception:\n    pass\n"
        "ps = filedialog.askopenfilenames(initialdir=sys.argv[1] or None, title='추가할 PDF 선택',\n"
        "                                 filetypes=[('PDF', '*.pdf')])\n"
        "sys.stdout.buffer.write('\\n'.join(ps or ()).encode('utf-8'))\n"
    )
    kwargs: dict = dict(capture_output=True, timeout=900)
    if os.name == "nt":
        kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
    out = subprocess.run([sys.executable, "-c", script, initial], **kwargs)
    if out.returncode != 0:
        raise ApiError(501, "파일 선택 창을 열 수 없어요. 교안 목록에 PDF를 끌어다 놓아 주세요.")
    return [line.strip() for line in out.stdout.decode("utf-8", "replace").splitlines() if line.strip()]


# ------------------------------------------------------------------ 라우트

@route("GET", "/api/state")
def r_state(h, body):
    s = config.get()
    lib = s.get("library_dir") or ""
    return {
        "settings": config.public(s),
        "needs_setup": not lib or not Path(lib).expanduser().is_dir(),
        "suggested_library": config.suggested_library_dir(),
        "native": NATIVE,
        "platform": sys.platform,
        "version": config.APP_VERSION,
        "data_dir": str(config.DATA_DIR),
        "claude_detected": ai.find_claude(s.get("claude_path", "")),
        "api_models": config.API_MODELS,
        "claude_models": config.CLAUDE_MODELS,
        "data_version": db.data_version(),
    }


@route("POST", "/api/settings")
def r_settings(h, body):
    changes: dict = {}
    for key in ("backend", "claude_path", "claude_model", "api_model", "local_url", "local_model", "custom_instructions",
                "split", "fit_mode", "panel_hidden", "pins_hidden", "model_mode", "summary_tier",
                "pin_mode", "pin_buttons", "symbol_map",
                *config.TIER_MODEL_KEYS,
                "sync_role", "sync_port", "sync_host", "device_name"):
        if key in body:
            changes[key] = body[key]
    if body.get("sync_key"):
        if not sync.valid_key(str(body["sync_key"])):
            raise ApiError(400, "동기화 키 형식이 맞지 않아요. 기준 컴퓨터 화면의 키를 그대로 붙여넣어 주세요.")
        changes["sync_key"] = sync.format_key(str(body["sync_key"]))
    if body.get("api_key"):
        changes["api_key"] = str(body["api_key"]).strip()
    if body.get("clear_api_key"):
        changes["api_key"] = ""
    if "library_dir" in body:
        raw = str(body.get("library_dir") or "").strip().strip('"')
        if not raw:
            raise ApiError(400, "폴더 경로를 입력해 주세요.")
        p = Path(raw).expanduser()
        if body.get("create_dir") and not p.exists():
            try:
                p.mkdir(parents=True, exist_ok=True)
            except OSError as e:
                raise ApiError(400, f"폴더를 만들 수 없어요: {e}")
        if not p.is_dir():
            raise ApiError(400, f"폴더를 찾을 수 없어요: {p}")
        changes["library_dir"] = str(p.resolve())
    before = config.get()
    s = config.update(changes)
    if any(before.get(k) != s.get(k) for k in ("sync_role", "sync_port", "sync_host", "sync_key")):
        sync.reconfigure()
    return {"settings": config.public(s), "claude_detected": ai.find_claude(s.get("claude_path", ""))}


@route("POST", "/api/choose_folder")
def r_choose_folder(h, body):
    initial = str(body.get("initial") or config.get().get("library_dir") or "")
    return {"path": _choose_folder(initial)}


@route("POST", "/api/open_folder")
def r_open_folder(h, body):
    which = body.get("which") or "library"
    path = str(config.DATA_DIR) if which == "data" else config.get().get("library_dir")
    if which == "library" and body.get("sub"):  # 교안 폴더 안의 하위 폴더 (서재 밖은 거부)
        path = str(library.safe_join(library.root_dir(), str(body["sub"])))
    if not path or not Path(path).is_dir():
        raise ApiError(404, "폴더를 찾을 수 없어요.")
    _open_in_os(path)
    return {"ok": True}


@route("POST", "/api/open_url")
def r_open_url(h, body):
    url = str(body.get("url") or "")
    if not re.match(r"^https?://", url):
        raise ApiError(400, "열 수 없는 주소예요.")
    webbrowser.open(url)
    return {"ok": True}


@route("GET", "/api/library")
def r_library(h, body):
    return library.scan()


# ---- 과목 폴더, PDF 추가

@route("POST", "/api/folders")
def r_folders(h, body):
    path = library.create_folder(str(body.get("parent") or ""), str(body.get("name") or ""))
    return {"ok": True, "path": path}


@route("POST", "/api/choose_pdfs")
def r_choose_pdfs(h, body):
    files = []
    for raw in _choose_pdfs():
        p = Path(raw)
        if p.suffix.lower() == ".pdf" and p.is_file():
            files.append({"path": str(p), "name": p.name, "size": p.stat().st_size})
    return {"files": files}


@route("POST", "/api/import")
def r_import(h, body):
    files = body.get("files")
    return library.import_files(files if isinstance(files, list) else [], str(body.get("folder") or ""),
                                str(body.get("new_folder") or ""))


@route("POST", "/api/upload")
def r_upload(h, body):
    # 오류로 본문을 다 읽지 못해도 다음 요청이 꼬이지 않게 응답 후 연결을 닫아요
    h.close_connection = True
    try:
        length = int(h.headers.get("Content-Length") or 0)
    except ValueError:
        raise ApiError(400, "잘못된 요청이에요.")
    return library.save_upload(h.rfile, length, h.qp("folder"), h.qp("name"))


@route("POST", "/api/move_doc")
def r_move_doc(h, body):
    folder = library.move_doc(str(body.get("id") or ""), str(body.get("folder") or ""))
    return {"ok": True, "folder": folder}


@route("GET", "/api/doc")
def r_doc(h, body):
    doc_id = h.qp("id")
    pins = [_pin_out(p) for p in db.list_pins(doc_id)]
    review = ai.running_review(doc_id)
    review = review.snapshot() if review else None
    if h.qp("pins_only"):
        return {"pins": pins, "review_job": review}
    path = _doc_path(doc_id)
    doc = db.get_document(doc_id) or {}
    sizes = pdfdoc.page_sizes(path)
    db.touch_opened(doc_id)
    last = min(max(0, doc.get("last_page") or 0), max(0, len(sizes) - 1))
    return {
        "id": doc_id, "title": doc.get("title") or Path(path).stem, "file": Path(path).name,
        "pages": sizes, "last_page": last, "pins": pins, "review_job": review,
    }


@route("GET", "/api/page")
def r_page(h, body):
    doc_id = h.qp("id")
    page = _int(h.qp("p", "0"), "페이지")
    width = _int(h.qp("w", "1600"), "폭")
    data = pdfdoc.render_page(_doc_path(doc_id), doc_id, page, width)
    h._send(200, data, "image/jpeg", cache="private, max-age=31536000, immutable")
    return None


@route("POST", "/api/progress")
def r_progress(h, body):
    doc_id = str(body.get("id") or "")
    page = _int(body.get("page"), "페이지")
    if db.get_document(doc_id):
        db.set_progress(doc_id, max(0, page))
    return {"ok": True}


@route("POST", "/api/pins")
def r_create_pin(h, body):
    doc_id = str(body.get("doc_id") or "")
    question = str(body.get("question") or "").strip()
    if not question:
        raise ApiError(400, "질문을 입력해 주세요.")
    if not db.get_document(doc_id):
        raise ApiError(404, "문서를 찾을 수 없어요.")
    page = _int(body.get("page"), "페이지")
    x = _float01(body.get("x"), "x")
    y = _float01(body.get("y"), "y")
    title = re.sub(r"\s+", " ", question)[:80]
    pin = db.create_pin(doc_id, page, x, y, title)
    msg_id = db.add_message(pin["id"], "user", question)
    job = ai.start_job(pin["id"], _tier(body))
    pin = dict(pin, msg_count=1, last_role="user")
    return {"pin": _pin_out(pin), "message": {"id": msg_id, "role": "user", "content": question},
            "job_id": job.id}


@route("POST", "/api/memos")
def r_create_memo(h, body):
    """메모 핀 만들기 (AI는 부르지 않아요)."""
    doc_id = str(body.get("doc_id") or "")
    memo = _memo_text(body)
    if not memo:
        raise ApiError(400, "메모를 입력해 주세요.")
    doc = db.get_document(doc_id)
    if not doc:
        raise ApiError(404, "문서를 찾을 수 없어요.")
    page = _int(body.get("page"), "페이지")
    if page < 0 or (doc["page_count"] and page >= doc["page_count"]):
        raise ApiError(400, "페이지 값이 잘못됐어요.")
    pin = db.create_memo_pin(doc_id, page, _float01(body.get("x"), "x"), _float01(body.get("y"), "y"), memo)
    return {"pin": _pin_out(pin)}


@route("POST", r"/api/pins/(\d+)/memo")
def r_memo(h, body, pin_id):
    pin = _get_pin(pin_id)
    if pin["kind"] != "memo":
        raise ApiError(400, "질문 핀에는 메모를 쓸 수 없어요.")
    memo = _memo_text(body)
    if memo != pin["memo"]:
        pin = db.set_memo(pin["id"], memo)
    return {"pin": _pin_out(pin)}


@route("GET", r"/api/pins/(\d+)")
def r_pin(h, body, pin_id):
    pin = _get_pin(pin_id)
    msgs = db.list_messages(pin["id"])
    job = ai.running_job(pin["id"])
    reviewed = {m.get("review_of") for m in msgs if m.get("kind") == "review"}
    pin_info = dict(pin, msg_count=len(msgs), last_role=msgs[-1]["role"] if msgs else None,
                    q_count=sum(1 for m in msgs if m["role"] == "user" and m.get("kind") != "deeper"),
                    answer_count=sum(1 for m in msgs if m["role"] == "assistant" and not m.get("kind")),
                    unreviewed=sum(1 for m in msgs if m["role"] == "assistant" and not m.get("kind")
                                   and (m.get("ai") or "").startswith("local:") and m.get("uid") not in reviewed))
    return {
        "pin": _pin_out(pin_info),
        "messages": [{"id": m["id"], "uid": m.get("uid"), "role": m["role"], "content": m["content"],
                      "created_at": m["created_at"], "ai": m.get("ai"), "kind": m.get("kind"),
                      "verdict": m.get("verdict"), "review_of": m.get("review_of"),
                      "model": m.get("model"), "tier": m.get("tier"), "tier_reason": m.get("tier_reason")}
                     for m in msgs],
        "job": job.snapshot() if job else None,
    }


@route("POST", r"/api/pins/(\d+)/ask")
def r_ask(h, body, pin_id):
    pin = _question_pin(pin_id)
    question = str(body.get("question") or "").strip()
    if not question:
        raise ApiError(400, "질문을 입력해 주세요.")
    if ai.running_job(pin["id"]):
        raise ApiError(409, "아직 답변을 쓰는 중이에요. 끝난 뒤에 다시 물어봐 주세요.")
    msg_id = db.add_message(pin["id"], "user", question)
    if pin["status"] == "resolved":
        db.set_pin_status(pin["id"], "open")
    job = ai.start_job(pin["id"], _tier(body))
    return {"message": {"id": msg_id, "role": "user", "content": question}, "job_id": job.id}


@route("POST", r"/api/pins/(\d+)/deeper")
def r_deeper(h, body, pin_id):
    """[더 깊게 다시 답하기]: 마지막 답을 '깊게' 단계 모델로 다시 받아요. 이 핀은 해결할 때까지 계속 깊게 답해요."""
    pin = _question_pin(pin_id)
    if not ai.routing_on(config.get()):
        raise ApiError(400, "설정의 모델 선택이 '자동'일 때만 쓸 수 있어요.")
    if ai.running_job(pin["id"]):
        raise ApiError(409, "아직 답변을 쓰는 중이에요. 끝난 뒤에 다시 눌러 주세요.")
    msgs = [m for m in db.list_messages(pin["id"]) if m.get("kind") != "review"]
    if not msgs or msgs[-1]["role"] != "assistant":
        raise ApiError(400, "먼저 답을 받은 뒤에 눌러 주세요.")
    if msgs[-1].get("tier") == "deep":
        raise ApiError(400, "이미 깊게 답한 질문이에요.")
    msg_id = db.add_message(pin["id"], "user", ai.DEEPER_TEXT, kind="deeper")
    if pin["status"] == "resolved":
        db.set_pin_status(pin["id"], "open")
    db.set_deep_sticky(pin["id"], 1)
    job = ai.start_job(pin["id"], "deeper")
    return {"message": {"id": msg_id, "role": "user", "content": ai.DEEPER_TEXT, "kind": "deeper"},
            "job_id": job.id}


@route("POST", r"/api/pins/(\d+)/retry")
def r_retry(h, body, pin_id):
    pin = _question_pin(pin_id)
    msgs = db.list_messages(pin["id"])
    if not msgs or msgs[-1]["role"] != "user":
        raise ApiError(400, "다시 보낼 질문이 없어요.")
    job = ai.start_job(pin["id"])
    return {"job_id": job.id}


@route("POST", r"/api/pins/(\d+)/status")
def r_status(h, body, pin_id):
    pin = _question_pin(pin_id)
    status = body.get("status")
    if status not in ("open", "resolved"):
        raise ApiError(400, "상태 값이 잘못됐어요.")
    db.set_pin_status(pin["id"], status)
    return {"ok": True, "status": status}


@route("POST", r"/api/pins/(\d+)/flag")
def r_flag(h, body, pin_id):
    """빨간 핀 표시를 끄거나 켜요 ([확인했어요] 버튼)."""
    pin = _question_pin(pin_id)
    flag = 1 if body.get("flag") else 0
    if (pin.get("flag") or 0) != flag:
        db.set_pin_flag(pin["id"], flag)
    return {"ok": True, "flag": flag}


@route("POST", r"/api/docs/([0-9a-f]+)/review")
def r_review(h, body, doc_id):
    if not db.get_document(doc_id):
        raise ApiError(404, "문서를 찾을 수 없어요.")
    if not ai.running_review(doc_id) and not ai.review_targets(doc_id):
        raise ApiError(400, "검토할 로컬 AI 답이 없어요.")
    return {"job_id": ai.start_review(doc_id).id}


@route("POST", r"/api/pins/(\d+)/delete")
def r_delete(h, body, pin_id):
    pin = _get_pin(pin_id)
    job = ai.running_job(pin["id"])
    if job:
        ai.cancel_job(job.id)
    db.delete_pin(pin["id"])
    for f in config.PIN_IMG_DIR.glob(f"pin_{pin['id']}_*.png"):
        try:
            f.unlink()
        except OSError:
            pass
    return {"ok": True}


# ---- 질문 요약 노트

def _get_note(note_id: str) -> dict:
    note = db.get_note(int(note_id))
    if not note:
        raise ApiError(404, "노트를 찾을 수 없어요.")
    return note


@route("POST", r"/api/docs/([0-9a-f]+)/summary")
def r_summary(h, body, doc_id):
    if not db.get_document(doc_id):
        raise ApiError(404, "문서를 찾을 수 없어요.")
    if not ai.running_summary(doc_id) and not db.answer_count(doc_id):
        raise ApiError(400, "답을 받은 질문이 있어야 요약 노트를 만들 수 있어요.")
    return {"job_id": ai.start_summary(doc_id).id}


@route("GET", r"/api/docs/([0-9a-f]+)/notes")
def r_notes(h, body, doc_id):
    job = ai.running_summary(doc_id)
    return {"notes": db.list_notes(doc_id), "job": job.snapshot() if job else None}


@route("GET", r"/api/notes/(\d+)")
def r_note(h, body, note_id):
    return _get_note(note_id)


@route("POST", r"/api/notes/(\d+)/export")
def r_note_export(h, body, note_id):
    note = _get_note(note_id)
    pdf = Path(_doc_path(note["doc_id"]))
    doc = db.get_document(note["doc_id"]) or {}
    title = doc.get("title") or pdf.stem
    out_dir = pdf.parent / library.SUMMARY_DIR
    try:
        out_dir.mkdir(exist_ok=True)
    except OSError as e:
        raise ApiError(400, f"요약노트 폴더를 만들 수 없어요: {e}")
    when = time.localtime(note["created_at"] or time.time())
    fname = library.safe_filename(f"{title}_요약노트_{time.strftime('%Y%m%d-%H%M', when)}") + ".md"
    target = library.unique_dest(out_dir, fname)
    meta = (
        f"> 교안 파일: {pdf.name}  \n"
        f"> 만든 시각: {time.strftime('%Y-%m-%d %H:%M', when)}  \n"
        f"> 기준: 핀 {note['pin_count']}개, 질문 {note['q_count']}개"
        + (f", 메모 {note['memo_count']}개" if note.get("memo_count") else "") + "\n\n"
    )
    with open(target, "w", encoding="utf-8") as f:
        f.write(meta + note["content"].strip() + "\n")
    return {"ok": True, "path": str(target), "folder": library.rel_of(library.root_dir(), out_dir)}


@route("POST", r"/api/notes/(\d+)/delete")
def r_note_delete(h, body, note_id):
    db.delete_note(_get_note(note_id)["id"])
    return {"ok": True}


@route("GET", r"/api/jobs/([0-9a-f]+)")
def r_job(h, body, job_id):
    job = ai.get_job(job_id)
    if not job:
        raise ApiError(404, "작업을 찾을 수 없어요.")
    return job.snapshot()


@route("POST", r"/api/jobs/([0-9a-f]+)/cancel")
def r_cancel(h, body, job_id):
    return {"ok": ai.cancel_job(job_id)}


@route("GET", "/api/usage")
def r_usage(h, body):
    """이번 달에 받은 답변 수 (단계별)."""
    now = time.localtime()
    start = time.mktime((now.tm_year, now.tm_mon, 1, 0, 0, 0, 0, 0, -1))
    counts = db.tier_usage(start)
    return {"month": now.tm_mon, "tiers": {t: counts.get(t, 0) for t in ai.TIERS}}


@route("POST", "/api/test_ai")
def r_test(h, body):
    return ai.test_connection(config.get())


# ---- 업데이트

def _update_out() -> dict:
    out = updater.status()
    peer = sync.status()
    pv = peer.get("peer_version")
    if pv and updater.newer(pv, config.APP_VERSION):
        out["peer_version"] = pv
        out["peer_name"] = peer.get("peer_name") or "다른 컴퓨터"
    out["native"] = NATIVE
    return out


@route("GET", "/api/update")
def r_update(h, body):
    return _update_out()


@route("POST", "/api/update/check")
def r_update_check(h, body):
    updater.check()
    return _update_out()


@route("POST", "/api/update/apply")
def r_update_apply(h, body):
    return updater.apply()


@route("POST", "/api/update/restart")
def r_update_restart(h, body):
    global RESTART
    if WINDOW is None:
        return {"ok": False, "message": "이 창은 자동으로 다시 켤 수 없어요. 앱을 닫고 다시 켜 주세요."}
    RESTART = True

    def _close():
        time.sleep(0.5)  # 화면이 응답을 받을 시간을 줘요
        try:
            WINDOW.destroy()
        except Exception:
            log.exception("창 닫기 실패")
    threading.Thread(target=_close, daemon=True).start()
    return {"ok": True}


@route("POST", "/api/fullscreen")
def r_fullscreen(h, body):
    if WINDOW is not None:
        try:
            WINDOW.toggle_fullscreen()
            return {"ok": True}
        except Exception as e:
            log.warning("전체 화면 전환 실패: %s", e)
    return {"ok": False}


# ---- 기기 간 동기화

@route("GET", "/api/sync/status")
def r_sync_status(h, body):
    return sync.status()


@route("POST", "/api/sync/now")
def r_sync_now(h, body):
    try:
        res = sync.sync_once()
        return dict(sync.status(), result=res)
    except sync.SyncError as e:
        return dict(sync.status(), result={"ok": False, "kind": e.kind, "message": e.message})


@route("POST", "/api/sync/test")
def r_sync_test(h, body):
    """저장하지 않은 주소/키로도 기준 컴퓨터에 닿는지 확인해요."""
    host = body.get("host")
    key = body.get("key") or None
    if key is not None and not sync.valid_key(str(key)):
        return {"ok": False, "message": "동기화 키 형식이 맞지 않아요."}
    try:
        info = sync.hello(None if host is None else str(host), None if key is None else str(key), timeout=4)
    except sync.SyncError as e:
        msg = "기준 컴퓨터에 연결되지 않아요. 같은 와이파이인지, 맥미니에서 앱이 켜져 있는지, 주소가 맞는지 확인해 주세요." \
            if e.kind == "offline" else e.message
        return {"ok": False, "kind": e.kind, "message": msg}
    name = info.get("device_name") or "기준 컴퓨터"
    note = ""
    if info.get("app_version") and info["app_version"] != config.APP_VERSION:
        note = f" (앱 버전이 달라요: 상대 {info['app_version']}, 이 컴퓨터 {config.APP_VERSION})"
    return {"ok": True, "message": f"{name}와 연결됐어요.{note}", "peer_name": name}


@route("GET", "/api/sync/key")
def r_sync_key(h, body):
    return {"key": config.get().get("sync_key") or ""}


@route("POST", "/api/sync/new_key")
def r_sync_new_key(h, body):
    key = sync.generate_key()
    config.update({"sync_key": key})
    sync.reconfigure()
    return {"key": key}


@route("POST", "/api/heartbeat")
def r_heartbeat(h, body):
    global LAST_HEARTBEAT
    LAST_HEARTBEAT = time.time()
    return {"ok": True}
