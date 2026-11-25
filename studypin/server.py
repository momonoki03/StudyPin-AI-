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
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from . import ai, config, db, library, pdfdoc

log = logging.getLogger("studypin.server")

TOKEN = secrets.token_urlsafe(24)
PORT = 0
WINDOW = None  # pywebview 창 (네이티브 모드일 때)
NATIVE = False
LAST_HEARTBEAT = 0.0

_ROUTES: list = []


def route(method: str, pattern: str):
    rx = re.compile("^" + pattern + "$")

    def deco(fn):
        _ROUTES.append((method, rx, fn))
        return fn

    return deco


class ApiError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status
        self.message = message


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
            body = self._body() if method == "POST" else {}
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
            log.exception("요청 처리 실패: %s", self.path)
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
    job = ai.running_job(p["id"])
    return {
        "id": p["id"], "num": p["num"], "page": p["page"], "x": p["x"], "y": p["y"],
        "status": p["status"], "title": p.get("title") or "",
        "msg_count": p.get("msg_count") or 0,
        "answered": p.get("last_role") == "assistant",
        "running": bool(job), "job_id": job.id if job else None,
        "updated_at": p.get("updated_at"),
    }


def _get_pin(pin_id: str) -> dict:
    pin = db.get_pin(int(pin_id))
    if not pin:
        raise ApiError(404, "핀을 찾을 수 없어요.")
    return pin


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
    }


@route("POST", "/api/settings")
def r_settings(h, body):
    changes: dict = {}
    for key in ("backend", "claude_path", "claude_model", "api_model", "custom_instructions",
                "split", "fit_mode", "panel_hidden"):
        if key in body:
            changes[key] = body[key]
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
    s = config.update(changes)
    return {"settings": config.public(s), "claude_detected": ai.find_claude(s.get("claude_path", ""))}


@route("POST", "/api/choose_folder")
def r_choose_folder(h, body):
    initial = str(body.get("initial") or config.get().get("library_dir") or "")
    return {"path": _choose_folder(initial)}


@route("POST", "/api/open_folder")
def r_open_folder(h, body):
    which = body.get("which") or "library"
    path = str(config.DATA_DIR) if which == "data" else config.get().get("library_dir")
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


@route("GET", "/api/doc")
def r_doc(h, body):
    doc_id = h.qp("id")
    pins = [_pin_out(p) for p in db.list_pins(doc_id)]
    if h.qp("pins_only"):
        return {"pins": pins}
    path = _doc_path(doc_id)
    doc = db.get_document(doc_id) or {}
    sizes = pdfdoc.page_sizes(path)
    db.touch_opened(doc_id)
    last = min(max(0, doc.get("last_page") or 0), max(0, len(sizes) - 1))
    return {
        "id": doc_id, "title": doc.get("title") or Path(path).stem, "file": Path(path).name,
        "pages": sizes, "last_page": last, "pins": pins,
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
    job = ai.start_job(pin["id"])
    pin = dict(pin, msg_count=1, last_role="user")
    return {"pin": _pin_out(pin), "message": {"id": msg_id, "role": "user", "content": question},
            "job_id": job.id}


@route("GET", r"/api/pins/(\d+)")
def r_pin(h, body, pin_id):
    pin = _get_pin(pin_id)
    msgs = db.list_messages(pin["id"])
    job = ai.running_job(pin["id"])
    pin_info = dict(pin, msg_count=len(msgs), last_role=msgs[-1]["role"] if msgs else None)
    return {
        "pin": _pin_out(pin_info),
        "messages": [{"id": m["id"], "role": m["role"], "content": m["content"], "created_at": m["created_at"]}
                     for m in msgs],
        "job": job.snapshot() if job else None,
    }


@route("POST", r"/api/pins/(\d+)/ask")
def r_ask(h, body, pin_id):
    pin = _get_pin(pin_id)
    question = str(body.get("question") or "").strip()
    if not question:
        raise ApiError(400, "질문을 입력해 주세요.")
    if ai.running_job(pin["id"]):
        raise ApiError(409, "아직 답변을 쓰는 중이에요. 끝난 뒤에 다시 물어봐 주세요.")
    msg_id = db.add_message(pin["id"], "user", question)
    if pin["status"] == "resolved":
        db.set_pin_status(pin["id"], "open")
    job = ai.start_job(pin["id"])
    return {"message": {"id": msg_id, "role": "user", "content": question}, "job_id": job.id}


@route("POST", r"/api/pins/(\d+)/retry")
def r_retry(h, body, pin_id):
    pin = _get_pin(pin_id)
    msgs = db.list_messages(pin["id"])
    if not msgs or msgs[-1]["role"] != "user":
        raise ApiError(400, "다시 보낼 질문이 없어요.")
    job = ai.start_job(pin["id"])
    return {"job_id": job.id}


@route("POST", r"/api/pins/(\d+)/status")
def r_status(h, body, pin_id):
    pin = _get_pin(pin_id)
    status = body.get("status")
    if status not in ("open", "resolved"):
        raise ApiError(400, "상태 값이 잘못됐어요.")
    db.set_pin_status(pin["id"], status)
    return {"ok": True, "status": status}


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


@route("GET", r"/api/jobs/([0-9a-f]+)")
def r_job(h, body, job_id):
    job = ai.get_job(job_id)
    if not job:
        raise ApiError(404, "작업을 찾을 수 없어요.")
    return job.snapshot()


@route("POST", r"/api/jobs/([0-9a-f]+)/cancel")
def r_cancel(h, body, job_id):
    return {"ok": ai.cancel_job(job_id)}


@route("POST", "/api/test_ai")
def r_test(h, body):
    return ai.test_connection(config.get())


@route("POST", "/api/fullscreen")
def r_fullscreen(h, body):
    if WINDOW is not None:
        try:
            WINDOW.toggle_fullscreen()
            return {"ok": True}
        except Exception as e:
            log.warning("전체 화면 전환 실패: %s", e)
    return {"ok": False}


@route("POST", "/api/heartbeat")
def r_heartbeat(h, body):
    global LAST_HEARTBEAT
    LAST_HEARTBEAT = time.time()
    return {"ok": True}
