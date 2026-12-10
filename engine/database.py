import hashlib
import json
import math
import os
import sqlite3
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Set

SPEC_VERSION = "spec-v1.0.0"


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _configure_connection(conn: sqlite3.Connection) -> sqlite3.Connection:
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA busy_timeout = 5000;")
    return conn


def _ensure_workspace_exists(
    conn: sqlite3.Connection,
    workspace_id: str,
    root_path: Optional[str] = None,
) -> None:
    cursor = conn.cursor()
    cursor.execute("SELECT id FROM workspaces WHERE id = ?", (workspace_id,))
    if not cursor.fetchone():
        cursor.execute(
            "INSERT OR IGNORE INTO workspaces (id, root_path, state) VALUES (?, ?, ?)",
            (workspace_id, root_path or ".", "READY"),
        )


def _compute_file_sha256(file_path: str) -> Optional[str]:
    try:
        h = hashlib.sha256()
        with open(file_path, "rb") as f:
            for chunk in iter(lambda: f.read(65536), b""):
                h.update(chunk)
        return h.hexdigest()
    except OSError:
        return None


def init_db(db_path: str) -> None:
    """Initialize the SQLite database and create tables if they do not exist."""
    db_dir = os.path.dirname(db_path)
    if db_dir:
        os.makedirs(db_dir, exist_ok=True)

    conn = sqlite3.connect(db_path, timeout=10.0)
    _configure_connection(conn)
    cursor = conn.cursor()

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS workspaces (
        id TEXT PRIMARY KEY,
        root_path TEXT NOT NULL,
        state TEXT NOT NULL,
        last_indexed_at TEXT
    )
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS sessions (
        id TEXT PRIMARY KEY,
        workspace_id TEXT NOT NULL,
        created_at TEXT NOT NULL,
        FOREIGN KEY (workspace_id) REFERENCES workspaces(id) ON DELETE CASCADE
    )
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS messages (
        id TEXT PRIMARY KEY,
        session_id TEXT NOT NULL,
        role TEXT NOT NULL,
        content TEXT NOT NULL,
        file_references TEXT,
        created_at TEXT NOT NULL,
        FOREIGN KEY (session_id) REFERENCES sessions(id) ON DELETE CASCADE
    )
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS symbols (
        id TEXT PRIMARY KEY,
        workspace_id TEXT NOT NULL,
        file_path TEXT NOT NULL,
        kind TEXT NOT NULL,
        name TEXT NOT NULL,
        depends_on TEXT,
        FOREIGN KEY (workspace_id) REFERENCES workspaces(id) ON DELETE CASCADE
    )
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS schema_version (
        id INTEGER PRIMARY KEY CHECK (id = 1),
        spec_version TEXT NOT NULL,
        updated_at TEXT NOT NULL
    )
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS file_hashes (
        workspace_id TEXT NOT NULL,
        file_path TEXT NOT NULL,
        sha256 TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        PRIMARY KEY (workspace_id, file_path),
        FOREIGN KEY (workspace_id) REFERENCES workspaces(id) ON DELETE CASCADE
    )
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS project_memory (
        id TEXT PRIMARY KEY,
        workspace_id TEXT NOT NULL,
        key TEXT NOT NULL,
        category TEXT NOT NULL,
        value TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        UNIQUE(workspace_id, key),
        FOREIGN KEY (workspace_id) REFERENCES workspaces(id) ON DELETE CASCADE
    )
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS graph_layout (
        workspace_id TEXT NOT NULL,
        node_id TEXT NOT NULL,
        x REAL NOT NULL,
        y REAL NOT NULL,
        updated_at TEXT NOT NULL,
        PRIMARY KEY (workspace_id, node_id),
        FOREIGN KEY (workspace_id) REFERENCES workspaces(id) ON DELETE CASCADE
    )
    """)

    cursor.execute(
        "CREATE INDEX IF NOT EXISTS idx_symbols_ws_file ON symbols(workspace_id, file_path)"
    )
    cursor.execute(
        "CREATE INDEX IF NOT EXISTS idx_symbols_ws_name ON symbols(workspace_id, name)"
    )
    cursor.execute(
        "CREATE INDEX IF NOT EXISTS idx_messages_session ON messages(session_id, created_at)"
    )
    cursor.execute(
        "CREATE INDEX IF NOT EXISTS idx_graph_layout_ws ON graph_layout(workspace_id)"
    )

    cursor.execute(
        """
        INSERT OR IGNORE INTO schema_version (id, spec_version, updated_at)
        VALUES (1, ?, ?)
        """,
        (SPEC_VERSION, _utc_now_iso()),
    )

    conn.commit()
    conn.close()


def get_connection(db_path: str) -> sqlite3.Connection:
    """Get a WAL-configured SQLite connection with foreign keys and busy timeout."""
    conn = sqlite3.connect(db_path, timeout=10.0)
    return _configure_connection(conn)


def get_schema_version(conn: sqlite3.Connection) -> Optional[str]:
    """Return the persisted spec_version string from schema_version, or None if missing."""
    try:
        cursor = conn.cursor()
        cursor.execute("SELECT spec_version FROM schema_version WHERE id = 1")
        row = cursor.fetchone()
        return row["spec_version"] if row else None
    except sqlite3.OperationalError:
        return None


def save_workspace(
    conn: sqlite3.Connection,
    ws_id: str,
    root_path: str,
    state: str,
    last_indexed_at: Optional[str] = None,
) -> None:
    cursor = conn.cursor()
    cursor.execute(
        """
        INSERT INTO workspaces (id, root_path, state, last_indexed_at)
        VALUES (?, ?, ?, ?)
        ON CONFLICT(id) DO UPDATE SET
            state = excluded.state,
            last_indexed_at = COALESCE(excluded.last_indexed_at, workspaces.last_indexed_at)
        """,
        (ws_id, root_path, state, last_indexed_at),
    )
    conn.commit()


def get_workspace(conn: sqlite3.Connection, ws_id: str) -> Optional[Dict[str, Any]]:
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM workspaces WHERE id = ?", (ws_id,))
    row = cursor.fetchone()
    return dict(row) if row else None


def create_session(
    conn: sqlite3.Connection,
    session_id: str,
    workspace_id: str,
    created_at: str,
) -> None:
    _ensure_workspace_exists(conn, workspace_id)
    cursor = conn.cursor()
    cursor.execute(
        """
        INSERT INTO sessions (id, workspace_id, created_at)
        VALUES (?, ?, ?)
        ON CONFLICT(id) DO NOTHING
        """,
        (session_id, workspace_id, created_at),
    )
    conn.commit()


def save_message(
    conn: sqlite3.Connection,
    msg_id: str,
    session_id: str,
    role: str,
    content: str,
    created_at: str,
    file_references: Optional[List[str]] = None,
) -> None:
    cursor = conn.cursor()
    cursor.execute("SELECT id FROM sessions WHERE id = ?", (session_id,))
    if not cursor.fetchone():
        cursor.execute("SELECT id FROM workspaces LIMIT 1")
        ws_row = cursor.fetchone()
        ws_id = ws_row[0] if ws_row else "default"
        if not ws_row:
            cursor.execute(
                "INSERT OR IGNORE INTO workspaces (id, root_path, state) VALUES (?, ?, ?)",
                (ws_id, ".", "READY"),
            )
        cursor.execute(
            "INSERT OR IGNORE INTO sessions (id, workspace_id, created_at) VALUES (?, ?, ?)",
            (session_id, ws_id, created_at),
        )
    file_refs_str = json.dumps(file_references) if file_references else None
    cursor.execute(
        """
        INSERT INTO messages (id, session_id, role, content, file_references, created_at)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (msg_id, session_id, role, content, file_refs_str, created_at),
    )
    conn.commit()


def get_messages(conn: sqlite3.Connection, session_id: str) -> List[Dict[str, Any]]:
    cursor = conn.cursor()
    cursor.execute(
        "SELECT * FROM messages WHERE session_id = ? ORDER BY created_at ASC",
        (session_id,),
    )
    rows = cursor.fetchall()
    messages = []
    for r in rows:
        msg = dict(r)
        if msg["file_references"]:
            try:
                msg["file_references"] = json.loads(msg["file_references"])
            except Exception:
                msg["file_references"] = []
        else:
            msg["file_references"] = []
        msg["sessionId"] = msg["session_id"]
        msg["fileReferences"] = msg["file_references"]
        msg["createdAt"] = msg["created_at"]
        messages.append(msg)
    return messages


def clear_session_messages(conn: sqlite3.Connection, session_id: str) -> int:
    """Delete all messages for a session and return deleted count."""
    cursor = conn.cursor()
    cursor.execute("DELETE FROM messages WHERE session_id = ?", (session_id,))
    deleted = cursor.rowcount
    conn.commit()
    return deleted


def _insert_symbol_rows(
    cursor: sqlite3.Cursor,
    workspace_id: str,
    symbols: List[Dict[str, Any]],
    seen_ids: set,
) -> None:
    for s in symbols:
        sid = s["id"]
        if sid in seen_ids:
            continue
        seen_ids.add(sid)
        dep_list = s.get("depends_on")
        if dep_list is None:
            dep_list = s.get("dependsOn")
        depends_on_str = json.dumps(dep_list or [])
        fpath = (s.get("file_path") or s.get("filePath") or "").replace("\\", "/")
        cursor.execute(
            """
            INSERT OR REPLACE INTO symbols (id, workspace_id, file_path, kind, name, depends_on)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (sid, workspace_id, fpath, s["kind"], s["name"], depends_on_str),
        )


def save_symbols(
    conn: sqlite3.Connection,
    workspace_id: str,
    symbols: List[Dict[str, Any]],
    root_path: Optional[str] = None,
    file_hashes: Optional[Dict[str, str]] = None,
) -> None:
    """Batch save symbols for a full scan and update file_hashes cleanly."""
    _ensure_workspace_exists(conn, workspace_id, root_path)
    cursor = conn.cursor()
    cursor.execute("DELETE FROM symbols WHERE workspace_id = ?", (workspace_id,))

    seen_ids = set()
    _insert_symbol_rows(cursor, workspace_id, symbols, seen_ids)

    cursor.execute("DELETE FROM file_hashes WHERE workspace_id = ?", (workspace_id,))
    now = _utc_now_iso()

    resolved_hashes: Dict[str, str] = {}
    if file_hashes is not None:
        for fpath, sha in file_hashes.items():
            resolved_hashes[fpath.replace("\\", "/")] = sha
    elif root_path and os.path.isdir(root_path):
        seen_files = {
            (s.get("file_path") or s.get("filePath") or "").replace("\\", "/")
            for s in symbols
        }
        for fpath in seen_files:
            if not fpath:
                continue
            abs_file = os.path.join(root_path, fpath)
            if os.path.isfile(abs_file):
                sha = _compute_file_sha256(abs_file)
                if sha:
                    resolved_hashes[fpath] = sha

    for fpath, sha in resolved_hashes.items():
        cursor.execute(
            """
            INSERT INTO file_hashes (workspace_id, file_path, sha256, updated_at)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(workspace_id, file_path) DO UPDATE SET
                sha256 = excluded.sha256,
                updated_at = excluded.updated_at
            """,
            (workspace_id, fpath, sha, now),
        )

    # Preserve saved (x, y) coordinates for surviving files/symbols; prune deleted ones only.
    _ensure_graph_layout_table(cursor)
    valid_files: Set[str] = set(resolved_hashes.keys()) | {
        (s.get("file_path") or s.get("filePath") or "").replace("\\", "/")
        for s in symbols
        if (s.get("file_path") or s.get("filePath"))
    }
    valid_node_ids: Set[str] = set(seen_ids) | {f"file::{fp}" for fp in valid_files if fp}
    cursor.execute(
        "SELECT node_id FROM graph_layout WHERE workspace_id = ?",
        (workspace_id,),
    )
    stale_ids = [r["node_id"] for r in cursor.fetchall() if r["node_id"] not in valid_node_ids]
    for stale_id in stale_ids:
        cursor.execute(
            "DELETE FROM graph_layout WHERE workspace_id = ? AND node_id = ?",
            (workspace_id, stale_id),
        )

    conn.commit()


def get_file_hashes(conn: sqlite3.Connection, workspace_id: str) -> Dict[str, str]:
    """Return {file_path: sha256} for all persisted file hashes in a workspace."""
    cursor = conn.cursor()
    cursor.execute(
        "SELECT file_path, sha256 FROM file_hashes WHERE workspace_id = ?",
        (workspace_id,),
    )
    return {row["file_path"]: row["sha256"] for row in cursor.fetchall()}


def save_symbols_incremental(
    conn: sqlite3.Connection,
    workspace_id: str,
    changed_symbols_by_file: Dict[str, List[Dict[str, Any]]],
    removed_files: List[str],
    updated_hashes: Dict[str, str],
    root_path: Optional[str] = None,
) -> None:
    """Incrementally persist symbols only for changed/removed files without wiping untouched symbols."""
    _ensure_workspace_exists(conn, workspace_id, root_path)
    cursor = conn.cursor()
    now = _utc_now_iso()

    normalized_removed = [f.replace("\\", "/") for f in (removed_files or [])]
    normalized_changed: Dict[str, List[Dict[str, Any]]] = {
        k.replace("\\", "/"): v for k, v in (changed_symbols_by_file or {}).items()
    }

    target_files = set(normalized_removed) | set(normalized_changed.keys())
    for fpath in target_files:
        cursor.execute(
            "DELETE FROM symbols WHERE workspace_id = ? AND file_path = ?",
            (workspace_id, fpath),
        )

    _ensure_graph_layout_table(cursor)
    for fpath in normalized_removed:
        cursor.execute(
            "DELETE FROM file_hashes WHERE workspace_id = ? AND file_path = ?",
            (workspace_id, fpath),
        )
        prefix = f"{fpath}::"
        cursor.execute(
            "DELETE FROM graph_layout WHERE workspace_id = ? AND (node_id = ? OR substr(node_id, 1, ?) = ?)",
            (workspace_id, f"file::{fpath}", len(prefix), prefix),
        )

    seen_ids = set()
    for sym_list in normalized_changed.values():
        _insert_symbol_rows(cursor, workspace_id, sym_list, seen_ids)

    # Prune layout entries for symbols removed inside modified files while preserving file::<fpath> and surviving symbols.
    for fpath, sym_list in normalized_changed.items():
        prefix = f"{fpath}::"
        surviving_sym_ids = {s["id"] for s in sym_list if s.get("id")}
        cursor.execute(
            "SELECT node_id FROM graph_layout WHERE workspace_id = ? AND substr(node_id, 1, ?) = ?",
            (workspace_id, len(prefix), prefix),
        )
        for row in cursor.fetchall():
            nid = row["node_id"]
            if nid not in surviving_sym_ids:
                cursor.execute(
                    "DELETE FROM graph_layout WHERE workspace_id = ? AND node_id = ?",
                    (workspace_id, nid),
                )

    for fpath, sha in (updated_hashes or {}).items():
        norm_path = fpath.replace("\\", "/")
        cursor.execute(
            """
            INSERT INTO file_hashes (workspace_id, file_path, sha256, updated_at)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(workspace_id, file_path) DO UPDATE SET
                sha256 = excluded.sha256,
                updated_at = excluded.updated_at
            """,
            (workspace_id, norm_path, sha, now),
        )

    conn.commit()


def get_symbols(
    conn: sqlite3.Connection,
    workspace_id: str,
    kind: Optional[str] = None,
    query: Optional[str] = None,
) -> List[Dict[str, Any]]:
    cursor = conn.cursor()
    sql = "SELECT * FROM symbols WHERE workspace_id = ?"
    params: List[Any] = [workspace_id]
    if kind:
        sql += " AND LOWER(kind) = ?"
        params.append(kind.lower())
    if query:
        sql += " AND (name LIKE ? OR file_path LIKE ?)"
        params.append(f"%{query}%")
        params.append(f"%{query}%")
    sql += " ORDER BY file_path ASC, name ASC"
    cursor.execute(sql, params)
    rows = cursor.fetchall()
    symbols = []
    for r in rows:
        sym = dict(r)
        if sym["depends_on"]:
            try:
                sym["depends_on"] = json.loads(sym["depends_on"])
            except Exception:
                sym["depends_on"] = []
        else:
            sym["depends_on"] = []
        sym["workspaceId"] = sym["workspace_id"]
        sym["filePath"] = sym["file_path"]
        sym["dependsOn"] = sym["depends_on"]
        symbols.append(sym)
    return symbols


def upsert_project_memory(
    conn: sqlite3.Connection,
    workspace_id: str,
    key: str,
    category: str,
    value: str,
) -> Dict[str, Any]:
    """Insert or update a workspace-scoped project_memory entry."""
    clean_key = (key or "").strip()
    if not clean_key:
        raise ValueError("Project memory key cannot be empty.")
    clean_category = (category or "general").strip() or "general"
    clean_value = "" if value is None else str(value)

    _ensure_workspace_exists(conn, workspace_id)
    now = _utc_now_iso()
    mem_id = str(uuid.uuid4())
    cursor = conn.cursor()
    cursor.execute(
        """
        INSERT INTO project_memory (id, workspace_id, key, category, value, updated_at)
        VALUES (?, ?, ?, ?, ?, ?)
        ON CONFLICT(workspace_id, key) DO UPDATE SET
            category = excluded.category,
            value = excluded.value,
            updated_at = excluded.updated_at
        """,
        (mem_id, workspace_id, clean_key, clean_category, clean_value, now),
    )
    conn.commit()

    cursor.execute(
        "SELECT * FROM project_memory WHERE workspace_id = ? AND key = ?",
        (workspace_id, clean_key),
    )
    row = cursor.fetchone()
    item = dict(row)
    item["workspaceId"] = item["workspace_id"]
    item["updatedAt"] = item["updated_at"]
    return item


def get_project_memory(
    conn: sqlite3.Connection,
    workspace_id: str,
    limit: int = 20,
) -> List[Dict[str, Any]]:
    """Fetch recent project_memory entries for a workspace."""
    safe_limit = max(1, int(limit))
    cursor = conn.cursor()
    cursor.execute(
        """
        SELECT * FROM project_memory
        WHERE workspace_id = ?
        ORDER BY updated_at DESC, rowid DESC
        LIMIT ?
        """,
        (workspace_id, safe_limit),
    )
    items = []
    for row in cursor.fetchall():
        item = dict(row)
        item["workspaceId"] = item["workspace_id"]
        item["updatedAt"] = item["updated_at"]
        items.append(item)
    return items


def _ensure_graph_layout_table(cursor: sqlite3.Cursor) -> None:
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS graph_layout (
        workspace_id TEXT NOT NULL,
        node_id TEXT NOT NULL,
        x REAL NOT NULL,
        y REAL NOT NULL,
        updated_at TEXT NOT NULL,
        PRIMARY KEY (workspace_id, node_id),
        FOREIGN KEY (workspace_id) REFERENCES workspaces(id) ON DELETE CASCADE
    )
    """)


def get_graph_layout(
    conn: sqlite3.Connection,
    workspace_id: str,
) -> Dict[str, Dict[str, float]]:
    """Return persisted {node_id: {'x': float, 'y': float}} coordinates for a workspace."""
    cursor = conn.cursor()
    _ensure_graph_layout_table(cursor)
    cursor.execute(
        "SELECT node_id, x, y FROM graph_layout WHERE workspace_id = ?",
        (workspace_id,),
    )
    positions: Dict[str, Dict[str, float]] = {}
    for row in cursor.fetchall():
        x_val = float(row["x"])
        y_val = float(row["y"])
        if math.isfinite(x_val) and math.isfinite(y_val):
            positions[row["node_id"]] = {"x": x_val, "y": y_val}
    return positions


def save_graph_layout(
    conn: sqlite3.Connection,
    workspace_id: str,
    positions: List[Dict[str, Any]],
) -> int:
    """Upsert persisted (x, y) coordinates for graph nodes so incremental updates warm-start cleanly."""
    _ensure_workspace_exists(conn, workspace_id)
    cursor = conn.cursor()
    _ensure_graph_layout_table(cursor)
    now = _utc_now_iso()
    saved = 0
    for item in positions or []:
        node_id = str(item.get("id") or "").strip()
        if not node_id:
            continue
        try:
            x_val = float(item["x"])
            y_val = float(item["y"])
        except (KeyError, TypeError, ValueError):
            raise ValueError(f"Invalid coordinates for node '{node_id}'.")
        if not (math.isfinite(x_val) and math.isfinite(y_val)):
            raise ValueError(f"Non-finite coordinates for node '{node_id}'.")
        cursor.execute(
            """
            INSERT INTO graph_layout (workspace_id, node_id, x, y, updated_at)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(workspace_id, node_id) DO UPDATE SET
                x = excluded.x,
                y = excluded.y,
                updated_at = excluded.updated_at
            """,
            (workspace_id, node_id, x_val, y_val, now),
        )
        saved += 1
    conn.commit()
    return saved
