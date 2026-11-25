"""PDF 폴더(서재) 스캔. 문서는 파일 내용 해시로 구분해요."""
from __future__ import annotations

import hashlib
import logging
import os
import threading
from pathlib import Path

from . import config, db, pdfdoc

log = logging.getLogger("studypin.library")
_lock = threading.RLock()
_id_to_path: dict[str, str] = {}


def _doc_id(path: Path, st: os.stat_result) -> str:
    key = str(path)
    row = db.one("SELECT size, mtime, doc_id FROM file_hashes WHERE path=?", (key,))
    if row and row["size"] == st.st_size and abs((row["mtime"] or 0) - st.st_mtime) < 1e-6:
        return row["doc_id"]
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    doc_id = h.hexdigest()[:24]
    db.execute(
        "INSERT OR REPLACE INTO file_hashes(path, size, mtime, doc_id) VALUES(?,?,?,?)",
        (key, st.st_size, st.st_mtime, doc_id),
    )
    return doc_id


def scan() -> dict:
    settings = config.get()
    lib = settings.get("library_dir") or ""
    root = Path(lib).expanduser() if lib else None
    if root is None or not root.is_dir():
        return {"ok": False, "error": "PDF 폴더를 찾을 수 없어요. 설정에서 폴더를 다시 골라 주세요.", "root": lib, "docs": []}

    stats = db.pin_stats()
    docs: list[dict] = []
    seen: set[str] = set()
    new_map: dict[str, str] = {}
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if not d.startswith(".") and d != "__pycache__")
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
            rel = os.path.relpath(dirpath, root)
            folder = "" if rel == "." else rel.replace(os.sep, "/")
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
    with _lock:
        _id_to_path.clear()
        _id_to_path.update(new_map)
    return {"ok": True, "root": str(root), "docs": docs}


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
