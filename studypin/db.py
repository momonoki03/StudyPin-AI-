"""SQLite 저장소: 문서 진도, 핀, 대화, 요약 노트."""
from __future__ import annotations

import sqlite3
import threading
import time

_conn: sqlite3.Connection | None = None
_lock = threading.RLock()

SCHEMA = """
CREATE TABLE IF NOT EXISTS documents (
    id          TEXT PRIMARY KEY,      -- 파일 내용 해시 (이름을 바꿔도 핀이 유지돼요)
    path        TEXT,
    title       TEXT,
    page_count  INTEGER DEFAULT 0,
    last_page   INTEGER DEFAULT 0,     -- 마지막으로 본 페이지 (0부터)
    max_page    INTEGER DEFAULT 0,     -- 가장 멀리 본 페이지
    opened_at   REAL,
    created_at  REAL
);
CREATE TABLE IF NOT EXISTS file_hashes (
    path   TEXT PRIMARY KEY,
    size   INTEGER,
    mtime  REAL,
    doc_id TEXT
);
CREATE TABLE IF NOT EXISTS pins (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    doc_id          TEXT NOT NULL,
    num             INTEGER NOT NULL,  -- 문서 안에서의 핀 번호
    page            INTEGER NOT NULL,
    x               REAL NOT NULL,     -- 페이지 폭 대비 0~1
    y               REAL NOT NULL,     -- 페이지 높이 대비 0~1
    status          TEXT NOT NULL DEFAULT 'open',
    title           TEXT DEFAULT '',
    session_id      TEXT,
    session_backend TEXT,
    session_msgs    INTEGER DEFAULT 0,
    created_at      REAL,
    updated_at      REAL
);
CREATE INDEX IF NOT EXISTS idx_pins_doc ON pins(doc_id);
CREATE TABLE IF NOT EXISTS messages (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    pin_id     INTEGER NOT NULL REFERENCES pins(id) ON DELETE CASCADE,
    role       TEXT NOT NULL,          -- 'user' | 'assistant'
    content    TEXT NOT NULL,
    created_at REAL
);
CREATE INDEX IF NOT EXISTS idx_messages_pin ON messages(pin_id);
CREATE TABLE IF NOT EXISTS notes (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    doc_id     TEXT NOT NULL,
    content    TEXT NOT NULL,      -- 마크다운
    pin_count  INTEGER DEFAULT 0,  -- 몇 개 핀을 바탕으로 만들었는지
    q_count    INTEGER DEFAULT 0,  -- 질문 수
    created_at REAL
);
CREATE INDEX IF NOT EXISTS idx_notes_doc ON notes(doc_id);
"""


def init(path) -> None:
    global _conn
    with _lock:
        _conn = sqlite3.connect(str(path), check_same_thread=False, isolation_level=None, timeout=10)
        _conn.row_factory = sqlite3.Row
        _conn.execute("PRAGMA foreign_keys=ON")
        try:
            _conn.execute("PRAGMA journal_mode=WAL")
        except sqlite3.DatabaseError:
            pass
        _conn.executescript(SCHEMA)


def query(sql: str, params: tuple = ()) -> list[dict]:
    with _lock:
        return [dict(r) for r in _conn.execute(sql, params).fetchall()]


def one(sql: str, params: tuple = ()) -> dict | None:
    with _lock:
        row = _conn.execute(sql, params).fetchone()
        return dict(row) if row else None


def execute(sql: str, params: tuple = ()) -> int:
    with _lock:
        cur = _conn.execute(sql, params)
        return cur.lastrowid


# ---------- 문서 ----------

def get_document(doc_id: str) -> dict | None:
    return one("SELECT * FROM documents WHERE id=?", (doc_id,))


def upsert_document(doc_id: str, path: str, title: str, page_count: int | None) -> dict:
    with _lock:
        row = get_document(doc_id)
        now = time.time()
        if row is None:
            execute(
                "INSERT INTO documents(id, path, title, page_count, created_at) VALUES(?,?,?,?,?)",
                (doc_id, path, title, page_count or 0, now),
            )
        else:
            if row["path"] != path or row["title"] != title or (page_count and row["page_count"] != page_count):
                execute(
                    "UPDATE documents SET path=?, title=?, page_count=? WHERE id=?",
                    (path, title, page_count or row["page_count"], doc_id),
                )
        return get_document(doc_id)


def set_progress(doc_id: str, page: int) -> None:
    execute(
        "UPDATE documents SET last_page=?, max_page=MAX(COALESCE(max_page,0), ?), opened_at=? WHERE id=?",
        (page, page, time.time(), doc_id),
    )


def touch_opened(doc_id: str) -> None:
    execute("UPDATE documents SET opened_at=? WHERE id=?", (time.time(), doc_id))


def pin_stats() -> dict[str, dict]:
    rows = query(
        "SELECT doc_id, COUNT(*) AS total, SUM(CASE WHEN status='open' THEN 1 ELSE 0 END) AS open "
        "FROM pins GROUP BY doc_id"
    )
    return {r["doc_id"]: r for r in rows}


# ---------- 핀 ----------

def list_pins(doc_id: str) -> list[dict]:
    return query(
        """
        SELECT p.*,
               (SELECT COUNT(*) FROM messages m WHERE m.pin_id = p.id) AS msg_count,
               (SELECT role FROM messages m WHERE m.pin_id = p.id ORDER BY m.id DESC LIMIT 1) AS last_role,
               (SELECT COUNT(*) FROM messages m WHERE m.pin_id = p.id AND m.role = 'assistant') AS answer_count
        FROM pins p WHERE p.doc_id = ? ORDER BY p.page, p.num
        """,
        (doc_id,),
    )


def get_pin(pin_id: int) -> dict | None:
    return one("SELECT * FROM pins WHERE id=?", (pin_id,))


def create_pin(doc_id: str, page: int, x: float, y: float, title: str) -> dict:
    with _lock:
        row = one("SELECT COALESCE(MAX(num), 0) + 1 AS n FROM pins WHERE doc_id=?", (doc_id,))
        now = time.time()
        pin_id = execute(
            "INSERT INTO pins(doc_id, num, page, x, y, status, title, created_at, updated_at) "
            "VALUES(?,?,?,?,?, 'open', ?, ?, ?)",
            (doc_id, row["n"], page, x, y, title, now, now),
        )
        return get_pin(pin_id)


def set_pin_status(pin_id: int, status: str) -> None:
    execute("UPDATE pins SET status=?, updated_at=? WHERE id=?", (status, time.time(), pin_id))


def delete_pin(pin_id: int) -> None:
    with _lock:
        execute("DELETE FROM messages WHERE pin_id=?", (pin_id,))
        execute("DELETE FROM pins WHERE id=?", (pin_id,))


def set_session(pin_id: int, session_id: str, backend: str, msgs: int) -> None:
    execute(
        "UPDATE pins SET session_id=?, session_backend=?, session_msgs=? WHERE id=?",
        (session_id, backend, msgs, pin_id),
    )


def clear_session(pin_id: int) -> None:
    execute("UPDATE pins SET session_id=NULL, session_backend=NULL, session_msgs=0 WHERE id=?", (pin_id,))


# ---------- 메시지 ----------

def list_messages(pin_id: int) -> list[dict]:
    return query("SELECT * FROM messages WHERE pin_id=? ORDER BY id", (pin_id,))


def add_message(pin_id: int, role: str, content: str) -> int:
    with _lock:
        now = time.time()
        msg_id = execute(
            "INSERT INTO messages(pin_id, role, content, created_at) VALUES(?,?,?,?)",
            (pin_id, role, content, now),
        )
        execute("UPDATE pins SET updated_at=? WHERE id=?", (now, pin_id))
        return msg_id


# ---------- 요약 노트 ----------

def add_note(doc_id: str, content: str, pin_count: int, q_count: int) -> int:
    return execute(
        "INSERT INTO notes(doc_id, content, pin_count, q_count, created_at) VALUES(?,?,?,?,?)",
        (doc_id, content, pin_count, q_count, time.time()),
    )


def list_notes(doc_id: str) -> list[dict]:
    """노트 목록 (최신순, 본문 제외)."""
    return query(
        "SELECT id, doc_id, pin_count, q_count, created_at FROM notes WHERE doc_id=? ORDER BY created_at DESC, id DESC",
        (doc_id,),
    )


def get_note(note_id: int) -> dict | None:
    return one("SELECT * FROM notes WHERE id=?", (note_id,))


def delete_note(note_id: int) -> None:
    execute("DELETE FROM notes WHERE id=?", (note_id,))


def answer_count(doc_id: str) -> int:
    row = one(
        "SELECT COUNT(*) AS n FROM messages m JOIN pins p ON p.id = m.pin_id WHERE p.doc_id=? AND m.role='assistant'",
        (doc_id,),
    )
    return (row or {}).get("n") or 0
