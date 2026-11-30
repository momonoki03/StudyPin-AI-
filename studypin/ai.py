"""AI 연결: Claude Code(구독) 또는 Anthropic API(키).

질문 하나는 Job 하나로 돌아가요. 화면은 Job 상태를 주기적으로 읽어서
답변이 써지는 모습을 실시간으로 보여줘요.
"""
from __future__ import annotations

import base64
import json
import logging
import os
import re
import shutil
import subprocess
import threading
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path

from . import config, db, library, pdfdoc

log = logging.getLogger("studypin.ai")

CLAUDE_TIMEOUT = 600  # 초
API_TIMEOUT = 120

SYSTEM_PROMPT = """너는 대학생이 강의 교안 PDF로 공부하는 것을 돕는 튜터야.
학생은 PDF 페이지의 궁금한 곳에 핀을 찍고 질문해. 함께 주어지는 페이지 이미지에서 빨간 원이 핀 위치야.

답변 원칙:
- 핀이 가리키는 부분을 중심으로 학생의 질문에 바로 답해. 첫 문장에서 핵심을 말해.
- 쉬운 말로 설명하고, 필요하면 짧은 예시나 비유, 간단한 계산 과정을 보여 줘.
- 대화창이 좁으니 짧은 문단과 목록 위주로 쓰고, 불필요하게 길게 쓰지 마.
- 수식은 LaTeX($...$, \\frac 같은 것)를 쓰지 말고 일반 텍스트와 유니코드 기호로 써. 예: s², ω, ≤, →, GH = 2 / [(s+1)(0.5s+1)]
- 마크다운의 굵게, 목록, 표, 코드 블록은 써도 돼.
- 교안에 없는 내용을 덧붙일 때는 교안 밖의 설명이라고 밝히고, 확실하지 않으면 그렇다고 말해.
- 학생이 쓰는 언어로 답해. 기본은 한국어 존댓말이야."""

NOT_FOUND_MSG = (
    "Claude Code를 찾을 수 없어요. Claude Code를 설치하고 로그인했는지 확인해 주세요. "
    "설치했는데도 이 메시지가 보이면 설정에서 claude 실행 파일 경로를 직접 지정해 주세요."
)


class AIError(Exception):
    pass


def system_prompt(settings: dict) -> str:
    extra = (settings.get("custom_instructions") or "").strip()
    if extra:
        return SYSTEM_PROMPT + "\n\n[학생이 정한 추가 지시사항]\n" + extra
    return SYSTEM_PROMPT


# ---------------------------------------------------------------- 질문 맥락

def _format_history(history: list[dict], limit: int = 20000) -> str:
    lines = []
    for m in history:
        who = "학생" if m["role"] == "user" else "튜터"
        lines.append(f"{who}: {m['content'][:4000]}")
    text = "\n\n".join(lines)
    if len(text) > limit:
        text = "…(앞부분 생략)…\n" + text[-limit:]
    return text


class PinContext:
    """핀 하나에 대해 AI에게 보낼 자료 (페이지 이미지 + 텍스트)."""

    def __init__(self, pin: dict, doc: dict, path: str):
        self.pin = pin
        near, full = pdfdoc.text_for_pin(path, pin["page"], pin["x"], pin["y"])
        img_path = config.PIN_IMG_DIR / f"pin_{pin['id']}_{pin['doc_id'][:8]}.png"
        if not img_path.exists():
            config.ensure_dirs()
            img_path.write_bytes(pdfdoc.pin_image(path, pin["page"], pin["x"], pin["y"]))
        self.image_b64 = base64.b64encode(img_path.read_bytes()).decode("ascii")
        title = (doc or {}).get("title") or Path(path).stem
        total = (doc or {}).get("page_count") or "?"
        self.header = (
            f"[교안] {title} (총 {total}쪽)\n"
            f"[핀 위치] {pin['page'] + 1}쪽, 왼쪽에서 {pin['x'] * 100:.0f}%, 위에서 {pin['y'] * 100:.0f}% 지점 "
            f"(이미지의 빨간 원)\n\n"
            f"[핀 주변 텍스트]\n{near or '(추출된 텍스트 없음)'}\n\n"
            f"[이 페이지 전체 텍스트]\n{full or '(추출된 텍스트 없음 - 이미지를 참고하세요)'}"
        )

    def image_block(self) -> dict:
        return {"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": self.image_b64}}

    def first_text(self, question: str, history: list[dict] | None = None) -> str:
        parts = [self.header]
        if history:
            parts.append("[지금까지 이 핀에서 나눈 대화]\n" + _format_history(history))
            parts.append("[새 질문]\n" + question)
        else:
            parts.append("[질문]\n" + question)
        return "\n\n".join(parts)


# ---------------------------------------------------------------- Job 관리

class Job:
    def __init__(self, pin_id: int = 0, kind: str = "pin", doc_id: str | None = None):
        self.id = uuid.uuid4().hex[:16]
        self.kind = kind  # "pin"(핀 답변) | "summary"(질문 요약 노트)
        self.pin_id = pin_id
        self.doc_id = doc_id
        self.status = "running"  # running | done | error | cancelled
        self.text = ""
        self.note = "준비하는 중…"
        self.error: str | None = None
        self.message_id: int | None = None
        self.note_id: int | None = None
        self.cancelled = False
        self.proc: subprocess.Popen | None = None
        self.resp = None
        self.finished: float | None = None

    def snapshot(self) -> dict:
        return {
            "id": self.id, "kind": self.kind, "pin_id": self.pin_id, "doc_id": self.doc_id,
            "status": self.status, "text": self.text, "note": self.note, "error": self.error,
            "message_id": self.message_id, "note_id": self.note_id,
        }


_jobs: dict[str, Job] = {}
_pin_jobs: dict[int, str] = {}
_doc_jobs: dict[str, str] = {}  # 문서 id -> 진행 중인 요약 노트 작업 id
_jobs_lock = threading.Lock()


def start_job(pin_id: int) -> Job:
    with _jobs_lock:
        jid = _pin_jobs.get(pin_id)
        if jid and jid in _jobs and _jobs[jid].status == "running":
            return _jobs[jid]
        job = Job(pin_id)
        _jobs[job.id] = job
        _pin_jobs[pin_id] = job.id
    threading.Thread(target=_run_job, args=(job,), daemon=True).start()
    _cleanup()
    return job


def get_job(job_id: str) -> Job | None:
    return _jobs.get(job_id)


def running_job(pin_id: int) -> Job | None:
    jid = _pin_jobs.get(pin_id)
    job = _jobs.get(jid) if jid else None
    return job if job and job.status == "running" else None


def cancel_job(job_id: str) -> bool:
    job = _jobs.get(job_id)
    if not job or job.status != "running":
        return False
    job.cancelled = True
    _kill(job.proc)
    try:
        if job.resp is not None:
            job.resp.close()
    except Exception:
        pass
    return True


def cancel_all() -> None:
    for jid in list(_jobs):
        cancel_job(jid)


def _cleanup() -> None:
    now = time.time()
    with _jobs_lock:
        for jid in [j for j, job in _jobs.items() if job.finished and now - job.finished > 900]:
            _jobs.pop(jid, None)


def _kill(proc) -> None:
    if proc is None:
        return
    try:
        if proc.poll() is None:
            proc.kill()
    except Exception:
        pass


def _run_job(job: Job) -> None:
    try:
        pin = db.get_pin(job.pin_id)
        if not pin or pin.get("deleted"):
            raise AIError("핀을 찾을 수 없어요.")
        doc = db.get_document(pin["doc_id"])
        path = library.resolve(pin["doc_id"])
        if not path:
            raise AIError("PDF 파일을 찾을 수 없어요. 파일이 옮겨졌거나 내용이 바뀌었을 수 있어요.")
        msgs = db.list_messages(pin["id"])
        if not msgs or msgs[-1]["role"] != "user":
            raise AIError("보낼 질문이 없어요.")
        settings = config.get()
        job.note = "페이지를 읽는 중…"
        ctx = PinContext(pin, doc, path)
        job.note = "답변을 기다리는 중…"
        if settings["backend"] == "api":
            text = run_api(job, settings, ctx, msgs)
        else:
            text = run_claude_code(job, settings, ctx, pin, msgs)
        text = (text or "").strip()
        if job.cancelled:
            if not text:
                job.status = "cancelled"
                return
            text += "\n\n*(답변을 중간에 멈췄어요)*"
        if not text:
            raise AIError("빈 답변을 받았어요. 다시 시도해 주세요.")
        job.message_id = db.add_message(pin["id"], "assistant", text)
        job.text = text
        job.status = "done"
    except AIError as e:
        if job.cancelled and not job.text:
            job.status = "cancelled"
        else:
            job.error = str(e)
            job.status = "error"
    except pdfdoc.PdfError as e:
        job.error = str(e)
        job.status = "error"
    except Exception as e:  # 예상 못 한 오류도 화면에 알려줘요
        log.exception("답변 작업 실패")
        job.error = f"예상하지 못한 오류가 났어요: {e}"
        job.status = "error"
    finally:
        job.note = ""
        job.proc = None
        job.resp = None
        job.finished = time.time()
        with _jobs_lock:
            if _pin_jobs.get(job.pin_id) == job.id:
                del _pin_jobs[job.pin_id]


# ---------------------------------------------------------------- Claude Code

def find_claude(custom: str = "") -> str | None:
    custom = (custom or "").strip().strip('"')
    if custom:
        p = Path(custom).expanduser()
        if p.is_file():
            return str(p)
        if p.is_dir():
            for name in ("claude.exe", "claude.cmd", "claude"):
                if (p / name).is_file():
                    return str(p / name)
        return None
    names = ["claude.exe", "claude.cmd", "claude"] if os.name == "nt" else ["claude"]
    for name in names:
        found = shutil.which(name)
        if found:
            return found
    home = Path.home()
    candidates: list[Path] = []
    if os.name == "nt":
        candidates += [home / ".local" / "bin" / "claude.exe", home / ".claude" / "local" / "claude.exe"]
        appdata = os.environ.get("APPDATA")
        if appdata:
            candidates.append(Path(appdata) / "npm" / "claude.cmd")
    else:
        candidates += [
            home / ".local" / "bin" / "claude", home / ".claude" / "local" / "claude",
            Path("/usr/local/bin/claude"), Path("/opt/homebrew/bin/claude"), home / ".npm-global" / "bin" / "claude",
        ]
    for c in candidates:
        if c.is_file():
            return str(c)
    return None


# 오래된 Claude Code가 모르는 옵션이면 빼고 다시 실행해요.
OPTIONAL_FLAGS = ["--include-partial-messages", "--strict-mcp-config", "--safe-mode"]


class _CCResult:
    def __init__(self, ok=False, text="", error="", session_id=None, unknown_option=None, cancelled=False):
        self.ok = ok
        self.text = text
        self.error = error
        self.session_id = session_id
        self.unknown_option = unknown_option
        self.cancelled = cancelled


def _friendly_cc_error(msg: str) -> str:
    msg = (msg or "").strip()
    low = msg.lower()
    if any(k in low for k in ("authentication", "/login", "not logged in", "invalid api key", "oauth", "log in")):
        return (
            "Claude Code 인증에 실패했어요. 명령 프롬프트에서 claude 를 실행해 구독 계정으로 로그인했는지, "
            f"인터넷이 연결되어 있는지 확인해 주세요.\n(원래 메시지: {msg})"
        )
    if any(k in low for k in ("usage limit", "rate limit", "credit", "quota", "limit reached")):
        return f"사용 한도에 도달했을 수 있어요. 잠시 뒤에 다시 시도하거나 설정에서 API 키 방식으로 바꿔 보세요.\n(원래 메시지: {msg})"
    return msg or "Claude Code에서 알 수 없는 오류가 났어요."


def _claude_cmd(exe: str, settings: dict, sp_file: Path, optional: list[str], session_args: list[str]) -> list[str]:
    cmd = [
        exe, "-p",
        "--input-format", "stream-json",
        "--output-format", "stream-json",
        "--verbose",
        "--tools", "",
        "--system-prompt-file", str(sp_file),
    ]
    model = (settings.get("claude_model") or "").strip()
    if model:
        cmd += ["--model", model]
    return cmd + list(optional) + list(session_args)


def _invoke_claude(job: Job, cmd: list[str], payload: bytes) -> _CCResult:
    env = dict(os.environ)
    env.pop("ANTHROPIC_API_KEY", None)  # 구독 로그인으로 실행되게 해요 (키가 있으면 API 요금이 나가요)
    kwargs: dict = dict(stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                        cwd=str(config.WORK_DIR), env=env)
    if os.name == "nt":
        kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
    try:
        proc = subprocess.Popen(cmd, **kwargs)
    except FileNotFoundError:
        return _CCResult(error=NOT_FOUND_MSG)
    except OSError as e:
        return _CCResult(error=f"Claude Code를 실행하지 못했어요: {e}")
    job.proc = proc
    if job.cancelled:
        _kill(proc)

    err_chunks: list[bytes] = []

    def _write():
        try:
            proc.stdin.write(payload)
            proc.stdin.close()
        except Exception:
            pass

    def _read_err():
        try:
            for chunk in iter(lambda: proc.stderr.read(4096), b""):
                err_chunks.append(chunk)
        except Exception:
            pass

    threading.Thread(target=_write, daemon=True).start()
    t_err = threading.Thread(target=_read_err, daemon=True)
    t_err.start()
    timer = threading.Timer(CLAUDE_TIMEOUT, _kill, args=(proc,))
    timer.daemon = True
    timer.start()

    live = ""
    assistant_text = ""
    saw_delta = False
    final = None
    is_error = False
    session_id = None
    non_json: list[str] = []
    try:
        for raw in iter(proc.stdout.readline, b""):
            line = raw.decode("utf-8", "replace").strip()
            if not line:
                continue
            try:
                ev = json.loads(line)
            except ValueError:
                non_json.append(line)
                continue
            if not isinstance(ev, dict):
                continue
            et = ev.get("type")
            if ev.get("session_id"):
                session_id = ev["session_id"]
            if et == "stream_event":
                e = ev.get("event") or {}
                t = e.get("type")
                if t == "message_start":
                    live, saw_delta = "", False
                elif t == "content_block_start":
                    kind = (e.get("content_block") or {}).get("type")
                    if kind == "thinking":
                        job.note = "생각하는 중…"
                    elif kind in ("tool_use", "server_tool_use"):
                        job.note = "자료를 확인하는 중…"
                elif t == "content_block_delta":
                    d = e.get("delta") or {}
                    if d.get("type") == "text_delta":
                        live += d.get("text", "")
                        saw_delta = True
                        job.text = live
                        job.note = ""
            elif et == "assistant":
                if ev.get("error") or ev.get("is_api_error_message"):
                    continue
                msg = ev.get("message") or {}
                texts = [c.get("text", "") for c in (msg.get("content") or [])
                         if isinstance(c, dict) and c.get("type") == "text"]
                if texts:
                    assistant_text = "".join(texts)
                    if not saw_delta:
                        job.text = assistant_text
                        job.note = ""
            elif et == "result":
                final = ev.get("result")
                is_error = bool(ev.get("is_error")) or str(ev.get("subtype") or "").startswith("error")
    except Exception:
        log.exception("Claude Code 출력 읽기 실패")
    finally:
        try:
            proc.wait(timeout=30)
        except Exception:
            _kill(proc)
        timer.cancel()
        t_err.join(timeout=2)

    err = b"".join(err_chunks).decode("utf-8", "replace")
    if job.cancelled:
        return _CCResult(cancelled=True, text=job.text)
    m = re.search(r"unknown option '([^']+)'", err + "\n" + "\n".join(non_json))
    if m:
        return _CCResult(unknown_option=m.group(1), error=f"알 수 없는 옵션: {m.group(1)}")
    if final is not None and not is_error:
        text = final if isinstance(final, str) and final.strip() else (live or assistant_text)
        return _CCResult(ok=True, text=text, session_id=session_id)
    if final is not None:
        return _CCResult(error=_friendly_cc_error(str(final)))
    if proc.returncode == 0 and (live or assistant_text):
        return _CCResult(ok=True, text=live or assistant_text, session_id=session_id)
    tail = (err.strip() or "\n".join(non_json[-5:])).strip()
    if not tail and proc.returncode not in (0, None):
        tail = f"Claude Code가 종료 코드 {proc.returncode}로 끝났어요."
    return _CCResult(error=_friendly_cc_error(tail[-1500:]))


def _call_claude(job: Job, exe: str, settings: dict, content: list, session_args: list[str],
                 system_text: str | None = None) -> _CCResult:
    config.ensure_dirs()
    sp_file = config.WORK_DIR / f"system_prompt_{job.id}.txt"
    sp_file.write_text(system_text if system_text is not None else system_prompt(settings), encoding="utf-8")
    payload = (json.dumps({"type": "user", "message": {"role": "user", "content": content}},
                          ensure_ascii=False) + "\n").encode("utf-8")
    optional = list(OPTIONAL_FLAGS)
    try:
        while True:
            res = _invoke_claude(job, _claude_cmd(exe, settings, sp_file, optional, session_args), payload)
            if res.unknown_option and res.unknown_option in optional:
                optional.remove(res.unknown_option)
                continue
            return res
    finally:
        try:
            sp_file.unlink()
        except OSError:
            pass


def run_claude_code(job: Job, settings: dict, ctx: PinContext, pin: dict, msgs: list[dict]) -> str:
    exe = find_claude(settings.get("claude_path", ""))
    if not exe:
        raise AIError(NOT_FOUND_MSG)
    question = msgs[-1]["content"]
    prior = msgs[:-1]
    attempts: list[tuple[str, str]] = []
    if (pin.get("session_id") and pin.get("session_backend") == "claude_code"
            and prior and pin.get("session_msgs") == len(prior)):
        attempts.append(("resume", pin["session_id"]))
    attempts.append(("fresh", str(uuid.uuid4())))

    last_error = ""
    for mode, sid in attempts:
        if mode == "resume":
            content = [{"type": "text", "text": question}]
            session_args = ["--resume", sid]
        else:
            content = [ctx.image_block(), {"type": "text", "text": ctx.first_text(question, prior)}]
            session_args = ["--session-id", sid]
        res = _call_claude(job, exe, settings, content, session_args)
        if res.cancelled:
            return res.text
        if res.ok:
            db.set_session(pin["id"], res.session_id or sid, "claude_code", len(msgs) + 1)
            return res.text
        if res.unknown_option:
            raise AIError(
                f"설치된 Claude Code가 '{res.unknown_option}' 옵션을 지원하지 않아요. "
                "명령 프롬프트에서 claude update 를 실행해 최신 버전으로 업데이트해 주세요."
            )
        last_error = res.error
        if mode == "resume":
            log.info("이전 대화 이어가기 실패, 새 대화로 다시 시도: %s", res.error)
            job.text = ""
            job.note = "새 대화로 다시 시도하는 중…"
    db.clear_session(pin["id"])
    raise AIError(last_error or "Claude Code에서 알 수 없는 오류가 났어요.")


# ---------------------------------------------------------------- API 키 방식

def api_url() -> str:
    base = os.environ.get("STUDYPIN_API_BASE", "https://api.anthropic.com").rstrip("/")
    return base + "/v1/messages"


def _api_headers(key: str) -> dict:
    return {"x-api-key": key, "anthropic-version": "2023-06-01", "content-type": "application/json"}


def _api_http_error(e: urllib.error.HTTPError) -> str:
    detail = ""
    try:
        data = json.loads(e.read().decode("utf-8", "replace"))
        detail = (data.get("error") or {}).get("message") or ""
    except Exception:
        pass
    low = detail.lower()
    if e.code == 401:
        return "API 키가 올바르지 않아요. 설정에서 키를 다시 확인해 주세요."
    if "credit balance" in low or "billing" in low:
        return "API 크레딧이 부족해요. Claude Console에서 크레딧을 충전하거나 Claude Code 방식으로 바꿔 주세요."
    if e.code == 404 or "model" in low and "not" in low:
        return f"모델 이름을 확인해 주세요. ({detail or e.code})"
    if e.code == 429:
        return f"요청이 너무 많아요. 잠시 뒤에 다시 시도해 주세요. ({detail})"
    if e.code in (500, 529):
        return f"Anthropic 서버가 바빠요. 잠시 뒤에 다시 시도해 주세요. ({detail or e.code})"
    return f"API 오류 ({e.code}): {detail or e.reason}"


def _api_messages(ctx: PinContext, msgs: list[dict]) -> list[dict]:
    out: list[dict] = []
    for m in msgs:
        role = "user" if m["role"] == "user" else "assistant"
        if not out:
            if role != "user":
                continue
            out.append({"role": "user", "content": [ctx.image_block(), {"type": "text", "text": ctx.first_text(m["content"])}]})
            continue
        if out[-1]["role"] == role:  # 같은 역할이 연속되면 합쳐요 (예: 답을 못 받은 질문 다음에 새 질문)
            last = out[-1]
            if isinstance(last["content"], list):
                last["content"].append({"type": "text", "text": m["content"]})
            else:
                last["content"] += "\n\n" + m["content"]
        else:
            out.append({"role": role, "content": m["content"]})
    return out


def _api_key(settings: dict) -> str:
    key = (settings.get("api_key") or "").strip()
    if not key:
        raise AIError("API 키가 아직 없어요. 설정에서 API 키를 입력하거나 연결 방식을 Claude Code로 바꿔 주세요.")
    return key


def run_api(job: Job, settings: dict, ctx: PinContext, msgs: list[dict]) -> str:
    key = _api_key(settings)
    body = {
        "model": settings.get("api_model") or config.API_MODELS[0],
        "max_tokens": 4096,
        "system": system_prompt(settings),
        "messages": _api_messages(ctx, msgs),
        "stream": True,
    }
    return _api_stream(job, key, body)


def _api_stream(job: Job, key: str, body: dict) -> str:
    """API에 스트리밍으로 요청하고, 받은 글자를 job.text에 계속 채워요."""
    req = urllib.request.Request(api_url(), data=json.dumps(body).encode("utf-8"), method="POST",
                                 headers=_api_headers(key))
    try:
        resp = urllib.request.urlopen(req, timeout=API_TIMEOUT)
    except urllib.error.HTTPError as e:
        raise AIError(_api_http_error(e))
    except (urllib.error.URLError, OSError) as e:
        raise AIError(f"Anthropic API에 연결하지 못했어요. 인터넷 연결을 확인해 주세요. ({getattr(e, 'reason', e)})")
    job.resp = resp
    if job.cancelled:
        resp.close()
        return ""
    text = ""
    try:
        for raw in resp:
            if job.cancelled:
                break
            line = raw.decode("utf-8", "replace").strip()
            if not line.startswith("data:"):
                continue
            try:
                data = json.loads(line[5:].strip())
            except ValueError:
                continue
            t = data.get("type")
            if t == "content_block_delta":
                d = data.get("delta") or {}
                if d.get("type") == "text_delta":
                    text += d.get("text", "")
                    job.text = text
                    job.note = ""
            elif t == "error":
                raise AIError("API 오류: " + ((data.get("error") or {}).get("message") or "알 수 없는 오류"))
            elif t == "message_stop":
                break
    except AIError:
        raise
    except Exception as e:
        if job.cancelled:
            return text
        if text:
            return text + "\n\n*(연결이 끊겨 답변이 중간에 멈췄어요)*"
        raise AIError(f"답변을 받는 중에 연결이 끊겼어요: {e}")
    finally:
        try:
            resp.close()
        except Exception:
            pass
    return text


# ---------------------------------------------------------------- 질문 요약 노트

SUMMARY_PROMPT = """너는 학생의 학습 코치야. 아래는 학생이 한 교안을 공부하면서 페이지 곳곳에 핀을 찍고
튜터에게 한 질문과 받은 답이야. 이것을 바탕으로 학생 본인이 다시 볼 "질문 요약 노트"를
마크다운으로 써.

규칙:
- 학생의 질문 내용과 횟수, 미해결 여부, 같은 개념을 반복해서 물었는지를 근거로 판단해.
  근거 없이 추측하지 말고, 질문에 없는 약점을 지어내지 마.
- 쪽 번호는 [[p.12]] 형식으로 적어.
- 수식은 LaTeX 대신 일반 텍스트와 유니코드 기호로 써.
- 한국어 존댓말이 아니라 노트체(~함, ~임)로 간결하게 써.

다음 구성으로 써:
# (교안 제목) 질문 요약 노트
## 한눈에 보기          — 3줄 요약: 무엇을 주로 물었고, 어디서 가장 막혔는지
## 내가 약한 부분       — 약점 개념 3~6개. 각 항목: 개념 이름 / 왜 약점으로 보는지(근거 질문, 쪽) / 핵심 정리 2~3줄
## 궁금했던 것 정리     — 질문을 주제별로 묶어 "Q. … → A. 핵심 한두 줄" 형식
## 아직 해결 안 된 것   — 미해결 핀과 답이 없는 질문. 다음에 무엇을 확인하면 되는지
## 복습 체크리스트      — "- [ ]" 체크박스 5~8개 (스스로 설명해 볼 것, 다시 볼 쪽)
## 다음에 물어보면 좋을 질문 — 2~3개"""

SUMMARY_MAX_CHARS = 60000
SUMMARY_NEAR_CHARS = 400
SUMMARY_ANSWER_LIMITS = (1200, 800, 500, 300)


def _clip(text: str, limit: int) -> str:
    text = (text or "").strip()
    return text if len(text) <= limit else text[:limit].rstrip() + "…"


def _qa_pairs(msgs: list[dict]) -> list[list]:
    """메시지를 [질문, 답(없으면 None)] 쌍으로 묶어요."""
    pairs: list[list] = []
    for m in msgs:
        if m["role"] == "user":
            pairs.append([m["content"], None])
        elif pairs:
            prev = pairs[-1][1]
            pairs[-1][1] = m["content"] if prev is None else prev + "\n\n" + m["content"]
    return pairs


def build_summary_input(doc_id: str) -> tuple[str, int, int]:
    """요약에 넣을 자료 (텍스트, 핀 수, 질문 수). 이미지는 보내지 않아요."""
    doc = db.get_document(doc_id) or {}
    path = library.resolve(doc_id)
    title = doc.get("title") or (Path(path).stem if path else "교안")
    items = []
    for pin in db.list_pins(doc_id):  # 페이지, 핀 번호 순서
        pairs = _qa_pairs(db.list_messages(pin["id"]))
        if not pairs:
            continue
        near = ""
        if path:
            try:
                near, _full = pdfdoc.text_for_pin(path, pin["page"], pin["x"], pin["y"])
            except pdfdoc.PdfError:
                near = ""
        items.append({"pin": pin, "pairs": pairs, "near": _clip(re.sub(r"\s+", " ", near), SUMMARY_NEAR_CHARS)})
    q_count = sum(len(it["pairs"]) for it in items)
    a_count = sum(1 for it in items for _q, a in it["pairs"] if a is not None)
    header = (
        f"[교안 제목] {title} (총 {doc.get('page_count') or '?'}쪽)\n"
        f"[기록] 핀 {len(items)}개, 질문 {q_count}개, 답을 받은 질문 {a_count}개\n"
        "아래는 핀별 질문 기록이에요. 노트 제목에는 위의 교안 제목을 써."
    )

    def render(limit: int, dropped: set, with_near: bool = True) -> str:
        parts = [header]
        for it in items:
            pin = it["pin"]
            status = "해결됨" if pin["status"] == "resolved" else "미해결"
            lines = [f"## 핀 {pin['num']} · {pin['page'] + 1}쪽 · 상태: {status} · 질문 {len(it['pairs'])}개"]
            if with_near and it["near"]:
                lines.append(f"[핀 주변 텍스트] {it['near']}")
            for q, a in it["pairs"]:
                lines.append(f"학생: {q.strip()}")  # 질문은 줄이지 않아요
                if a is None:
                    lines.append("튜터: (답변 없음)")
                elif pin["id"] in dropped:
                    lines.append("튜터: (답변 생략)")
                else:
                    lines.append(f"튜터: {_clip(a, limit)}")
            parts.append("\n".join(lines))
        return "\n\n".join(parts)

    # 너무 길면 답변부터 줄이고, 그래도 길면 오래된 핀의 답변을 생략해요
    for limit in SUMMARY_ANSWER_LIMITS:
        text = render(limit, set())
        if len(text) <= SUMMARY_MAX_CHARS:
            return text, len(items), q_count
    dropped: set = set()
    limit = SUMMARY_ANSWER_LIMITS[-1]
    for it in sorted(items, key=lambda x: x["pin"].get("created_at") or 0):
        dropped.add(it["pin"]["id"])
        text = render(limit, dropped)
        if len(text) <= SUMMARY_MAX_CHARS:
            return text, len(items), q_count
    return render(limit, dropped, with_near=False), len(items), q_count


def start_summary(doc_id: str) -> Job:
    """요약 노트 작업 시작. 같은 문서에서 이미 진행 중이면 그 작업을 돌려줘요."""
    with _jobs_lock:
        jid = _doc_jobs.get(doc_id)
        if jid and jid in _jobs and _jobs[jid].status == "running":
            return _jobs[jid]
        job = Job(0, kind="summary", doc_id=doc_id)
        _jobs[job.id] = job
        _doc_jobs[doc_id] = job.id
    threading.Thread(target=_run_summary_job, args=(job,), daemon=True).start()
    _cleanup()
    return job


def running_summary(doc_id: str) -> Job | None:
    jid = _doc_jobs.get(doc_id)
    job = _jobs.get(jid) if jid else None
    return job if job and job.status == "running" else None


def _run_summary_job(job: Job) -> None:
    try:
        job.note = "질문을 모으는 중…"
        text_in, pin_count, q_count = build_summary_input(job.doc_id)
        if not q_count:
            raise AIError("요약할 질문이 없어요.")
        settings = config.get()
        job.note = "요약 노트를 쓰는 중…"
        if settings["backend"] == "api":
            text = _summary_api(job, settings, text_in)
        else:
            text = _summary_claude(job, settings, text_in)
        text = (text or "").strip()
        if job.cancelled:
            job.status = "cancelled"
            return
        if not text:
            raise AIError("빈 노트를 받았어요. 다시 시도해 주세요.")
        job.note_id = db.add_note(job.doc_id, text, pin_count, q_count)
        job.text = text
        job.status = "done"
    except AIError as e:
        if job.cancelled:
            job.status = "cancelled"
        else:
            job.error = str(e)
            job.status = "error"
    except pdfdoc.PdfError as e:
        job.error = str(e)
        job.status = "error"
    except Exception as e:
        log.exception("요약 노트 작업 실패")
        job.error = f"예상하지 못한 오류가 났어요: {e}"
        job.status = "error"
    finally:
        job.note = ""
        job.proc = None
        job.resp = None
        job.finished = time.time()
        with _jobs_lock:
            if _doc_jobs.get(job.doc_id) == job.id:
                del _doc_jobs[job.doc_id]


def _summary_claude(job: Job, settings: dict, text_in: str) -> str:
    exe = find_claude(settings.get("claude_path", ""))
    if not exe:
        raise AIError(NOT_FOUND_MSG)
    res = _call_claude(job, exe, settings, [{"type": "text", "text": text_in}],
                       ["--no-session-persistence"], system_text=SUMMARY_PROMPT)
    if res.cancelled or res.ok:
        return res.text
    if res.unknown_option:
        raise AIError(
            f"설치된 Claude Code가 '{res.unknown_option}' 옵션을 지원하지 않아요. "
            "명령 프롬프트에서 claude update 를 실행해 최신 버전으로 업데이트해 주세요."
        )
    raise AIError(res.error or "Claude Code에서 알 수 없는 오류가 났어요.")


def _summary_api(job: Job, settings: dict, text_in: str) -> str:
    body = {
        "model": settings.get("api_model") or config.API_MODELS[0],
        "max_tokens": 6000,
        "system": SUMMARY_PROMPT,  # 설정의 "답변 스타일 추가 지시"는 요약에 넣지 않아요
        "messages": [{"role": "user", "content": text_in}],
        "stream": True,
    }
    return _api_stream(job, _api_key(settings), body)


# ---------------------------------------------------------------- 연결 테스트

TEST_PROMPT = "연결 테스트예요. '연결 성공'이라고만 답해 주세요."


def test_connection(settings: dict) -> dict:
    if settings.get("backend") == "api":
        key = (settings.get("api_key") or "").strip()
        if not key:
            return {"ok": False, "message": "API 키가 비어 있어요."}
        model = settings.get("api_model") or config.API_MODELS[0]
        body = {"model": model, "max_tokens": 32, "messages": [{"role": "user", "content": TEST_PROMPT}]}
        req = urllib.request.Request(api_url(), data=json.dumps(body).encode("utf-8"), method="POST",
                                     headers=_api_headers(key))
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            text = "".join(c.get("text", "") for c in data.get("content", []) if c.get("type") == "text")
            return {"ok": True, "message": f"API 연결 성공 ({model}): {text.strip()}"}
        except urllib.error.HTTPError as e:
            return {"ok": False, "message": _api_http_error(e)}
        except Exception as e:
            return {"ok": False, "message": f"연결 실패: {e}"}

    exe = find_claude(settings.get("claude_path", ""))
    if not exe:
        return {"ok": False, "message": NOT_FOUND_MSG}
    version = ""
    try:
        kwargs: dict = dict(capture_output=True, timeout=60)
        if os.name == "nt":
            kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
        out = subprocess.run([exe, "--version"], **kwargs)
        version = out.stdout.decode("utf-8", "replace").strip()
    except Exception as e:
        return {"ok": False, "message": f"Claude Code를 실행하지 못했어요: {e}"}
    job = Job(0)
    res = _call_claude(job, exe, settings, [{"type": "text", "text": TEST_PROMPT}], ["--no-session-persistence"])
    if res.ok:
        return {"ok": True, "message": f"Claude Code {version} 연결 성공: {res.text.strip()}", "path": exe}
    if res.unknown_option:
        return {"ok": False, "message": f"설치된 Claude Code({version})가 '{res.unknown_option}' 옵션을 지원하지 않아요. "
                                       "claude update 로 업데이트해 주세요."}
    return {"ok": False, "message": res.error, "path": exe}
