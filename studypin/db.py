"""SQLite 저장소: 문서 진도, 핀, 대화, 요약 노트.

기기 간 동기화를 위해 핀, 대화, 노트에는 전역 id(uid)가 있고,
로컬에서 바뀐 행에는 이 기기의 변경 카운터(rev)를 새로 매겨요.
"""
from __future__ import annotations

import logging
import sqlite3
import threading
import time
import uuid
from contextlib import contextmanager
from pathlib import Path

log = logging.getLogger("studypin.db")

_conn: sqlite3.Connection | None = None
_lock = threading.RLock()
_device_id = ""

SCHEMA_VERSION = 4
MEMO_MAX = 20000  # 메모 하나의 최대 글자 수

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
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS sync_peers (
    peer_id     TEXT PRIMARY KEY,   -- 상대 기기 device_id
    name        TEXT,               -- 예: "맥미니"
    recv_rev    INTEGER DEFAULT 0,  -- 상대의 rev 중 어디까지 받았는지
    sent_rev    INTEGER DEFAULT 0,  -- 내 rev 중 어디까지 상대가 받았는지
    last_sync   REAL,
    last_error  TEXT
);
CREATE TABLE IF NOT EXISTS sync_pending (  -- 핀이 아직 없어서 보류한 메시지
    uid   TEXT PRIMARY KEY,
    data  TEXT NOT NULL,
    added REAL
);
"""

# v3부터 추가한 칸: (표, 칸, 정의)
_V3_COLUMNS = [
    ("pins", "uid", "TEXT"),
    ("pins", "rev", "INTEGER DEFAULT 0"),
    ("pins", "deleted", "INTEGER DEFAULT 0"),
    ("pins", "origin", "TEXT"),
    ("messages", "uid", "TEXT"),
    ("messages", "pin_uid", "TEXT"),
    ("messages", "rev", "INTEGER DEFAULT 0"),
    ("messages", "origin", "TEXT"),
    ("notes", "uid", "TEXT"),
    ("notes", "rev", "INTEGER DEFAULT 0"),
    ("notes", "deleted", "INTEGER DEFAULT 0"),
    ("notes", "updated_at", "REAL"),
    ("notes", "origin", "TEXT"),
    ("documents", "progress_updated_at", "REAL"),
    ("documents", "rev", "INTEGER DEFAULT 0"),
    # 0.3.2: 어떤 AI가 답했는지, Claude 검토 결과, 확인이 필요한 핀(빨간 핀)
    ("messages", "ai", "TEXT"),          # 예: "local:gemma-4-e4b", "claude_code:claude-opus-5-5"
    ("messages", "kind", "TEXT"),        # NULL = 보통 메시지, "review" = Claude 검토 결과
    ("messages", "verdict", "TEXT"),     # 검토 결과: "ok" | "bad"
    ("messages", "review_of", "TEXT"),   # 검토한 답의 uid
    ("pins", "flag", "INTEGER DEFAULT 0"),  # 1 = 검토에서 이상한 답이 나와서 확인이 필요해요
    # 0.4.0: 질문 수준에 따라 모델 고르기 (messages.kind 에 "deeper" = [더 깊게] 요청이 추가됐어요)
    ("messages", "model", "TEXT"),        # 실제로 답한 모델 이름
    ("messages", "tier", "TEXT"),         # "light" | "normal" | "deep"
    ("messages", "tier_reason", "TEXT"),  # 그 단계를 고른 이유 (화면 표시용)
    ("pins", "deep_sticky", "INTEGER DEFAULT 0"),  # 1 = [더 깊게]를 쓴 핀. 해결로 표시하면 0
    # 0.5.0 (v4): 메모 핀
    ("pins", "kind", "TEXT DEFAULT 'question'"),  # "question" | "memo". 만들 때 정해지고 바뀌지 않아요
    ("pins", "memo", "TEXT DEFAULT ''"),          # 메모 내용 (질문 핀은 빈 글)
    ("notes", "memo_count", "INTEGER DEFAULT 0"),  # 요약 노트에 반영한 메모 수
]

_V3_INDEXES = """
CREATE UNIQUE INDEX IF NOT EXISTS idx_pins_uid ON pins(uid);
CREATE UNIQUE INDEX IF NOT EXISTS idx_messages_uid ON messages(uid);
CREATE UNIQUE INDEX IF NOT EXISTS idx_notes_uid ON notes(uid);
CREATE INDEX IF NOT EXISTS idx_pins_rev ON pins(rev);
CREATE INDEX IF NOT EXISTS idx_messages_rev ON messages(rev);
CREATE INDEX IF NOT EXISTS idx_notes_rev ON notes(rev);
CREATE INDEX IF NOT EXISTS idx_documents_rev ON documents(rev);
CREATE INDEX IF NOT EXISTS idx_messages_review ON messages(review_of);
"""


def new_uid() -> str:
    return uuid.uuid4().hex


def init(path) -> None:
    global _conn
    with _lock:
        if _conn is not None:
            close()
        _conn = sqlite3.connect(str(path), check_same_thread=False, isolation_level=None, timeout=10)
        _conn.row_factory = sqlite3.Row
        _conn.execute("PRAGMA foreign_keys=ON")
        try:
            _conn.execute("PRAGMA journal_mode=WAL")
        except sqlite3.DatabaseError:
            pass
        _conn.executescript(SCHEMA)
        _migrate(Path(path))


def close() -> None:
    """DB를 닫아요. 닫기 전에 WAL 내용을 DB 파일에 합쳐 둬요."""
    global _conn
    with _lock:
        if _conn is None:
            return
        try:
            _conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        except sqlite3.DatabaseError:
            pass
        _conn.close()
        _conn = None


@contextmanager
def transaction():
    """여러 쓰기를 한 번에 반영해요. 중간에 오류가 나면 모두 되돌려요."""
    with _lock:
        if _conn.in_transaction:  # 이미 트랜잭션 안이면 그대로 써요
            yield
            return
        _conn.execute("BEGIN IMMEDIATE")
        try:
            yield
        except BaseException:
            _conn.execute("ROLLBACK")
            raise
        _conn.execute("COMMIT")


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


# ---------- meta, 변경 카운터 ----------

def get_meta(key: str, default: str | None = None) -> str | None:
    row = one("SELECT value FROM meta WHERE key=?", (key,))
    return row["value"] if row else default


def set_meta(key: str, value) -> None:
    execute("INSERT OR REPLACE INTO meta(key, value) VALUES(?,?)", (key, str(value)))


def device_id() -> str:
    return _device_id


def current_rev() -> int:
    return int(get_meta("rev", "0") or 0)


def next_rev() -> int:
    """이 기기의 변경 카운터를 1 올리고 그 값을 돌려줘요."""
    with _lock:
        execute("UPDATE meta SET value = CAST(value AS INTEGER) + 1 WHERE key='rev'")
        return current_rev()


def data_version() -> int:
    """다른 기기에서 받은 변경이 반영될 때마다 올라가요. 화면이 새로 고칠지 판단할 때 써요."""
    return int(get_meta("data_version", "0") or 0)


def bump_data_version() -> None:
    with _lock:
        set_meta("data_version", data_version() + 1)


# ---------- 마이그레이션 ----------

def _columns(table: str) -> set[str]:
    return {r["name"] for r in query(f"PRAGMA table_info({table})")}


def _backup_before(path: Path, version: int) -> None:
    """버전을 올리기 전에, 데이터가 있으면 DB를 studypin.pre-v<버전>.db 로 한 번 백업해요."""
    has_data = one("SELECT (SELECT COUNT(*) FROM pins) + (SELECT COUNT(*) FROM documents) "
                   "+ (SELECT COUNT(*) FROM notes) AS n")["n"]
    backup = path.with_name(f"{path.stem}.pre-v{version}.db")
    if not has_data or backup.exists():
        return
    dst = sqlite3.connect(str(backup))
    try:
        _conn.backup(dst)
    finally:
        dst.close()
    log.info("v%s 마이그레이션 전에 DB를 백업했어요: %s", version, backup)


def _migrate(path: Path) -> None:
    global _device_id
    with _lock:
        version = int(get_meta("schema_version", "0") or 0)
        if version < 3:
            _backup_before(path, 3)
        elif version < 4:
            _backup_before(path, 4)
        for table, col, decl in _V3_COLUMNS:
            if col not in _columns(table):
                execute(f"ALTER TABLE {table} ADD COLUMN {col} {decl}")
        _conn.executescript(_V3_INDEXES)

        _device_id = get_meta("device_id") or ""
        if not _device_id:
            _device_id = new_uid()
            set_meta("device_id", _device_id)
        if get_meta("rev") is None:
            set_meta("rev", 0)
        if get_meta("data_version") is None:
            set_meta("data_version", 0)

        if version < 3:
            with transaction():
                for table in ("pins", "messages", "notes"):
                    for r in query(f"SELECT id FROM {table} WHERE uid IS NULL ORDER BY id"):
                        execute(f"UPDATE {table} SET uid=?, origin=? WHERE id=?", (new_uid(), _device_id, r["id"]))
                execute("UPDATE messages SET pin_uid = (SELECT uid FROM pins WHERE pins.id = messages.pin_id) "
                        "WHERE pin_uid IS NULL")
                execute("UPDATE notes SET updated_at = created_at WHERE updated_at IS NULL")
                execute("UPDATE documents SET progress_updated_at = COALESCE(opened_at, created_at) "
                        "WHERE progress_updated_at IS NULL")
                for table in ("documents", "pins", "messages", "notes"):
                    for r in query(f"SELECT rowid AS k FROM {table} ORDER BY rowid"):
                        execute(f"UPDATE {table} SET rev=? WHERE rowid=?", (next_rev(), r["k"]))
                set_meta("schema_version", SCHEMA_VERSION)
            log.info("DB를 v%s로 옮겼어요 (device_id=%s, rev=%s)", SCHEMA_VERSION, _device_id, current_rev())
        elif version < 4:
            with transaction():
                # 0.4.x 일 때 받은 핀에는 메모 내용이 빠져 있을 수 있어요. 상대의 기록을 처음부터 다시 받아 채워요
                execute("UPDATE sync_peers SET recv_rev=0")
                set_meta("schema_version", SCHEMA_VERSION)
            log.info("DB를 v%s로 옮겼어요", SCHEMA_VERSION)


# ---------- 문서 ----------

def get_document(doc_id: str) -> dict | None:
    return one("SELECT * FROM documents WHERE id=?", (doc_id,))


def upsert_document(doc_id: str, path: str, title: str, page_count: int | None) -> dict:
    with _lock:
        row = get_document(doc_id)
        now = time.time()
        if row is None:
            execute(
                "INSERT INTO documents(id, path, title, page_count, created_at, progress_updated_at, rev) "
                "VALUES(?,?,?,?,?,?,?)",
                (doc_id, path, title, page_count or 0, now, now, next_rev()),
            )
        else:
            if row["path"] != path or row["title"] != title or (page_count and row["page_count"] != page_count):
                execute(
                    "UPDATE documents SET path=?, title=?, page_count=? WHERE id=?",
                    (path, title, page_count or row["page_count"], doc_id),
                )
        return get_document(doc_id)


def set_progress(doc_id: str, page: int) -> None:
    with _lock:
        now = time.time()
        execute(
            "UPDATE documents SET last_page=?, max_page=MAX(COALESCE(max_page,0), ?), opened_at=?, "
            "progress_updated_at=?, rev=? WHERE id=?",
            (page, page, now, now, next_rev(), doc_id),
        )


def touch_opened(doc_id: str) -> None:
    execute("UPDATE documents SET opened_at=? WHERE id=?", (time.time(), doc_id))


def pin_stats() -> dict[str, dict]:
    """문서별 질문 핀 개수 (메모 핀은 세지 않아요)."""
    rows = query(
        "SELECT doc_id, COUNT(*) AS total, SUM(CASE WHEN status='open' THEN 1 ELSE 0 END) AS open "
        "FROM pins WHERE deleted=0 AND kind='question' GROUP BY doc_id"
    )
    return {r["doc_id"]: r for r in rows}


# ---------- 핀 ----------

# 아직 Claude가 검토하지 않은 로컬 AI 답 (m = messages 별칭)
UNREVIEWED_SQL = (
    "m.role = 'assistant' AND m.kind IS NULL AND m.ai LIKE 'local:%' "
    "AND NOT EXISTS (SELECT 1 FROM messages r WHERE r.review_of = m.uid)"
)


def list_pins(doc_id: str) -> list[dict]:
    return query(
        """
        SELECT p.*,
               (SELECT COUNT(*) FROM messages m WHERE m.pin_id = p.id) AS msg_count,
               (SELECT COUNT(*) FROM messages m WHERE m.pin_id = p.id AND m.role = 'user'
                AND COALESCE(m.kind, '') != 'deeper') AS q_count,
               (SELECT role FROM messages m WHERE m.pin_id = p.id
                ORDER BY m.created_at DESC, m.id DESC LIMIT 1) AS last_role,
               (SELECT COUNT(*) FROM messages m WHERE m.pin_id = p.id AND m.role = 'assistant'
                AND m.kind IS NULL) AS answer_count,
               (SELECT COUNT(*) FROM messages m WHERE m.pin_id = p.id AND """ + UNREVIEWED_SQL + """) AS unreviewed
        FROM pins p WHERE p.doc_id = ? AND p.deleted = 0 ORDER BY p.page, p.num
        """,
        (doc_id,),
    )


def get_pin(pin_id: int) -> dict | None:
    """핀 하나 (삭제 표시된 핀도 돌려줘요. 화면용 조회에서는 deleted를 확인하세요)."""
    return one("SELECT * FROM pins WHERE id=?", (pin_id,))


def get_pin_by_uid(uid: str) -> dict | None:
    return one("SELECT * FROM pins WHERE uid=?", (uid,))


def create_pin(doc_id: str, page: int, x: float, y: float, title: str) -> dict:
    with _lock:
        row = one("SELECT COALESCE(MAX(num), 0) + 1 AS n FROM pins WHERE doc_id=?", (doc_id,))
        now = time.time()
        pin_id = execute(
            "INSERT INTO pins(doc_id, num, page, x, y, status, title, created_at, updated_at, uid, rev, deleted, origin) "
            "VALUES(?,?,?,?,?, 'open', ?, ?, ?, ?, ?, 0, ?)",
            (doc_id, row["n"], page, x, y, title, now, now, new_uid(), next_rev(), _device_id),
        )
        return get_pin(pin_id)


def memo_title(memo: str) -> str:
    """메모 핀의 제목: 메모 첫 줄의 앞 80자."""
    lines = (memo or "").strip().splitlines()
    return " ".join(lines[0].split())[:80] if lines else "메모"


def create_memo_pin(doc_id: str, page: int, x: float, y: float, memo: str) -> dict:
    with transaction():
        pin = create_pin(doc_id, page, x, y, memo_title(memo))
        execute("UPDATE pins SET kind='memo', memo=? WHERE id=?", (memo, pin["id"]))
        return get_pin(pin["id"])


def set_memo(pin_id: int, memo: str) -> dict:
    with _lock:
        pin = get_pin(pin_id)
        if not pin or pin["kind"] != "memo":
            raise ValueError("메모 핀이 아니에요")
        execute("UPDATE pins SET memo=?, title=?, updated_at=?, rev=?, origin=? WHERE id=?",
                (memo, memo_title(memo), time.time(), next_rev(), _device_id, pin_id))
        return get_pin(pin_id)


def set_pin_flag(pin_id: int, flag: int) -> None:
    with _lock:
        execute("UPDATE pins SET flag=?, updated_at=?, rev=?, origin=? WHERE id=?",
                (1 if flag else 0, time.time(), next_rev(), _device_id, pin_id))


def set_pin_status(pin_id: int, status: str) -> None:
    """상태를 바꿔요. 해결로 표시하면 '이 핀은 깊게 답하기'도 풀려요."""
    with _lock:
        execute("UPDATE pins SET status=?, deep_sticky = CASE WHEN ? = 'resolved' THEN 0 ELSE deep_sticky END, "
                "updated_at=?, rev=?, origin=? WHERE id=?",
                (status, status, time.time(), next_rev(), _device_id, pin_id))


def set_deep_sticky(pin_id: int, on: int) -> None:
    with _lock:
        execute("UPDATE pins SET deep_sticky=?, updated_at=?, rev=?, origin=? WHERE id=?",
                (1 if on else 0, time.time(), next_rev(), _device_id, pin_id))


def delete_pin(pin_id: int) -> None:
    """소프트 삭제: 다른 기기에도 삭제가 전달되도록 표시만 해요. 대화는 함께 숨겨져요."""
    with _lock:
        execute(
            "UPDATE pins SET deleted=1, updated_at=?, rev=?, origin=?, session_id=NULL, session_backend=NULL, "
            "session_msgs=0 WHERE id=?",
            (time.time(), next_rev(), _device_id, pin_id),
        )


def set_session(pin_id: int, session_id: str, backend: str, msgs: int) -> None:
    execute(
        "UPDATE pins SET session_id=?, session_backend=?, session_msgs=? WHERE id=?",
        (session_id, backend, msgs, pin_id),
    )


def clear_session(pin_id: int) -> None:
    execute("UPDATE pins SET session_id=NULL, session_backend=NULL, session_msgs=0 WHERE id=?", (pin_id,))


# ---------- 메시지 ----------

def list_messages(pin_id: int) -> list[dict]:
    # 다른 기기에서 받은 메시지는 id가 나중에 매겨지니까 만든 시각 순으로 정렬해요
    return query("SELECT * FROM messages WHERE pin_id=? ORDER BY created_at, id", (pin_id,))


def add_message(pin_id: int, role: str, content: str, ai: str | None = None, kind: str | None = None,
                verdict: str | None = None, review_of: str | None = None, model: str | None = None,
                tier: str | None = None, tier_reason: str | None = None) -> int:
    with _lock:
        now = time.time()
        pin = get_pin(pin_id)
        msg_id = execute(
            "INSERT INTO messages(pin_id, role, content, created_at, uid, pin_uid, rev, origin, ai, kind, verdict, "
            "review_of, model, tier, tier_reason) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (pin_id, role, content, now, new_uid(), pin["uid"] if pin else None, next_rev(), _device_id,
             ai, kind, verdict, review_of, model, tier, tier_reason),
        )
        # 핀의 updated_at이 바뀌면 다른 기기와 비교(LWW)할 수 있게 핀도 변경으로 표시해요
        execute("UPDATE pins SET updated_at=?, rev=?, origin=? WHERE id=?", (now, next_rev(), _device_id, pin_id))
        return msg_id


def tier_usage(since: float) -> dict[str, int]:
    """since 이후에 받은 답변 수를 단계별로 세요 (설정 화면의 사용량 요약)."""
    rows = query(
        "SELECT tier, COUNT(*) AS n FROM messages WHERE role='assistant' AND kind IS NULL AND tier IS NOT NULL "
        "AND created_at >= ? GROUP BY tier",
        (since,),
    )
    return {r["tier"]: r["n"] for r in rows}


# ---------- 요약 노트 ----------

def add_note(doc_id: str, content: str, pin_count: int, q_count: int, memo_count: int = 0) -> int:
    with _lock:
        now = time.time()
        return execute(
            "INSERT INTO notes(doc_id, content, pin_count, q_count, memo_count, created_at, updated_at, uid, rev, "
            "deleted, origin) VALUES(?,?,?,?,?,?,?,?,?,0,?)",
            (doc_id, content, pin_count, q_count, memo_count, now, now, new_uid(), next_rev(), _device_id),
        )


def list_notes(doc_id: str) -> list[dict]:
    """노트 목록 (최신순, 본문 제외)."""
    return query(
        "SELECT id, doc_id, pin_count, q_count, memo_count, created_at FROM notes WHERE doc_id=? AND deleted=0 "
        "ORDER BY created_at DESC, id DESC",
        (doc_id,),
    )


def get_note(note_id: int) -> dict | None:
    return one("SELECT * FROM notes WHERE id=? AND deleted=0", (note_id,))


def delete_note(note_id: int) -> None:
    with _lock:
        execute("UPDATE notes SET deleted=1, updated_at=?, rev=?, origin=? WHERE id=?",
                (time.time(), next_rev(), _device_id, note_id))


def answer_count(doc_id: str) -> int:
    row = one(
        "SELECT COUNT(*) AS n FROM messages m JOIN pins p ON p.id = m.pin_id "
        "WHERE p.doc_id=? AND p.deleted=0 AND m.role='assistant' AND m.kind IS NULL",
        (doc_id,),
    )
    return (row or {}).get("n") or 0


# ---------- 동기화 상대 ----------

def get_peer(peer_id: str) -> dict | None:
    return one("SELECT * FROM sync_peers WHERE peer_id=?", (peer_id,))


def list_peers() -> list[dict]:
    return query("SELECT * FROM sync_peers ORDER BY last_sync DESC")


def save_peer(peer_id: str, **fields) -> None:
    with _lock:
        if not get_peer(peer_id):
            execute("INSERT INTO sync_peers(peer_id) VALUES(?)", (peer_id,))
        for key, value in fields.items():
            if key in ("name", "recv_rev", "sent_rev", "last_sync", "last_error"):
                execute(f"UPDATE sync_peers SET {key}=? WHERE peer_id=?", (value, peer_id))


def clear_peers() -> None:
    execute("DELETE FROM sync_peers")
