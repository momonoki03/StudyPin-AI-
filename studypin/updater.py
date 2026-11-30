"""업데이트 확인과 적용.

따로 서버 없이 GitHub 저장소를 기준으로 해요.
- git clone으로 설치했으면: git fetch 로 새 커밋이 있는지 보고, [업데이트]를 누르면 git pull 해요.
- zip으로 받았으면: GitHub에 올라온 config.py 의 버전 번호만 확인해서 알려 줘요.
DB와 설정은 데이터 폴더에 있어서 업데이트해도 그대로예요.
"""
from __future__ import annotations

import hashlib
import logging
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request

from . import config

log = logging.getLogger("studypin.updater")

DEFAULT_REPO = "momonoki03/StudyPin-AI-"
DEFAULT_BRANCH = "main"
CHECK_INTERVAL = 3600  # 한 시간마다 다시 확인해요
GIT_TIMEOUT = 60

_lock = threading.Lock()
_state: dict = {
    "current": config.APP_VERSION,
    "latest": None,  # GitHub에 있는 버전 번호
    "behind": 0,  # 받지 않은 커밋 수 (git 설치일 때)
    "available": False,
    "can_update": False,  # [업데이트] 버튼으로 받을 수 있는지 (git clone 설치)
    "checked_at": None,
    "error": None,
    "updating": False,
    "updated": False,  # 받았고 다시 켜기만 하면 돼요
}
_started = False

_VERSION_RE = re.compile(r'APP_VERSION\s*=\s*"([^"]+)"')


def version_tuple(v: str | None) -> tuple:
    return tuple(int(x) for x in re.findall(r"\d+", v or ""))


def newer(a: str | None, b: str | None) -> bool:
    """a가 b보다 새 버전이면 True"""
    return bool(a) and version_tuple(a) > version_tuple(b)


# ---------------------------------------------------------------- git

def _git_exe() -> str | None:
    found = shutil.which("git")
    if found:
        return found
    for p in ("/usr/bin/git", "/opt/homebrew/bin/git", "/usr/local/bin/git",
              r"C:\Program Files\Git\cmd\git.exe", r"C:\Program Files (x86)\Git\cmd\git.exe"):
        if os.path.isfile(p):
            return p
    return None


def _git(*args: str, timeout: float = GIT_TIMEOUT) -> subprocess.CompletedProcess:
    exe = _git_exe()
    if not exe:
        raise FileNotFoundError("git")
    kwargs: dict = dict(cwd=str(config.BASE_DIR), capture_output=True, timeout=timeout)
    if os.name == "nt":
        kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
    env = dict(os.environ)
    env["GIT_TERMINAL_PROMPT"] = "0"  # 비밀번호를 묻느라 멈추지 않게 해요
    env["LC_ALL"] = "C"
    kwargs["env"] = env
    return subprocess.run([exe, *args], **kwargs)


def _out(cp: subprocess.CompletedProcess) -> str:
    return (cp.stdout or b"").decode("utf-8", "replace").strip()


def _err(cp: subprocess.CompletedProcess) -> str:
    return ((cp.stderr or b"") + (cp.stdout or b"")).decode("utf-8", "replace").strip()


def is_git_install() -> bool:
    return (config.BASE_DIR / ".git").exists() and _git_exe() is not None


def _check_git() -> dict:
    cp = _git("fetch", "--quiet", "origin")
    if cp.returncode != 0:
        raise RuntimeError("GitHub에 연결하지 못했어요: " + _err(cp)[-300:])
    up = _git("rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{u}")
    upstream = _out(up) if up.returncode == 0 else f"origin/{DEFAULT_BRANCH}"
    cnt = _git("rev-list", "--count", f"HEAD..{upstream}")
    behind = int(_out(cnt) or 0) if cnt.returncode == 0 else 0
    show = _git("show", f"{upstream}:studypin/config.py")
    m = _VERSION_RE.search(_out(show)) if show.returncode == 0 else None
    latest = m.group(1) if m else None
    return {"latest": latest, "behind": behind, "can_update": True,
            "available": behind > 0 or newer(latest, config.APP_VERSION)}


def _check_web() -> dict:
    url = f"https://raw.githubusercontent.com/{DEFAULT_REPO}/{DEFAULT_BRANCH}/studypin/config.py"
    req = urllib.request.Request(url, headers={"User-Agent": "StudyPin-update-check"})
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            text = resp.read(200_000).decode("utf-8", "replace")
    except urllib.error.URLError as e:
        # python.org 맥 파이썬은 인증서가 설치되지 않은 경우가 많아요. 그때는 시스템 curl로 받아요.
        curl = shutil.which("curl")
        if not curl or "CERTIFICATE" not in str(e).upper():
            raise
        kwargs: dict = dict(capture_output=True, timeout=20)
        if os.name == "nt":
            kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
        cp = subprocess.run([curl, "-fsSL", "-A", "StudyPin-update-check", url], **kwargs)
        if cp.returncode != 0:
            raise
        text = cp.stdout.decode("utf-8", "replace")
    m = _VERSION_RE.search(text)
    latest = m.group(1) if m else None
    return {"latest": latest, "behind": 0, "can_update": False, "available": newer(latest, config.APP_VERSION)}


def check() -> dict:
    """지금 바로 확인해요. 실패해도 예외를 던지지 않고 error에 적어요."""
    try:
        info = _check_git() if is_git_install() else _check_web()
        with _lock:
            if not _state["updated"]:
                _state.update(info, error=None)
            _state["checked_at"] = time.time()
        if info["available"]:
            log.info("새 버전이 있어요: %s (받지 않은 커밋 %s개)", info["latest"], info["behind"])
    except Exception as e:
        log.info("업데이트 확인 실패: %s", e)
        with _lock:
            _state.update(error=str(e), checked_at=time.time())
    return status()


def status() -> dict:
    with _lock:
        return dict(_state)


def start_background() -> None:
    """앱이 켜지고 조금 뒤에 확인하고, 그 뒤로 한 시간마다 확인해요."""
    global _started
    if _started or os.environ.get("STUDYPIN_NO_UPDATE_CHECK"):
        return
    _started = True

    def loop():
        time.sleep(5)
        while True:
            check()
            time.sleep(CHECK_INTERVAL)

    threading.Thread(target=loop, daemon=True, name="update-check").start()


# ---------------------------------------------------------------- 적용

def _file_hash(path) -> str:
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest()
    except OSError:
        return ""


def apply() -> dict:
    """git pull 로 새 코드를 받아요. 다시 켜야 적용돼요."""
    if not is_git_install():
        return {"ok": False, "message": "이 설치는 git으로 받은 게 아니라서 자동 업데이트를 할 수 없어요. "
                                        "GitHub에서 새 파일을 받아 주세요."}
    with _lock:
        if _state["updating"]:
            return {"ok": False, "message": "이미 업데이트하는 중이에요."}
        _state["updating"] = True
    try:
        req = config.BASE_DIR / "requirements.txt"
        before = _file_hash(req)
        cp = _git("pull", "--ff-only", timeout=180)
        if cp.returncode != 0:
            detail = _err(cp)[-600:]
            hint = ""
            if "local changes" in detail or "overwritten" in detail:
                hint = "이 컴퓨터에서 앱 파일을 직접 고친 부분이 있어서 받을 수 없어요. "
            elif "Not possible to fast-forward" in detail or "diverg" in detail:
                hint = "이 컴퓨터에만 있는 커밋이 있어서 자동으로 합칠 수 없어요. "
            return {"ok": False, "message": f"업데이트를 받지 못했어요. {hint}\n{detail}"}
        note = ""
        if _file_hash(req) != before:
            pip = subprocess.run([sys.executable, "-m", "pip", "install", "-r", str(req)],
                                 cwd=str(config.BASE_DIR), capture_output=True, timeout=600,
                                 **({"creationflags": getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)}
                                    if os.name == "nt" else {}))
            if pip.returncode != 0:
                note = " 필요한 패키지 일부를 설치하지 못했어요. 문제가 생기면 .venv 폴더를 지우고 다시 실행해 주세요."
        with _lock:
            _state.update(updated=True, available=False, behind=0)
        log.info("업데이트를 받았어요: %s", _out(cp)[-300:])
        return {"ok": True, "message": "업데이트를 받았어요. 앱을 다시 켜면 적용돼요." + note}
    except subprocess.TimeoutExpired:
        return {"ok": False, "message": "업데이트를 받는 데 너무 오래 걸려요. 인터넷 연결을 확인해 주세요."}
    except Exception as e:
        log.exception("업데이트 실패")
        return {"ok": False, "message": f"업데이트 중 오류가 났어요: {e}"}
    finally:
        with _lock:
            _state["updating"] = False


def relaunch() -> None:
    """지금 앱과 같은 방법으로 새 앱을 띄워요 (지금 앱이 완전히 꺼진 뒤에 불러요)."""
    script = str(config.BASE_DIR / "app.py")
    cmd = [sys.executable, script, *sys.argv[1:]]
    kwargs: dict = dict(cwd=str(config.BASE_DIR), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL, close_fds=True)
    if os.name == "nt":
        kwargs["creationflags"] = 0x00000008 | 0x00000200  # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
    else:
        kwargs["start_new_session"] = True
    subprocess.Popen(cmd, **kwargs)
    log.info("새 버전으로 다시 켜요: %s", cmd)
