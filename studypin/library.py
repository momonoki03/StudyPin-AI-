"""PDF 폴더(서재) 스캔과 과목 폴더 관리. 문서는 파일 내용 해시로 구분해요."""
from __future__ import annotations

import hashlib
import logging
import os
import re
import secrets
import shutil
import threading
from pathlib import Path

from . import config, db, pdfdoc

log = logging.getLogger("studypin.library")
_lock = threading.RLock()
_id_to_path: dict[str, str] = {}

MAX_PDF_BYTES = 300 * 1024 * 1024  # 파일 하나당 최대 300MB
MAX_IMPORT_FILES = 50  # 한 번에 가져올 수 있는 최대 개수
SUMMARY_DIR = "요약노트"  # 요약 노트 md 파일을 저장하는 폴더 (폴더 타일에서는 숨겨요)

_BAD_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_RESERVED = {"CON", "PRN", "AUX", "NUL"} | {f"COM{i}" for i in range(1, 10)} | {f"LPT{i}" for i in range(1, 10)}


class ApiError(Exception):
    """화면에 그대로 보여 줄 오류 (HTTP 상태 코드 포함)."""

    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status
        self.message = message


def _skip_dir(name: str) -> bool:
    return name.startswith(".") or name == "__pycache__" or name == SUMMARY_DIR


def hash_file(path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()[:24]


def _doc_id(path: Path, st: os.stat_result) -> str:
    key = str(path)
    row = db.one("SELECT size, mtime, doc_id FROM file_hashes WHERE path=?", (key,))
    if row and row["size"] == st.st_size and abs((row["mtime"] or 0) - st.st_mtime) < 1e-6:
        return row["doc_id"]
    doc_id = hash_file(path)
    db.execute(
        "INSERT OR REPLACE INTO file_hashes(path, size, mtime, doc_id) VALUES(?,?,?,?)",
        (key, st.st_size, st.st_mtime, doc_id),
    )
    return doc_id


def _rel(dirpath, root) -> str:
    rel = os.path.relpath(dirpath, root)
    return "" if rel == "." else rel.replace(os.sep, "/")


def scan() -> dict:
    settings = config.get()
    lib = settings.get("library_dir") or ""
    root = Path(lib).expanduser() if lib else None
    if root is None or not root.is_dir():
        return {"ok": False, "error": "PDF 폴더를 찾을 수 없어요. 설정에서 폴더를 다시 골라 주세요.", "root": lib,
                "docs": [], "folders": []}

    stats = db.pin_stats()
    docs: list[dict] = []
    folders: dict[str, dict] = {}
    seen: set[str] = set()
    new_map: dict[str, str] = {}
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if not _skip_dir(d))
        folder = _rel(dirpath, root)
        if folder:  # 빈 폴더도 목록에 넣어요
            name = folder.rsplit("/", 1)[-1]
            parent = folder.rsplit("/", 1)[0] if "/" in folder else ""
            folders[folder] = {"path": folder, "name": name, "parent": parent, "pdfs": 0, "pins_open": 0}
        for fn in sorted(filenames):
            if not fn.lower().endswith(".pdf") or fn.startswith((".", "~$")):
                continue
            p = Path(dirpath) / fn
            try:
                st = p.stat()
                doc_id = _doc_id(p, st)
            except OSError:
                continue
            if doc_id in seen:  # 같은 내용의 파일이 여러 개면 하나만 보여줘요
                continue
            seen.add(doc_id)
            new_map[doc_id] = str(p)
            row = db.get_document(doc_id)
            error = None
            pages = row["page_count"] if row else 0
            if not pages:
                try:
                    pages = pdfdoc.page_count(str(p))
                except pdfdoc.PdfError as e:
                    error = str(e)
                    pages = 0
            row = db.upsert_document(doc_id, str(p), p.stem, pages)
            st_pins = stats.get(doc_id) or {}
            docs.append({
                "id": doc_id,
                "name": p.stem,
                "file": fn,
                "folder": folder,
                "pages": row["page_count"] or 0,
                "last_page": row["last_page"] or 0,
                "max_page": row["max_page"] or 0,
                "opened_at": row["opened_at"],
                "pins": st_pins.get("total") or 0,
                "pins_open": st_pins.get("open") or 0,
                "size": st.st_size,
                "error": error,
            })
    # 폴더별 PDF 수와 미해결 핀 수는 하위 폴더까지 합쳐요
    for d in docs:
        f = d["folder"]
        while f:
            if f in folders:
                folders[f]["pdfs"] += 1
                folders[f]["pins_open"] += d["pins_open"]
            f = f.rsplit("/", 1)[0] if "/" in f else ""
    with _lock:
        _id_to_path.clear()
        _id_to_path.update(new_map)
    return {"ok": True, "root": str(root), "docs": docs, "folders": sorted(folders.values(), key=lambda x: x["path"])}


def resolve(doc_id: str) -> str | None:
    """문서 id -> 현재 파일 경로. 서재 폴더 안의 파일만 돌려줘요."""
    with _lock:
        path = _id_to_path.get(doc_id)
    if path and Path(path).is_file():
        return path
    scan()
    with _lock:
        path = _id_to_path.get(doc_id)
    if path and Path(path).is_file():
        return path
    return None


# ------------------------------------------------------------------ 경로 안전 검사

def root_dir() -> Path:
    lib = config.get().get("library_dir") or ""
    root = Path(lib).expanduser() if lib else None
    if root is None or not root.is_dir():
        raise ApiError(400, "PDF 폴더를 찾을 수 없어요. 설정에서 폴더를 다시 골라 주세요.")
    return root.resolve()


def safe_join(root: Path, rel: str | None) -> Path:
    """서재 폴더 기준 상대경로를 실제 경로로 바꿔요. 서재 밖을 가리키면 거부해요."""
    base = Path(root).resolve()
    rel = str(rel or "").replace("\\", "/")
    if not rel:
        return base
    if rel.startswith("/") or ":" in rel:  # 절대경로, 드라이브 문자(C:)
        raise ApiError(400, "폴더 경로가 잘못됐어요.")
    parts = rel.split("/")
    if any(p in ("", ".", "..") for p in parts):
        raise ApiError(400, "폴더 경로가 잘못됐어요.")
    target = base.joinpath(*parts).resolve()
    if target != base and base not in target.parents:
        raise ApiError(400, "교안 폴더 밖으로는 갈 수 없어요.")
    return target


def rel_of(root: Path, path: Path) -> str:
    return _rel(Path(path).resolve(), Path(root).resolve())


def validate_name(name, parent: Path | None = None) -> str:
    """새 폴더 이름 검사. 통과하면 앞뒤 공백을 뺀 이름을 돌려줘요."""
    name = str(name or "").strip()
    if not name:
        raise ApiError(400, "폴더 이름을 입력해 주세요.")
    if len(name) > 60:
        raise ApiError(400, "폴더 이름은 60자까지 쓸 수 있어요.")
    if _BAD_CHARS.search(name):
        raise ApiError(400, '폴더 이름에는 < > : " / \\ | ? * 를 쓸 수 없어요.')
    if name.endswith((".", " ")):
        raise ApiError(400, "폴더 이름은 마침표나 공백으로 끝날 수 없어요.")
    if name in (".", "..") or name.split(".")[0].strip().upper() in _RESERVED:
        raise ApiError(400, f"'{name}'은(는) Windows에서 폴더 이름으로 쓸 수 없어요.")
    if parent is not None and parent.is_dir():
        low = name.lower()  # Windows는 대소문자를 구분하지 않아요
        if any(c.name.lower() == low for c in parent.iterdir()):
            raise ApiError(409, "같은 이름의 폴더가 이미 있어요.")
    return name


def safe_filename(name: str, fallback: str = "교안") -> str:
    name = _BAD_CHARS.sub("_", str(name or "")).strip().rstrip(". ")
    return name or fallback


def unique_dest(folder: Path, filename: str) -> Path:
    """같은 이름이 있으면 '이름 (2).pdf', '이름 (3).pdf' 처럼 번호를 붙여요."""
    target = folder / filename
    if not target.exists():
        return target
    stem, suffix = Path(filename).stem, Path(filename).suffix
    n = 2
    while (folder / f"{stem} ({n}){suffix}").exists():
        n += 1
    return folder / f"{stem} ({n}){suffix}"


def _existing_dir(root: Path, rel: str) -> Path:
    target = safe_join(root, rel)
    if not target.is_dir():
        raise ApiError(404, "폴더를 찾을 수 없어요. 목록을 새로 고친 뒤 다시 시도해 주세요.")
    return target


# ------------------------------------------------------------------ 폴더 만들기, PDF 넣기, 옮기기

def create_folder(parent_rel: str, name: str) -> str:
    root = root_dir()
    parent = _existing_dir(root, parent_rel)
    name = validate_name(name, parent)
    target = safe_join(root, f"{rel_of(root, parent)}/{name}".lstrip("/"))
    try:
        target.mkdir()
    except FileExistsError:
        raise ApiError(409, "같은 이름의 폴더가 이미 있어요.")
    except OSError as e:
        raise ApiError(400, f"폴더를 만들 수 없어요: {e}")
    return rel_of(root, target)


def _known_docs() -> dict[str, str]:
    scan()
    with _lock:
        return dict(_id_to_path)


def import_files(paths: list, folder_rel: str, new_folder: str = "") -> dict:
    """내 컴퓨터의 PDF를 교안 폴더로 복사해요. 원본은 지우지 않아요."""
    if not isinstance(paths, list) or not paths:
        raise ApiError(400, "추가할 PDF를 골라 주세요.")
    if len(paths) > MAX_IMPORT_FILES:
        raise ApiError(400, f"한 번에 {MAX_IMPORT_FILES}개까지 추가할 수 있어요.")
    root = root_dir()
    dest = _existing_dir(root, folder_rel)
    if str(new_folder or "").strip():
        dest = safe_join(root, create_folder(rel_of(root, dest), new_folder))

    known = _known_docs()
    added: list[str] = []
    skipped: list[dict] = []
    for raw in paths:
        src = Path(str(raw or "")).expanduser()
        name = src.name or str(raw)
        try:
            if not src.is_file():
                skipped.append({"name": name, "reason": "파일을 찾을 수 없어요"})
                continue
            if src.suffix.lower() != ".pdf":
                skipped.append({"name": name, "reason": "PDF 파일이 아니에요"})
                continue
            src_r = src.resolve()
            if root in src_r.parents:
                skipped.append({"name": name, "reason": "이미 교안 폴더 안에 있어요"})
                continue
            if src.stat().st_size > MAX_PDF_BYTES:
                skipped.append({"name": name, "reason": "300MB보다 큰 파일이에요"})
                continue
            doc_id = hash_file(src)
            dup = known.get(doc_id)
            if dup:
                skipped.append({"name": name, "reason": f"같은 교안이 이미 있어요: {rel_of(root, Path(dup)) or Path(dup).name}"})
                continue
            target = unique_dest(dest, safe_filename(name))
            tmp = dest / f".~{secrets.token_hex(6)}.part"
            try:
                shutil.copy2(src, tmp)
                os.replace(tmp, target)
            finally:
                if tmp.exists():
                    tmp.unlink()
            try:
                pdfdoc.page_count(str(target))
            except pdfdoc.PdfError:
                target.unlink()
                skipped.append({"name": name, "reason": "열 수 없는 PDF예요"})
                continue
            known[doc_id] = str(target)
            added.append(target.name)
        except OSError as e:
            log.warning("PDF 복사 실패: %s (%s)", src, e)
            skipped.append({"name": name, "reason": f"복사하지 못했어요 ({e.strerror or e})"})
    if added:
        scan()
    return {"added": added, "skipped": skipped, "folder": rel_of(root, dest)}


def save_upload(stream, length: int, folder_rel: str, name: str) -> dict:
    """끌어다 놓은 PDF를 저장해요. 본문을 64KB씩 읽어 임시 파일에 쓴 뒤 옮겨요."""
    if length <= 0:
        raise ApiError(400, "빈 파일이에요.")
    if length > MAX_PDF_BYTES:
        raise ApiError(413, "300MB보다 큰 파일이에요")
    root = root_dir()
    dest = _existing_dir(root, folder_rel)
    fname = safe_filename(Path(str(name or "").replace("\\", "/")).name)
    if not fname.lower().endswith(".pdf"):
        fname += ".pdf"
    first = stream.read(min(length, 65536))
    if not first.startswith(b"%PDF-"):
        raise ApiError(400, "PDF 파일이 아니에요")
    tmp = dest / f".~upload-{secrets.token_hex(6)}.part"
    h = hashlib.sha256()
    remaining = length
    try:
        with open(tmp, "wb") as f:
            chunk = first
            while True:
                f.write(chunk)
                h.update(chunk)
                remaining -= len(chunk)
                if remaining <= 0:
                    break
                chunk = stream.read(min(65536, remaining))
                if not chunk:
                    raise ApiError(400, "파일을 끝까지 받지 못했어요")
        doc_id = h.hexdigest()[:24]
        dup = _known_docs().get(doc_id)
        if dup:
            raise ApiError(409, f"같은 교안이 이미 있어요: {rel_of(root, Path(dup)) or Path(dup).name}")
        target = unique_dest(dest, fname)
        os.replace(tmp, target)
    finally:
        if tmp.exists():
            tmp.unlink()
    try:
        pdfdoc.page_count(str(target))
    except pdfdoc.PdfError:
        target.unlink()
        raise ApiError(400, "열 수 없는 PDF예요")
    scan()
    return {"ok": True, "name": target.name, "folder": rel_of(root, dest)}


def move_doc(doc_id: str, folder_rel: str) -> str:
    """교안 파일을 다른 폴더로 옮겨요. 문서 id는 내용 해시라서 핀과 진도가 그대로예요."""
    root = root_dir()
    path = resolve(doc_id)
    if not path:
        raise ApiError(404, "PDF 파일을 찾을 수 없어요.")
    src = Path(path).resolve()
    dest = _existing_dir(root, folder_rel)
    if src.parent == dest:
        return rel_of(root, dest)
    target = unique_dest(dest, src.name)
    try:
        shutil.move(str(src), str(target))
    except OSError as e:
        raise ApiError(400, f"파일을 옮기지 못했어요. 다른 프로그램에서 열려 있는지 확인해 주세요. ({e})")
    scan()
    return rel_of(root, dest)
