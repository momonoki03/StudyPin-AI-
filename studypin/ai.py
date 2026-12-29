"""AI 연결: Claude Code(구독), Anthropic API(키), 또는 로컬 AI(LM Studio 등).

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


# ---------------------------------------------------------------- 질문 수준에 따라 모델 고르기
# 아래 키워드 목록은 마음대로 고쳐도 돼요. 대소문자와 띄어쓰기는 무시하고 비교해요.

TIERS = config.TIERS  # ("light", "normal", "deep")
TIER_NAMES = {"light": "가볍게", "normal": "보통", "deep": "깊게"}

# 하나라도 들어 있으면 '깊게'
DEEP_KEYWORDS = [
    "증명", "유도", "도출", "전개", "단계별", "한 단계씩", "처음부터", "자세히", "풀이 과정", "계산 과정",
    "왜 성립", "성립하는 이유", "엄밀", "derive", "derivation", "prove", "proof", "step by step",
]
# 같은 핀에서 이미 질문을 STUCK_MIN_QUESTIONS개 이상 했는데 이 말이 또 나오면 '깊게'
STUCK_KEYWORDS = ["이해가 안", "이해 안", "모르겠", "헷갈", "다시 설명", "여전히", "아직도", "무슨 말인지"]
STUCK_MIN_QUESTIONS = 2
# 짧은 질문에 이 말이 들어 있으면 '가볍게'
LIGHT_KEYWORDS = [
    "뜻", "의미", "뭐야", "뭐예요", "무엇", "기호", "읽는 법", "발음", "약자", "약어", "풀네임", "영어로", "한국어로",
    "번역", "단위",
]
LIGHT_MAX_CHARS = 30  # 이 글자 수 이하여야 '가볍게'
DEEP_MIN_CHARS = 300  # 이 글자 수를 넘으면 '깊게'

# [더 깊게 다시 답하기]를 누르면 대화에 추가되는 요청 (messages.kind = "deeper")
DEEPER_TEXT = "방금 질문을 더 깊고 자세하게, 단계별로 다시 설명해 주세요. 앞의 설명에서 부족했던 부분을 채워 주세요."


def _squash(text: str) -> str:
    return re.sub(r"\s+", "", text or "").lower()


def _has_any(text: str, keywords: list[str]) -> bool:
    return any(_squash(k) in text for k in keywords)


def choose_tier(question: str, prior: list[dict], requested: str | None, pin: dict) -> tuple[str, str]:
    """(단계, 이유) 반환. 이유는 화면 표시와 로그용이에요. 예: ("deep", "증명·유도 질문")

    위에서부터 먼저 맞는 규칙을 써요. requested 는 사용자가 고른 단계("light" | "normal" | "deep"),
    [더 깊게] 버튼이면 "deeper", 자동이면 None 이에요.
    """
    if requested in TIERS:
        return requested, "직접 선택"
    if requested == "deeper":
        return "deep", "더 깊게 요청"
    if (pin or {}).get("deep_sticky"):
        return "deep", "이 핀은 깊게 답하는 중"
    q = (question or "").strip()
    text = _squash(q)
    if _has_any(text, DEEP_KEYWORDS):
        return "deep", "증명·유도 질문"
    asked = sum(1 for m in prior or [] if m.get("role") == "user" and m.get("kind") != "deeper")
    if asked >= STUCK_MIN_QUESTIONS and _has_any(text, STUCK_KEYWORDS):
        return "deep", "여러 번 물어도 이해가 안 됨"
    if len(q) > DEEP_MIN_CHARS:
        return "deep", "긴 질문"
    if len(q) <= LIGHT_MAX_CHARS and _has_any(text, LIGHT_KEYWORDS):
        return "light", "짧은 용어 질문"
    return "normal", "기본"


def routing_on(settings: dict) -> bool:
    """질문 수준에 따라 모델을 고르는지. '항상 같은 모델'이거나 로컬 AI면 고르지 않아요."""
    return settings.get("model_mode") != "fixed" and settings.get("backend") in ("claude_code", "api")


def tier_model(settings: dict, tier: str) -> str:
    kind = "api" if settings.get("backend") == "api" else "cc"
    return settings.get(f"{kind}_model_{tier}") or config.DEFAULTS[f"{kind}_model_{tier}"]


def model_label(model: str) -> str:
    """'claude-sonnet-5-5' → 'Sonnet'. 모르는 이름은 그대로 돌려줘요."""
    low = (model or "").lower()
    for name in ("haiku", "sonnet", "opus"):
        if name in low:
            return name.capitalize()
    return model or ""


def _waiting_note(model: str) -> str:
    label = model_label(model)
    if not label:
        return "답변을 기다리는 중…"
    if label == "Sonnet":
        return "Sonnet으로 답변을 준비하는 중…"
    if label in ("Haiku", "Opus"):
        return f"{label}로 답변을 준비하는 중…"
    return f"{label} 모델로 답변을 준비하는 중…"


_AUTH_WORDS = ("authentication", "/login", "not logged in", "invalid api key", "oauth", "log in")
_LIMIT_WORDS = ("usage limit", "rate limit", "credit", "quota", "limit reached")
_MODEL_WORDS = ("not found", "not_found", "invalid", "not exist", "not available", "unavailable", "not supported", "access",
                "issue with the selected model")


def is_model_error(msg: str) -> bool:
    """고른 모델을 쓸 수 없다는 오류인지 (이름이 틀렸거나 플랜에서 못 쓰는 모델). 인증, 한도 오류는 아니에요."""
    low = (msg or "").lower()
    if any(k in low for k in _AUTH_WORDS + _LIMIT_WORDS):
        return False
    if "모델 이름을 확인" in low:  # _api_http_error 가 만든 문구
        return True
    return "model" in low and any(k in low for k in _MODEL_WORDS)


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


def conversation(msgs: list[dict]) -> list[dict]:
    """AI에게 보낼 대화로 바꿔요.

    Claude 검토 결과는 따로 보내지 않고, 고칠 필요가 있었던 경우만 원래 답 뒤에 고친 내용을 붙여요.
    """
    out: list[dict] = []
    by_uid: dict[str, dict] = {}
    for m in msgs:
        if m.get("kind") == "review":
            target = by_uid.get(m.get("review_of") or "")
            if m.get("verdict") == "bad" and target is not None:
                target["content"] += "\n\n[나중에 Claude가 검토해서 고친 내용]\n" + m["content"]
            continue
        c = dict(m)
        out.append(c)
        if c.get("uid"):
            by_uid[c["uid"]] = c
    return out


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
        self.kind = kind  # "pin"(핀 답변) | "summary"(질문 요약 노트) | "review"(로컬 답 검토)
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
        self.model = ""  # 실제로 답한 모델 이름 (알 수 있을 때)
        self.use_model: str | None = None  # 이번 작업에 쓸 모델 (None = 설정의 고정 모델)
        self.requested: str | None = None  # 사용자가 고른 단계 ("light" | "normal" | "deep" | "deeper" | None = 자동)
        self.tier = ""  # 고른 단계 ("" = 단계를 고르지 않았어요: 고정 모델, 로컬 AI)
        self.tier_reason = ""
        self.ai = ""  # 저장할 때 쓰는 "방식:모델" 이름
        self.total = 0  # 검토: 검토할 답 수
        self.done = 0  # 검토: 끝낸 수
        self.bad = 0  # 검토: 이상한 답 수

    def snapshot(self) -> dict:
        return {
            "id": self.id, "kind": self.kind, "pin_id": self.pin_id, "doc_id": self.doc_id,
            "status": self.status, "text": "" if self.kind == "review" else self.text, "note": self.note,
            "error": self.error, "message_id": self.message_id, "note_id": self.note_id, "ai": self.ai,
            "total": self.total, "done": self.done, "bad": self.bad,
            "tier": self.tier, "model": self.model or self.use_model or "", "tier_reason": self.tier_reason,
        }


_jobs: dict[str, Job] = {}
_pin_jobs: dict[int, str] = {}
_doc_jobs: dict[str, str] = {}  # 문서 id -> 진행 중인 요약 노트 작업 id
_jobs_lock = threading.Lock()


def start_job(pin_id: int, requested: str | None = None) -> Job:
    """requested: 사용자가 고른 단계. 자동이면 None, [더 깊게] 버튼이면 "deeper"."""
    with _jobs_lock:
        jid = _pin_jobs.get(pin_id)
        if jid and jid in _jobs and _jobs[jid].status == "running":
            return _jobs[jid]
        job = Job(pin_id)
        job.requested = requested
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
        msgs = conversation(db.list_messages(pin["id"]))
        if not msgs or msgs[-1]["role"] != "user":
            raise AIError("보낼 질문이 없어요.")
        settings = config.get()
        if routing_on(settings):
            requested = job.requested
            if requested is None and msgs[-1].get("kind") == "deeper":  # [더 깊게] 요청을 다시 시도할 때
                requested = "deeper"
            job.tier, job.tier_reason = choose_tier(msgs[-1]["content"], msgs[:-1], requested, pin)
            job.use_model = tier_model(settings, job.tier)
            log.info("모델 선택: tier=%s model=%s reason=%s", job.tier, job.use_model, job.tier_reason)
        job.note = "페이지를 읽는 중…"
        ctx = PinContext(pin, doc, path)
        job.note = _waiting_note(job.use_model or "")
        try:
            text = _answer(job, settings, ctx, pin, msgs)
        except AIError as e:
            # 고른 모델을 쓸 수 없으면 '보통' 단계로 한 번만 다시 해 봐요 (인증, 한도 오류는 그대로 보여 줘요)
            if job.tier not in ("light", "deep") or job.cancelled or job.text or not is_model_error(str(e)):
                raise
            failed = job.use_model
            job.tier, job.use_model, job.model = "normal", tier_model(settings, "normal"), ""
            if job.use_model == failed:
                raise
            log.info("모델 대체: %s 를 쓸 수 없어서 tier=normal model=%s 로 다시 시도 (%s)", failed, job.use_model,
                     str(e)[:200])
            job.note = _waiting_note(job.use_model)
            text = _answer(job, settings, ctx, pin, msgs)
            if (text or "").strip():
                text = text.strip() + f"\n\n*({failed}를 쓸 수 없어서 {job.use_model}으로 답했어요)*"
        text = (text or "").strip()
        if job.cancelled:
            if not text:
                job.status = "cancelled"
                return
            text += "\n\n*(답변을 중간에 멈췄어요)*"
        if not text:
            raise AIError("빈 답변을 받았어요. 다시 시도해 주세요.")
        job.message_id = db.add_message(pin["id"], "assistant", text, ai=job.ai,
                                        model=(job.model or job.use_model or None) if job.tier else None,
                                        tier=job.tier or None, tier_reason=job.tier_reason or None)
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


def _answer(job: Job, settings: dict, ctx: PinContext, pin: dict, msgs: list[dict]) -> str:
    """설정한 방식으로 답을 받고, 어떤 AI가 답했는지 job.ai 에 적어요."""
    if settings["backend"] == "api":
        text = run_api(job, settings, ctx, msgs)
        job.ai = "api:" + job.model
    elif settings["backend"] == "local":
        text = run_local(job, settings, ctx, msgs)
        job.ai = "local:" + job.model
    else:
        text = run_claude_code(job, settings, ctx, pin, msgs)
        job.ai = "claude_code:" + (job.model or job.use_model or (settings.get("claude_model") or "").strip())
    return text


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
    if any(k in low for k in _AUTH_WORDS):
        return (
            "Claude Code 인증에 실패했어요. 명령 프롬프트에서 claude 를 실행해 구독 계정으로 로그인했는지, "
            f"인터넷이 연결되어 있는지 확인해 주세요.\n(원래 메시지: {msg})"
        )
    if any(k in low for k in _LIMIT_WORDS):
        return f"사용 한도에 도달했을 수 있어요. 잠시 뒤에 다시 시도하거나 설정에서 API 키 방식으로 바꿔 보세요.\n(원래 메시지: {msg})"
    return msg or "Claude Code에서 알 수 없는 오류가 났어요."


def _claude_cmd(exe: str, settings: dict, sp_file: Path, optional: list[str], session_args: list[str],
                model: str | None = None) -> list[str]:
    """model: 이번 작업에 쓸 모델 (job.use_model). None 이면 설정의 고정 모델을 써요."""
    cmd = [
        exe, "-p",
        "--input-format", "stream-json",
        "--output-format", "stream-json",
        "--verbose",
        "--tools", "",
        "--system-prompt-file", str(sp_file),
    ]
    if model is None:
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
            if et == "system" and isinstance(ev.get("model"), str):
                job.model = ev["model"]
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
            res = _invoke_claude(job, _claude_cmd(exe, settings, sp_file, optional, session_args, job.use_model),
                                 payload)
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
    job.model = job.use_model or settings.get("api_model") or config.API_MODELS[0]
    body = {
        "model": job.model,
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


# ---------------------------------------------------------------- 로컬 AI (OpenAI 호환)

LOCAL_TIMEOUT = 600  # 로컬 모델은 첫 답이 느릴 수 있어요
LOCAL_DOWN_MSG = ("로컬 AI 서버에 연결하지 못했어요. LM Studio를 켜고 [Developer] 탭에서 서버를 시작(Start Server)했는지, "
                  "모델을 불러왔는지 확인해 주세요. ({})")


def _local_get(settings: dict, path: str) -> dict:
    try:
        with urllib.request.urlopen(settings["local_url"] + path, timeout=10) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except Exception as e:
        raise AIError(LOCAL_DOWN_MSG.format(getattr(e, "reason", e)))


def _local_model(settings: dict) -> str:
    model = (settings.get("local_model") or "").strip()
    if model:
        return model
    ids = [m.get("id", "") for m in _local_get(settings, "/models").get("data", [])]
    ids = [i for i in ids if i and "embed" not in i.lower()]  # 임베딩 모델은 대화를 못 해요
    if not ids:
        raise AIError("로컬 AI 서버에 불러온 모델이 없어요. LM Studio에서 모델을 불러와 주세요.")
    return ids[0]


def _local_messages(settings: dict, ctx: PinContext, msgs: list[dict], with_image: bool) -> list[dict]:
    out: list[dict] = [{"role": "system", "content": system_prompt(settings)}]
    for m in _api_messages(ctx, msgs):
        content = m["content"]
        if isinstance(content, list):
            parts = []
            for c in content:
                if c["type"] == "text":
                    parts.append({"type": "text", "text": c["text"]})
                elif with_image:
                    parts.append({"type": "image_url",
                                  "image_url": {"url": "data:image/png;base64," + c["source"]["data"]}})
            content = parts if with_image else "\n\n".join(p["text"] for p in parts)
        out.append({"role": m["role"], "content": content})
    return out


def run_local(job: Job, settings: dict, ctx: PinContext, msgs: list[dict]) -> str:
    try:
        return _local_chat(job, settings, _local_messages(settings, ctx, msgs, True))
    except AIError as e:
        if job.cancelled or job.text or not getattr(e, "bad_request", False):
            raise
    # 이미지를 못 읽는 모델이면 글자만 보내요
    job.note = "이 모델은 그림을 못 읽어서 글자만 보내는 중…"
    return _local_chat(job, settings, _local_messages(settings, ctx, msgs, False))


def _local_chat(job: Job, settings: dict, messages: list[dict], max_tokens: int = 6000) -> str:
    body = {"model": _local_model(settings), "messages": messages, "max_tokens": max_tokens,
            "temperature": 0.3, "stream": True}
    job.model = body["model"]
    req = urllib.request.Request(settings["local_url"] + "/chat/completions",
                                 data=json.dumps(body).encode("utf-8"), method="POST",
                                 headers={"content-type": "application/json", "authorization": "Bearer local"})
    try:
        resp = urllib.request.urlopen(req, timeout=LOCAL_TIMEOUT)
    except urllib.error.HTTPError as e:
        detail = ""
        try:
            data = json.loads(e.read().decode("utf-8", "replace"))
            err = data.get("error")
            detail = err.get("message", "") if isinstance(err, dict) else str(err or "")
        except Exception:
            pass
        err = AIError(f"로컬 AI 오류 ({e.code}): {detail or e.reason}")
        err.bad_request = e.code == 400
        raise err
    except (urllib.error.URLError, OSError) as e:
        raise AIError(LOCAL_DOWN_MSG.format(getattr(e, "reason", e)))
    job.resp = resp
    text = ""
    in_think = False
    try:
        for raw in resp:
            if job.cancelled:
                break
            line = raw.decode("utf-8", "replace").strip()
            if not line.startswith("data:"):
                continue
            payload = line[5:].strip()
            if payload == "[DONE]":
                break
            try:
                data = json.loads(payload)
            except ValueError:
                continue
            if data.get("error"):
                raise AIError("로컬 AI 오류: " + str(data["error"]))
            for ch in data.get("choices") or []:
                piece = (ch.get("delta") or {}).get("content") or ""
                if piece:
                    text += piece
                    # 생각 과정(<think>…</think>)은 화면에 보여주지 않아요
                    shown = re.sub(r"<think>.*?(</think>|$)", "", text, flags=re.S).lstrip()
                    in_think = "<think>" in text and "</think>" not in text
                    job.text = shown
                    job.note = "생각하는 중…" if in_think else ""
    except AIError:
        raise
    except Exception as e:
        if not job.cancelled:
            if text:
                return job.text + "\n\n*(연결이 끊겨 답변이 중간에 멈췄어요)*"
            raise AIError(f"답변을 받는 중에 연결이 끊겼어요: {e}")
    finally:
        try:
            resp.close()
        except Exception:
            pass
    return re.sub(r"<think>.*?(</think>|$)", "", text, flags=re.S).strip()


# ---------------------------------------------------------------- 질문 요약 노트

SUMMARY_PROMPT = """너는 학생의 학습 코치야. 아래는 학생이 한 교안을 공부하면서 페이지 곳곳에 핀을 찍고
튜터에게 한 질문과 받은 답이야. 이것을 바탕으로 학생 본인이 다시 볼 "질문 요약 노트"를
마크다운으로 써.

규칙:
- 학생의 질문 내용과 횟수, 미해결 여부, 같은 개념을 반복해서 물었는지를 근거로 판단해.
  근거 없이 추측하지 말고, 질문에 없는 약점을 지어내지 마.
- 학생이 직접 쓴 메모가 있으면, 학생이 이해한 내용으로 존중해서 노트에 반영하되, 틀린 부분은 부드럽게 바로잡아 줘.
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
SUMMARY_MEMO_LIMITS = (600, 300, 150)


def _clip(text: str, limit: int) -> str:
    text = (text or "").strip()
    return text if len(text) <= limit else text[:limit].rstrip() + "…"


def _qa_pairs(msgs: list[dict]) -> list[list]:
    """메시지를 [질문, 답(없으면 None)] 쌍으로 묶어요."""
    pairs: list[list] = []
    for m in conversation(msgs):
        if m.get("kind") == "deeper":  # [더 깊게] 요청은 질문이 아니에요. 그 답은 앞 질문의 답에 붙여요
            continue
        if m["role"] == "user":
            pairs.append([m["content"], None])
        elif pairs:
            prev = pairs[-1][1]
            pairs[-1][1] = m["content"] if prev is None else prev + "\n\n" + m["content"]
    return pairs


def build_summary_input(doc_id: str) -> tuple[str, int, int, int]:
    """요약에 넣을 자료 (텍스트, 질문 핀 수, 질문 수, 메모 수). 이미지는 보내지 않아요."""
    doc = db.get_document(doc_id) or {}
    path = library.resolve(doc_id)
    title = doc.get("title") or (Path(path).stem if path else "교안")
    items = []
    for pin in db.list_pins(doc_id):  # 페이지, 핀 번호 순서
        if pin["kind"] == "memo":
            if (pin["memo"] or "").strip():
                items.append({"pin": pin, "pairs": [], "memo": pin["memo"]})
            continue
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
    memo_count = sum(1 for it in items if "memo" in it)
    pin_count = len(items) - memo_count
    header = (
        f"[교안 제목] {title} (총 {doc.get('page_count') or '?'}쪽)\n"
        f"[기록] 핀 {pin_count}개, 질문 {q_count}개, 답을 받은 질문 {a_count}개, 메모 {memo_count}개\n"
        "아래는 핀별 질문 기록과 학생이 직접 쓴 메모예요. 노트 제목에는 위의 교안 제목을 써."
    )

    def render(limit: int, dropped: set, memo_limit: int, with_near: bool = True) -> str:
        parts = [header]
        for it in items:
            pin = it["pin"]
            if "memo" in it:
                if pin["id"] not in dropped:
                    parts.append(f"## 메모 · {pin['page'] + 1}쪽\n{_clip(it['memo'], memo_limit)}")
                continue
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

    # 너무 길면 답변 → 메모 순서로 줄이고, 그래도 길면 오래된 핀의 답변과 메모를 생략해요
    steps = [(limit, SUMMARY_MEMO_LIMITS[0]) for limit in SUMMARY_ANSWER_LIMITS]
    steps += [(SUMMARY_ANSWER_LIMITS[-1], memo_limit) for memo_limit in SUMMARY_MEMO_LIMITS[1:]]
    for limit, memo_limit in steps:
        text = render(limit, set(), memo_limit)
        if len(text) <= SUMMARY_MAX_CHARS:
            return text, pin_count, q_count, memo_count
    dropped: set = set()
    for it in sorted(items, key=lambda x: x["pin"].get("created_at") or 0):
        dropped.add(it["pin"]["id"])
        text = render(limit, dropped, memo_limit)
        if len(text) <= SUMMARY_MAX_CHARS:
            return text, pin_count, q_count, memo_count
    return render(limit, dropped, memo_limit, with_near=False), pin_count, q_count, memo_count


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
        text_in, pin_count, q_count, memo_count = build_summary_input(job.doc_id)
        if not q_count:
            raise AIError("요약할 질문이 없어요.")
        settings = config.get()
        if routing_on(settings):
            job.tier, job.tier_reason = settings.get("summary_tier") or "normal", "요약 노트"
            job.use_model = tier_model(settings, job.tier)
            log.info("모델 선택: tier=%s model=%s reason=%s", job.tier, job.use_model, job.tier_reason)
        job.note = "요약 노트를 쓰는 중…"
        if settings["backend"] == "api":
            text = _summary_api(job, settings, text_in)
        elif settings["backend"] == "local":
            text = _local_chat(job, settings, [{"role": "system", "content": SUMMARY_PROMPT},
                                               {"role": "user", "content": text_in}])
        else:
            text = _summary_claude(job, settings, text_in)
        text = (text or "").strip()
        if job.cancelled:
            job.status = "cancelled"
            return
        if not text:
            raise AIError("빈 노트를 받았어요. 다시 시도해 주세요.")
        job.note_id = db.add_note(job.doc_id, text, pin_count, q_count, memo_count)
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
        "model": job.use_model or settings.get("api_model") or config.API_MODELS[0],
        "max_tokens": 6000,
        "system": SUMMARY_PROMPT,  # 설정의 "답변 스타일 추가 지시"는 요약에 넣지 않아요
        "messages": [{"role": "user", "content": text_in}],
        "stream": True,
    }
    return _api_stream(job, _api_key(settings), body)


# ---------------------------------------------------------------- 로컬 AI 답 검토

REVIEW_PROMPT = """너는 대학 강의 교안을 잘 아는 검토자야. 작은 로컬 AI 튜터가 학생의 질문에 한 답을 검토해.
함께 주어지는 페이지 이미지에서 빨간 원이 학생이 핀을 찍은 곳이야.

판단 기준:
- "고칠 필요 있음": 내용이 틀렸거나, 질문의 핵심에 답하지 않았거나, 중요한 내용이 빠져서 학생이 잘못 이해할 수 있는 경우.
- "괜찮음": 핵심이 맞으면 표현이 조금 어색하거나 덜 자세해도 괜찮음으로 봐. 사소한 흠으로 고칠 필요 있음이라고 하지 마.

출력 형식 (꼭 지켜):
첫 줄에 정확히 "판정: 괜찮음" 또는 "판정: 고칠 필요 있음" 만 써.
- 괜찮음이면 다음 줄에 한 문장으로 짧게 평해.
- 고칠 필요 있음이면 다음 두 부분을 써:
  **틀린 부분**
  - 무엇이 왜 틀렸는지 목록으로 짧게
  **고친 답**
  학생에게 바로 보여 줄 완성된 답. 쉬운 말, 짧은 문단과 목록, 한국어 존댓말.

수식은 LaTeX($...$, \\frac 같은 것)를 쓰지 말고 일반 텍스트와 유니코드 기호로 써."""

REVIEW_OK_DEFAULT = "핵심이 맞아요."

_review_jobs: dict[str, str] = {}  # 문서 id -> 진행 중인 검토 작업 id


def review_targets(doc_id: str) -> list[tuple[dict, dict]]:
    """아직 검토하지 않은 로컬 AI 답 (핀, 메시지) 목록. 페이지, 핀 번호, 시간 순서예요."""
    out = []
    for pin in db.list_pins(doc_id):
        if pin["kind"] == "memo" or not pin.get("unreviewed"):
            continue
        msgs = db.list_messages(pin["id"])
        done = {m.get("review_of") for m in msgs if m.get("kind") == "review"}
        for m in msgs:
            if (m["role"] == "assistant" and not m.get("kind") and (m.get("ai") or "").startswith("local:")
                    and m.get("uid") not in done):
                out.append((pin, m))
    return out


def start_review(doc_id: str) -> Job:
    """문서의 로컬 AI 답을 Claude로 검토해요. 이미 진행 중이면 그 작업을 돌려줘요."""
    with _jobs_lock:
        jid = _review_jobs.get(doc_id)
        if jid and jid in _jobs and _jobs[jid].status == "running":
            return _jobs[jid]
        job = Job(0, kind="review", doc_id=doc_id)
        _jobs[job.id] = job
        _review_jobs[doc_id] = job.id
    threading.Thread(target=_run_review_job, args=(job,), daemon=True).start()
    _cleanup()
    return job


def running_review(doc_id: str) -> Job | None:
    jid = _review_jobs.get(doc_id)
    job = _jobs.get(jid) if jid else None
    return job if job and job.status == "running" else None


def _review_input(ctx: PinContext, msgs: list[dict], target: dict) -> str:
    idx = next(i for i, m in enumerate(msgs) if m["id"] == target["id"])
    before = conversation(msgs[:idx])
    question: list[str] = []
    while before and before[-1]["role"] == "user":
        question.insert(0, before.pop()["content"])
    parts = [ctx.header]
    if before:
        parts.append("[이 질문 전에 나눈 대화]\n" + _format_history(before))
    parts.append("[학생 질문]\n" + ("\n\n".join(question) or "(질문 없음)"))
    parts.append("[검토할 튜터의 답]\n" + target["content"])
    return "\n\n".join(parts)


def parse_review(text: str) -> tuple[str, str]:
    """Claude의 검토 글을 ("ok" | "bad", 보여 줄 내용)으로 나눠요."""
    text = (text or "").strip()
    m = re.search(r"\**\s*판정\s*[:：]\s*\**\s*(괜찮음|고칠\s*필요\s*있음)\s*\**[^\n]*\n?", text)
    if m:
        verdict = "ok" if m.group(1) == "괜찮음" else "bad"
        body = (text[:m.start()] + text[m.end():]).strip()
    else:
        verdict = "bad" if "고친 답" in text else "ok"
        body = text
    if verdict == "ok" and not body:
        body = REVIEW_OK_DEFAULT
    return verdict, body


def _reviewer(settings: dict):
    """검토에 쓸 Claude를 골라요: API 방식을 쓰고 있으면 API, 아니면 Claude Code, 그것도 없으면 API 키."""
    key = (settings.get("api_key") or "").strip()
    exe = find_claude(settings.get("claude_path", ""))
    if settings.get("backend") == "api" and key or (not exe and key):
        model = settings.get("api_model") or config.API_MODELS[0]

        def call_api(job: Job, ctx: PinContext, text: str) -> tuple[str, str]:
            body = {"model": model, "max_tokens": 4096, "system": REVIEW_PROMPT, "stream": True,
                    "messages": [{"role": "user", "content": [ctx.image_block(), {"type": "text", "text": text}]}]}
            return _api_stream(job, key, body), "api:" + model
        return call_api
    if exe:
        def call_cc(job: Job, ctx: PinContext, text: str) -> tuple[str, str]:
            res = _call_claude(job, exe, settings, [ctx.image_block(), {"type": "text", "text": text}],
                               ["--no-session-persistence"], system_text=REVIEW_PROMPT)
            if res.cancelled:
                return "", ""
            if not res.ok:
                if res.unknown_option:
                    raise AIError(f"설치된 Claude Code가 '{res.unknown_option}' 옵션을 지원하지 않아요. "
                                  "claude update 로 업데이트해 주세요.")
                raise AIError(res.error or "Claude Code에서 알 수 없는 오류가 났어요.")
            return res.text, "claude_code:" + (job.model or (settings.get("claude_model") or "").strip())
        return call_cc
    raise AIError("검토하려면 Claude가 필요해요. Claude Code를 설치하고 로그인하거나, 설정에 API 키를 넣어 주세요.")


def _run_review_job(job: Job) -> None:
    try:
        settings = config.get()
        call = _reviewer(settings)
        targets = review_targets(job.doc_id)
        job.total = len(targets)
        if not targets:
            raise AIError("검토할 로컬 AI 답이 없어요.")
        path = library.resolve(job.doc_id)
        if not path:
            raise AIError("PDF 파일을 찾을 수 없어요. 파일이 옮겨졌거나 내용이 바뀌었을 수 있어요.")
        doc = db.get_document(job.doc_id)
        for pin, target in targets:
            if job.cancelled:
                break
            pin = db.get_pin(pin["id"])
            if not pin or pin.get("deleted"):
                job.total -= 1
                continue
            msgs = db.list_messages(pin["id"])
            if any(m.get("review_of") == target["uid"] for m in msgs):  # 다른 기기에서 이미 검토했어요
                job.total -= 1
                continue
            job.note = f"핀 {pin['num']} 검토하는 중… ({job.done + 1}/{job.total})"
            ctx = PinContext(pin, doc, path)
            job.text = ""
            job.model = ""
            text, ai_name = call(job, ctx, _review_input(ctx, msgs, target))
            if job.cancelled:
                break
            if not (text or "").strip():
                raise AIError("Claude에게서 빈 검토 결과를 받았어요.")
            verdict, body = parse_review(text)
            db.add_message(pin["id"], "assistant", body, ai=ai_name, kind="review", verdict=verdict,
                           review_of=target["uid"])
            db.clear_session(pin["id"])  # 다음 질문 때 고친 내용까지 함께 보내도록 새 대화로 시작해요
            if verdict == "bad":
                db.set_pin_flag(pin["id"], 1)
                job.bad += 1
            job.done += 1
        job.status = "cancelled" if job.cancelled else "done"
    except AIError as e:
        if job.cancelled:
            job.status = "cancelled"
        else:
            msg = str(e)
            if job.done:
                msg = f"{job.done}개는 검토해서 저장했고, 나머지는 하지 못했어요. 나중에 다시 누르면 남은 것만 검토해요.\n{msg}"
            job.error = msg
            job.status = "error"
    except pdfdoc.PdfError as e:
        job.error = str(e)
        job.status = "error"
    except Exception as e:
        log.exception("검토 작업 실패")
        job.error = f"예상하지 못한 오류가 났어요: {e}"
        job.status = "error"
    finally:
        job.note = ""
        job.text = ""
        job.proc = None
        job.resp = None
        job.finished = time.time()
        with _jobs_lock:
            if _review_jobs.get(job.doc_id) == job.id:
                del _review_jobs[job.doc_id]


# ---------------------------------------------------------------- 연결 테스트

TEST_PROMPT = "연결 테스트예요. '연결 성공'이라고만 답해 주세요."


def test_connection(settings: dict) -> dict:
    if settings.get("backend") == "local":
        try:
            model = _local_model(settings)
            job = Job(0)
            text = _local_chat(job, settings, [{"role": "user", "content": TEST_PROMPT}], max_tokens=1024)
            return {"ok": True, "message": f"로컬 AI 연결 성공 ({model}): {text.strip()[:200]}"}
        except AIError as e:
            return {"ok": False, "message": str(e)}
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
