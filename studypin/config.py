"""경로와 설정(config.json) 관리."""
from __future__ import annotations

import json
import logging
import os
import threading
from pathlib import Path

APP_NAME = "StudyPin"
APP_VERSION = "0.5.0"

# 앱 코드가 있는 폴더 (StudyPin/)
BASE_DIR = Path(__file__).resolve().parent.parent
WEB_DIR = BASE_DIR / "web"


def _data_dir() -> Path:
    env = os.environ.get("STUDYPIN_DATA")
    if env:
        return Path(env).expanduser()
    return Path.home() / ".studypin"


# 핀, 대화, 진도, 설정이 저장되는 폴더 (사용자 홈의 .studypin)
DATA_DIR = _data_dir()
CONFIG_PATH = DATA_DIR / "config.json"
DB_PATH = DATA_DIR / "studypin.db"
WORK_DIR = DATA_DIR / "claude_work"
PIN_IMG_DIR = WORK_DIR / "pin_images"
LOG_PATH = DATA_DIR / "studypin.log"

# API 키 방식에서 고를 수 있는 모델 (직접 입력도 가능)
API_MODELS = ["claude-sonnet-5-5", "claude-opus-5-5", "claude-haiku-5-5"]
# Claude Code 방식에서 고를 수 있는 모델 별칭 ("" = Claude Code 기본값)
CLAUDE_MODELS = ["", "sonnet", "opus", "haiku"]

DEFAULTS: dict = {
    "library_dir": "",
    "backend": "claude_code",  # "claude_code" | "api" | "local"
    "claude_path": "",
    "claude_model": "",
    "api_key": "",
    "api_model": API_MODELS[0],
    # 질문 수준에 따라 모델 고르기 (0.4.0). 로컬 AI 방식에는 적용하지 않아요.
    "model_mode": "auto",  # "auto"(자동) | "fixed"(고정: 위의 claude_model / api_model 하나만 사용)
    "cc_model_light": "haiku",  # Claude Code 방식 단계별 모델 별칭
    "cc_model_normal": "sonnet",
    "cc_model_deep": "opus",
    "api_model_light": "claude-haiku-5-5",
    "api_model_normal": "claude-sonnet-5-5",
    "api_model_deep": "claude-opus-5-5",
    "summary_tier": "normal",  # 요약 노트를 만들 때 쓸 단계
    # 로컬 AI (LM Studio, Ollama 같은 OpenAI 호환 서버)
    "local_url": "http://localhost:1234/v1",
    "local_model": "",  # "" = 서버에 올라온 첫 모델
    "custom_instructions": "",
    "split": 0.8,  # 화면에서 PDF가 차지하는 비율
    "fit_mode": "page",  # "page"(쪽 맞춤) | "width"(폭 맞춤)
    "panel_hidden": False,
    "pins_hidden": False,  # 공부할 때 페이지 위의 핀 숨기기
    "pin_mode": "question",  # 페이지를 클릭하면: "question"(질문 핀) | "memo"(메모 핀)
    "pin_buttons": "split",  # 위쪽 핀 버튼: "split"(질문, 메모, 숨기기를 따로) | "menu"(버튼 하나와 메뉴)
    "symbol_map": "",  # 내가 추가한 수학 기호 (한 줄에 "낱말=기호" 하나)
    # 기기 간 동기화 (설정은 기기마다 따로예요. 동기화하지 않아요)
    "sync_role": "off",  # "off" | "host"(기준 컴퓨터) | "client"(기준 컴퓨터와 맞추기)
    "sync_port": 47321,  # 기준 컴퓨터가 여는 포트
    "sync_host": "",  # 클라이언트: 기준 컴퓨터 주소 (예: 192.168.0.23:47321, 맥미니.local)
    "sync_key": "",  # 짝 맺기 키 (두 컴퓨터가 같아야 해요)
    "device_name": "",  # 이 기기 이름 ("" = 컴퓨터 이름)
}

TIERS = ("light", "normal", "deep")  # 가볍게 | 보통 | 깊게
TIER_MODEL_KEYS = tuple(f"{kind}_model_{tier}" for kind in ("cc", "api") for tier in TIERS)

log = logging.getLogger("studypin.config")
_lock = threading.RLock()
_settings: dict | None = None


def ensure_dirs() -> None:
    for d in (DATA_DIR, WORK_DIR, PIN_IMG_DIR):
        d.mkdir(parents=True, exist_ok=True)


SYMBOL_MAP_MAX = 4000
SYMBOL_MAP_LINES = 200


def _clean_symbol_map(text: str) -> str:
    """'낱말=기호' 모양인 줄만 남겨요 (최대 4,000자, 200줄)."""
    lines = []
    size = 0
    for line in text.splitlines():
        word, eq, symbol = line.partition("=")
        if not eq or not word.strip() or not symbol.strip():
            continue
        line = f"{word.strip()}={symbol.strip()}"
        size += len(line) + 1
        if len(lines) >= SYMBOL_MAP_LINES or size > SYMBOL_MAP_MAX:
            break
        lines.append(line)
    return "\n".join(lines)


def _validate(data: dict) -> dict:
    out = dict(DEFAULTS)
    for key, default in DEFAULTS.items():
        value = data.get(key, default)
        if isinstance(default, bool):
            value = bool(value)
        elif isinstance(default, int):
            try:
                value = int(value)
            except (TypeError, ValueError):
                value = default
        elif isinstance(default, float):
            try:
                value = float(value)
            except (TypeError, ValueError):
                value = default
        elif isinstance(default, str):
            value = value.strip() if isinstance(value, str) else default
        out[key] = value
    if out["backend"] not in ("claude_code", "api", "local"):
        out["backend"] = "claude_code"
    out["split"] = min(0.92, max(0.5, out["split"]))
    if out["fit_mode"] not in ("page", "width"):
        out["fit_mode"] = "page"
    out["custom_instructions"] = out["custom_instructions"][:2000]
    if not out["local_url"]:
        out["local_url"] = DEFAULTS["local_url"]
    out["local_url"] = out["local_url"].rstrip("/")[:300]
    if not out["api_model"]:
        out["api_model"] = API_MODELS[0]
    if out["model_mode"] not in ("auto", "fixed"):
        out["model_mode"] = "auto"
    for key in TIER_MODEL_KEYS:  # 모델 값은 비어 있지 않은 짧은 글자여야 해요
        if not out[key] or len(out[key]) > 80:
            out[key] = DEFAULTS[key]
    if out["summary_tier"] not in TIERS:
        out["summary_tier"] = "normal"
    if out["pin_mode"] not in ("question", "memo"):
        out["pin_mode"] = "question"
    if out["pin_buttons"] not in ("split", "menu"):
        out["pin_buttons"] = "split"
    out["symbol_map"] = _clean_symbol_map(out["symbol_map"])
    if out["sync_role"] not in ("off", "host", "client"):
        out["sync_role"] = "off"
    if not 1024 <= out["sync_port"] <= 65535:
        out["sync_port"] = DEFAULTS["sync_port"]
    out["sync_host"] = out["sync_host"][:200]
    out["device_name"] = out["device_name"][:40]
    return out


def _load() -> dict:
    data: dict = {}
    try:
        with open(CONFIG_PATH, "r", encoding="utf-8") as f:
            saved = json.load(f)
        if isinstance(saved, dict):
            data = saved
    except FileNotFoundError:
        pass
    except Exception:  # 깨진 설정 파일은 기본값으로 시작
        log.exception("설정 파일을 읽지 못했어요")
    return _validate(data)


def _save(data: dict) -> None:
    ensure_dirs()
    tmp = CONFIG_PATH.with_suffix(".json.tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp, CONFIG_PATH)


def get() -> dict:
    global _settings
    with _lock:
        if _settings is None:
            _settings = _load()
        return dict(_settings)


def update(changes: dict) -> dict:
    global _settings
    with _lock:
        current = get()
        for key, value in changes.items():
            if key in DEFAULTS:
                current[key] = value
        current = _validate(current)
        _save(current)
        _settings = current
        return dict(current)


def public(data: dict) -> dict:
    """화면으로 보낼 설정. API 키 원문은 보내지 않아요."""
    out = {k: v for k, v in data.items() if k not in ("api_key", "sync_key")}
    key = data.get("api_key") or ""
    out["api_key_set"] = bool(key)
    out["api_key_hint"] = ("…" + key[-4:]) if len(key) >= 8 else ""
    out["sync_key_set"] = bool(data.get("sync_key"))
    return out


def suggested_library_dir() -> str:
    docs = Path.home() / "Documents"
    base = docs if docs.is_dir() else Path.home()
    return str(base / "StudyPin")
