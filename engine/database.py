import hashlib
import json
import math
import os
import sqlite3
import threading
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Set

SPEC_VERSION = "spec-v1.0.0"
_audit_lock = threading.RLock()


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

    _ensure_v2_v3_tables(cursor)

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
    try:
        return _configure_connection(conn)
    except Exception:
        conn.close()
        raise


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


def _ensure_v2_v3_tables(cursor: sqlite3.Cursor) -> None:
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS plugins (
        id TEXT NOT NULL,
        workspace_id TEXT NOT NULL,
        name TEXT NOT NULL,
        version TEXT NOT NULL,
        manifest_json TEXT NOT NULL,
        enabled INTEGER NOT NULL DEFAULT 1,
        updated_at TEXT NOT NULL,
        PRIMARY KEY (workspace_id, id),
        FOREIGN KEY (workspace_id) REFERENCES workspaces(id) ON DELETE CASCADE
    )
    """)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS governance_policies (
        workspace_id TEXT PRIMARY KEY,
        active_role TEXT NOT NULL DEFAULT 'admin',
        active_actor TEXT NOT NULL DEFAULT 'local-owner',
        protected_globs TEXT NOT NULL DEFAULT '[]',
        require_review INTEGER NOT NULL DEFAULT 1,
        sso_issuer TEXT,
        sso_audience TEXT,
        updated_at TEXT NOT NULL,
        FOREIGN KEY (workspace_id) REFERENCES workspaces(id) ON DELETE CASCADE
    )
    """)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS audit_logs (
        seq INTEGER PRIMARY KEY AUTOINCREMENT,
        id TEXT NOT NULL UNIQUE,
        workspace_id TEXT NOT NULL,
        actor TEXT NOT NULL,
        role TEXT NOT NULL,
        action TEXT NOT NULL,
        target TEXT NOT NULL,
        detail TEXT NOT NULL,
        prev_hash TEXT NOT NULL,
        entry_hash TEXT NOT NULL,
        created_at TEXT NOT NULL,
        FOREIGN KEY (workspace_id) REFERENCES workspaces(id) ON DELETE CASCADE
    )
    """)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS collab_annotations (
        id TEXT PRIMARY KEY,
        workspace_id TEXT NOT NULL,
        author TEXT NOT NULL,
        target_path TEXT NOT NULL,
        line INTEGER,
        preview_id TEXT,
        content TEXT NOT NULL,
        resolved INTEGER NOT NULL DEFAULT 0,
        created_at TEXT NOT NULL,
        FOREIGN KEY (workspace_id) REFERENCES workspaces(id) ON DELETE CASCADE
    )
    """)
    cursor.execute(
        "CREATE INDEX IF NOT EXISTS idx_audit_logs_ws_seq ON audit_logs(workspace_id, seq)"
    )
    cursor.execute(
        "CREATE INDEX IF NOT EXISTS idx_collab_ann_ws ON collab_annotations(workspace_id, created_at)"
    )


def upsert_plugin(
    conn: sqlite3.Connection,
    workspace_id: str,
    plugin_id: str,
    name: str,
    version: str,
    manifest: Dict[str, Any],
    enabled: bool = True,
) -> Dict[str, Any]:
    _ensure_workspace_exists(conn, workspace_id)
    cursor = conn.cursor()
    _ensure_v2_v3_tables(cursor)
    now = _utc_now_iso()
    manifest_str = json.dumps(manifest, sort_keys=True)
    cursor.execute(
        """
        INSERT INTO plugins (id, workspace_id, name, version, manifest_json, enabled, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(workspace_id, id) DO UPDATE SET
            name = excluded.name,
            version = excluded.version,
            manifest_json = excluded.manifest_json,
            enabled = excluded.enabled,
            updated_at = excluded.updated_at
        """,
        (plugin_id, workspace_id, name, version, manifest_str, 1 if enabled else 0, now),
    )
    conn.commit()
    return {
        "id": plugin_id,
        "workspaceId": workspace_id,
        "name": name,
        "version": version,
        "manifest": manifest,
        "enabled": bool(enabled),
        "updatedAt": now,
    }


def list_plugins(conn: sqlite3.Connection, workspace_id: str) -> List[Dict[str, Any]]:
    cursor = conn.cursor()
    _ensure_v2_v3_tables(cursor)
    cursor.execute(
        "SELECT * FROM plugins WHERE workspace_id = ? ORDER BY name ASC, id ASC",
        (workspace_id,),
    )
    items: List[Dict[str, Any]] = []
    for row in cursor.fetchall():
        try:
            manifest = json.loads(row["manifest_json"])
        except Exception:
            manifest = {}
        items.append(
            {
                "id": row["id"],
                "workspaceId": row["workspace_id"],
                "name": row["name"],
                "version": row["version"],
                "manifest": manifest,
                "enabled": bool(row["enabled"]),
                "updatedAt": row["updated_at"],
            }
        )
    return items


def delete_plugin(conn: sqlite3.Connection, workspace_id: str, plugin_id: str) -> bool:
    cursor = conn.cursor()
    _ensure_v2_v3_tables(cursor)
    cursor.execute(
        "DELETE FROM plugins WHERE workspace_id = ? AND id = ?",
        (workspace_id, plugin_id),
    )
    deleted = cursor.rowcount > 0
    conn.commit()
    return deleted


def get_governance_policy(conn: sqlite3.Connection, workspace_id: str) -> Dict[str, Any]:
    cursor = conn.cursor()
    _ensure_v2_v3_tables(cursor)
    cursor.execute(
        "SELECT * FROM governance_policies WHERE workspace_id = ?",
        (workspace_id,),
    )
    row = cursor.fetchone()
    if not row:
        return {
            "workspaceId": workspace_id,
            "activeRole": "admin",
            "activeActor": "local-owner",
            "protectedGlobs": [],
            "requireReview": True,
            "ssoIssuer": None,
            "ssoAudience": None,
            "updatedAt": None,
        }
    try:
        globs = json.loads(row["protected_globs"] or "[]")
        if not isinstance(globs, list):
            globs = []
    except Exception:
        globs = []
    return {
        "workspaceId": row["workspace_id"],
        "activeRole": row["active_role"],
        "activeActor": row["active_actor"],
        "protectedGlobs": [str(g) for g in globs if str(g).strip()],
        "requireReview": bool(row["require_review"]),
        "ssoIssuer": row["sso_issuer"],
        "ssoAudience": row["sso_audience"],
        "updatedAt": row["updated_at"],
    }


def save_governance_policy(
    conn: sqlite3.Connection,
    workspace_id: str,
    active_role: str = "admin",
    active_actor: str = "local-owner",
    protected_globs: Optional[List[str]] = None,
    require_review: bool = True,
    sso_issuer: Optional[str] = None,
    sso_audience: Optional[str] = None,
) -> Dict[str, Any]:
    _ensure_workspace_exists(conn, workspace_id)
    cursor = conn.cursor()
    _ensure_v2_v3_tables(cursor)
    now = _utc_now_iso()
    clean_globs = [str(g).strip() for g in (protected_globs or []) if str(g).strip()]
    cursor.execute(
        """
        INSERT INTO governance_policies (
            workspace_id, active_role, active_actor, protected_globs,
            require_review, sso_issuer, sso_audience, updated_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(workspace_id) DO UPDATE SET
            active_role = excluded.active_role,
            active_actor = excluded.active_actor,
            protected_globs = excluded.protected_globs,
            require_review = excluded.require_review,
            sso_issuer = excluded.sso_issuer,
            sso_audience = excluded.sso_audience,
            updated_at = excluded.updated_at
        """,
        (
            workspace_id,
            active_role,
            active_actor,
            json.dumps(clean_globs),
            1 if require_review else 0,
            sso_issuer,
            sso_audience,
            now,
        ),
    )
    conn.commit()
    return get_governance_policy(conn, workspace_id)


def _compute_audit_hash(
    prev_hash: str,
    workspace_id: str,
    actor: str,
    role: str,
    action: str,
    target: str,
    detail: str,
    created_at: str,
) -> str:
    payload = f"{prev_hash}|{workspace_id}|{actor}|{role}|{action}|{target}|{detail}|{created_at}"
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def append_audit_log(
    conn: sqlite3.Connection,
    workspace_id: str,
    action: str,
    target: str,
    detail: str = "",
    actor: Optional[str] = None,
    role: Optional[str] = None,
) -> Dict[str, Any]:
    with _audit_lock:
        _ensure_workspace_exists(conn, workspace_id)
        cursor = conn.cursor()
        _ensure_v2_v3_tables(cursor)

        if not actor or not role:
            policy = get_governance_policy(conn, workspace_id)
            actor = actor or policy["activeActor"]
            role = role or policy["activeRole"]

        cursor.execute(
            "SELECT entry_hash FROM audit_logs WHERE workspace_id = ? ORDER BY seq DESC LIMIT 1",
            (workspace_id,),
        )
        last_row = cursor.fetchone()
        prev_hash = last_row["entry_hash"] if last_row else "GENESIS"
        now = _utc_now_iso()
        entry_id = str(uuid.uuid4())
        entry_hash = _compute_audit_hash(
            prev_hash, workspace_id, actor, role, action, target, detail, now
        )
        cursor.execute(
            """
            INSERT INTO audit_logs (
                id, workspace_id, actor, role, action, target, detail,
                prev_hash, entry_hash, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                entry_id,
                workspace_id,
                actor,
                role,
                action,
                target,
                detail,
                prev_hash,
                entry_hash,
                now,
            ),
        )
        conn.commit()
    return {
        "id": entry_id,
        "workspaceId": workspace_id,
        "actor": actor,
        "role": role,
        "action": action,
        "target": target,
        "detail": detail,
        "prevHash": prev_hash,
        "entryHash": entry_hash,
        "createdAt": now,
    }


def get_audit_logs(
    conn: sqlite3.Connection, workspace_id: str, limit: int = 50
) -> Dict[str, Any]:
    cursor = conn.cursor()
    _ensure_v2_v3_tables(cursor)
    cursor.execute(
        "SELECT * FROM audit_logs WHERE workspace_id = ? ORDER BY seq ASC",
        (workspace_id,),
    )
    all_rows = cursor.fetchall()
    chain_valid = True
    expected_prev = "GENESIS"
    for r in all_rows:
        if r["prev_hash"] != expected_prev:
            chain_valid = False
            break
        recomputed = _compute_audit_hash(
            r["prev_hash"],
            r["workspace_id"],
            r["actor"],
            r["role"],
            r["action"],
            r["target"],
            r["detail"],
            r["created_at"],
        )
        if recomputed != r["entry_hash"]:
            chain_valid = False
            break
        expected_prev = r["entry_hash"]

    safe_limit = max(1, min(int(limit), 500))
    sliced = list(reversed(all_rows))[:safe_limit]
    entries = [
        {
            "id": r["id"],
            "seq": r["seq"],
            "workspaceId": r["workspace_id"],
            "actor": r["actor"],
            "role": r["role"],
            "action": r["action"],
            "target": r["target"],
            "detail": r["detail"],
            "prevHash": r["prev_hash"],
            "entryHash": r["entry_hash"],
            "createdAt": r["created_at"],
        }
        for r in sliced
    ]
    return {
        "entries": entries,
        "total": len(all_rows),
        "chainValid": chain_valid,
    }


def add_collab_annotation(
    conn: sqlite3.Connection,
    workspace_id: str,
    author: str,
    target_path: str,
    content: str,
    line: Optional[int] = None,
    preview_id: Optional[str] = None,
) -> Dict[str, Any]:
    clean_author = (author or "Collaborator").strip() or "Collaborator"
    clean_target = (target_path or "").strip().replace("\\", "/")
    clean_content = (content or "").strip()
    if not clean_content:
        raise ValueError("Annotation content cannot be empty.")

    _ensure_workspace_exists(conn, workspace_id)
    cursor = conn.cursor()
    _ensure_v2_v3_tables(cursor)
    now = _utc_now_iso()
    ann_id = str(uuid.uuid4())
    safe_line = int(line) if line is not None and int(line) > 0 else None
    cursor.execute(
        """
        INSERT INTO collab_annotations (
            id, workspace_id, author, target_path, line, preview_id,
            content, resolved, created_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, 0, ?)
        """,
        (ann_id, workspace_id, clean_author, clean_target, safe_line, preview_id, clean_content, now),
    )
    conn.commit()
    return {
        "id": ann_id,
        "workspaceId": workspace_id,
        "author": clean_author,
        "targetPath": clean_target,
        "line": safe_line,
        "previewId": preview_id,
        "content": clean_content,
        "resolved": False,
        "createdAt": now,
    }


def list_collab_annotations(
    conn: sqlite3.Connection,
    workspace_id: str,
    target_path: Optional[str] = None,
) -> List[Dict[str, Any]]:
    cursor = conn.cursor()
    _ensure_v2_v3_tables(cursor)
    if target_path and target_path.strip():
        norm_target = target_path.strip().replace("\\", "/")
        cursor.execute(
            """
            SELECT * FROM collab_annotations
            WHERE workspace_id = ? AND target_path = ?
            ORDER BY created_at DESC
            """,
            (workspace_id, norm_target),
        )
    else:
        cursor.execute(
            """
            SELECT * FROM collab_annotations
            WHERE workspace_id = ?
            ORDER BY created_at DESC
            """,
            (workspace_id,),
        )
    return [
        {
            "id": r["id"],
            "workspaceId": r["workspace_id"],
            "author": r["author"],
            "targetPath": r["target_path"],
            "line": r["line"],
            "previewId": r["preview_id"],
            "content": r["content"],
            "resolved": bool(r["resolved"]),
            "createdAt": r["created_at"],
        }
        for r in cursor.fetchall()
    ]


def resolve_collab_annotation(
    conn: sqlite3.Connection,
    workspace_id: str,
    annotation_id: str,
    resolved: bool = True,
) -> bool:
    cursor = conn.cursor()
    _ensure_v2_v3_tables(cursor)
    cursor.execute(
        """
        UPDATE collab_annotations
        SET resolved = ?
        WHERE workspace_id = ? AND id = ?
        """,
        (1 if resolved else 0, workspace_id, annotation_id),
    )
    updated = cursor.rowcount > 0
    conn.commit()
    return updated
