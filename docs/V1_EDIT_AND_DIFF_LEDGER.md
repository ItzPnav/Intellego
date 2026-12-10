# Intellego — V1 Completion Edit & Diff Ledger

**Session Date:** 2026-11-16 → 2026-11-17  
**Base HEAD Commit:** `793b51f96452e796adc311afaf350f34a5581586`  
**Objective:** Transition Intellego from 72% Functional MVP to 100% V1 Spec Compliance (`docs/SPEC.md`, `docs/IMPLEMENTATION.md`, `GEMINI.md`) via LLM Council planning, multi-agent Swarm execution, real Electron + Playwright E2E verification, and live NVIDIA Nemotron validation.

---

## 1. Pre-Existing Working Tree Items (Untouched by This Session)

- Pre-existing deletions present before session start: `Intellego_researchPaper.pdf`, `setup.bat`, `setup.log`
- Pre-existing untracked files/dirs present before session start: `.agents/teamwork/`, `Intellego_IEEE_Paper_Final_7p.docx`, `Intellego_IEEE_Paper_Final_7p_backup.docx`, `docs/PROJECT_AUDIT_REPORT.md`

## 2. Session File Change Inventory

### 2.1 Modified Files

| File | Change Summary |
|---|---|
| `.gitignore` | Ignore `.env`, `.venv/`, `engine/.venv/`, `__pycache__/`, `*.pyc`, `.intellego/`, `engine/.intellego/`, `test-results/`, `playwright-report/`. |
| `.env.example` | Provide full non-secret template (`NEMOTRON_API_KEY`, `ENGINE_HOST`, `ENGINE_PORT`, `NEMOTRON_MODEL`, `NVIDIA_API_URL`). |
| `engine/requirements.txt` | Pin `tree-sitter==0.26.1` + python/js/ts grammars, `langgraph==1.2.22`, `watchdog==7.1.0`, `websockets>=14.0`, `pytest>=9.0.0`; drop unused `openai`. |
| `engine/database.py` | Add `WAL` mode, `busy_timeout=5000`, `schema_version` (`spec-v1.0.0`), `file_hashes`, `project_memory`, and SHA-256 incremental symbol updates. |
| `engine/scanner.py` | Replace Python `ast`/JS regex with Tree-sitter CST/AST extraction (`py`, `js`, `jsx`, `ts`, `tsx`), call/import `depends_on` edges, SHA-256 delta scans, and debounced `WorkspaceWatcher` with synchronous `.stop()`. |
| `engine/tool_runtime.py` | Add symlink-safe `realpath` containment plus workspace-jailed read-only `search_workspace` and `read_file_slice`. |
| `engine/agent.py` | Implement LangGraph `StateGraph` (`planner -> coder -> reviewer`, max 1 revision, containment/secret checks, exponential backoff, parity mock mode) and typed stream events. |
| `engine/main.py` | Add `specVersion="spec-v1.0.0"` on `ApiResponse` envelopes, remove silent `.` auto-open fallback, wire `WorkspaceWatcher` and `context_engine`, emit typed WS frames, add `/session/clear`, `/memory`, `/tool/search`, and `127.0.0.1` main guard. |
| `engine/test_suite.py` | Expand suite from 16 to 27 passing tests covering all V1 subsystems and guardrails. |
| `app/package.json` | Add `"e2e": "node e2e_verify.mjs"` script. |
| `app/electron/main.cjs` | Add Python `.venv` FastAPI sidecar supervisor, loopback port negotiation, `/health` polling, IPC status/restart channels, and Windows `taskkill /T /F` teardown. |
| `app/electron/preload.cjs` | Expose `getEngineConfig`, `restartEngine`, and `onEngineStatus` over `contextBridge`. |
| `app/src/services/agentRuntime.js` | Add IPC dynamic loopback URL getters, typed WS frame parsing (`stage`, `token`, `previews`, `error`) without JSON leak, preserving constants. |
| `app/src/services/workspaceService.js` | Use dynamic engine base URL, track active engine `sessionId`, and add `getSessionHistory(sessionId)`. |
| `app/src/services/toolRuntime.js` | Use dynamic engine base URL for preview, apply, index, and symbol queries. |
| `app/src/App.jsx` | Wait for sidecar readiness without `/health` mount race, render System A "Engine failed to start" banner + Retry, wire `sessionId` & `/session/history` hydration. |
| `app/src/components/ChatArea.jsx` | Thread `onStage` / `sessionId` down to `ChatMode`. |
| `app/src/components/ChatMode.jsx` | Pass `sessionId` into `streamChatMessage`, render live LangGraph stage status, handle `onPreviews`. |
| `app/src/components/SettingsModal.jsx` | Display dynamic `127.0.0.1:<port>`, aligned model fallback `nvidia/nemotron-3.5-lightning-30b-a3b`, and `spec-v1.0.0`. |
| `app/src/components/doc-surface/DiffViewer.jsx` | Initialize to empty state when an active workspace has no pending previews while keeping invalid-ID test active. |
| `app/test_services.js` | Expand suite from 6 to 9 passing tests for dynamic URL resolution, typed WS frames, and `sessionId` forwarding. |
| `README.md` | Regenerated per `GEMINI.md §5` rules reflecting Tree-sitter, LangGraph, Context Engine, Electron supervisor, and updated endpoints. |
| `HOW_TO_RUN.md` | Documented one-command Electron+sidecar launch, manual dev mode, and verification scripts. |
| `Final Year Project Memory/Content/README.md` | Updated verification commands to match `unittest`, `node --test`, and Playwright E2E. |
| `Final Year Project Memory/Content/STATUS.md` | Updated snapshot to 100% V1 Spec-Compliant & E2E Verified. |
| `Final Year Project Memory/Content/progress.md` | Appended chronological 2026-11-16 milestone entry. |
| `Final Year Project Memory/Content/decisions.md` | Appended architectural decisions #6-#9. |

### 2.2 Newly Created Files

| File | Line Count | Purpose |
|---|---|---|
| `engine/context_engine.py` | 398 | Pure retrieval Context Engine querying SQLite symbols, 1-hop `depends_on` edges, `project_memory`, and `git log` under a token budget with last-known-good fallback while `RE-INDEXING`. |
| `app/e2e_verify.mjs` | 437 | Playwright + Electron 33.2.1 E2E verification suite covering sidecar failure banner/retry, ephemeral loopback spawn, IPC dialog workspace open/index, System B GraphExplorer, WS LangGraph 3-stage stream, System B DiffViewer preview rejection + accept apply, GitPanel commit verified in `git log`, and zero orphan uvicorn PIDs. |
| `FUTURE_FEATURES.md` | 21 | Append-only V2 and V3 roadmap mirrored from `docs/FEATURES.md §17-18` per `GEMINI.md §2 & §5`. |
| `PROGRESS.md` | 16 | Append-only V1 completion checklist tracking Phases 0-10 per `GEMINI.md §2`. |
| `docs/LLM_COUNCIL_VERDICT.md` | 37 | Synthesized 5-advisor + 5-peer-review + Chairman verdict guiding the 6-slice V1 completion. |

### 2.3 Deleted & Untracked Files

- **Deleted from disk & index:** `engine/demo_cli.py` — Deleted CLI entrypoint per `GEMINI.md §6` guardrail.
- **Untracked from Git index only:** .env (preserved intact on disk; untracked from Git index via `git rm --cached` to protect secrets)
- **Untracked from Git index only:** engine/.intellego/workspace.db (preserved locally; untracked from Git index)
- **Untracked from Git index only:** engine/__pycache__/*.pyc (untracked from Git index)

---

## 3. Post-Edit Verification Results

| Check | Command | Observed Result |
|---|---|---|
| Backend Unit & Integration | `engine/.venv/Scripts/python.exe engine/test_suite.py -v` | **PASS** — `Ran 27 tests in 27.794s - OK` (0 errors, 0 failures) |
| Frontend Service Unit Tests | `npm --prefix app test` | **PASS** — `9/9 passed, 0 failed` (duration: 306ms) |
| Production Frontend Bundle | `npm --prefix app run build` | **PASS** — `52 modules transformed, built in 2.02s` (0 errors) |
| Electron + Playwright E2E | `npm --prefix app run e2e` | **PASS** — Failure-path (`Engine failed to start` + Retry) & full desktop flow (ephemeral port, IPC workspace open/index, System B GraphExplorer, WS LangGraph 3-stage stream, System B DiffViewer reject + accept apply, GitPanel commit verified in `git log`, 0 orphan PIDs) |
| Live NVIDIA Nemotron API Smoke | `INTELLEGO_MOCK_LLM=0` `agent.stream_agent_run(...)` | **PASS** — `STAGES: ['planner', 'coder', 'reviewer']`, `APPROVED: True`, `FINAL: [Proposed changes generated for output.txt. Review them in the preview panel.]` |
| Knowledge Graph Refresh | `python -m graphify update .` | **PASS** — `2009 nodes, 2161 edges, 199 communities` |

*Re-verified on 2026-11-16T19:10:30Z across all 5 verification gates.*

---

## 4. Exact Unified Diffs (`git diff` per Modified/Deleted File)

> Note: `.env` is intentionally excluded so secrets are never written to documentation.

### `.gitignore`

```diff
diff --git a/.gitignore b/.gitignore
index a24be93..8dfedc1 100644
--- a/.gitignore
+++ b/.gitignore
@@ -5,3 +5,12 @@ release/
 .DS_Store
 Thumbs.db
 graphify-out/
+.env
+.venv/
+engine/.venv/
+__pycache__/
+*.pyc
+.intellego/
+engine/.intellego/
+test-results/
+playwright-report/
```

### `.env.example`

```diff
diff --git a/.env.example b/.env.example
index e1072f3..ea9961f 100644
--- a/.env.example
+++ b/.env.example
@@ -1 +1,10 @@
-NVIDIA_API_KEY = YOUR_API_KEY
+# Intellego Environment Configuration Template
+# Copy this file to .env and fill in your NVIDIA Nemotron Build API key.
+# Never commit .env or expose NEMOTRON_API_KEY in source or UI (GEMINI.md §3.4 & §6).
+
+NEMOTRON_API_KEY=your_nvidia_nemotron_api_key_here
+NVIDIA_API_KEY=your_nvidia_nemotron_api_key_here
+ENGINE_HOST=127.0.0.1
+ENGINE_PORT=8000
+NEMOTRON_MODEL=nvidia/nemotron-3.5-lightning-30b-a3b
+NVIDIA_API_URL=https://integrate.api.nvidia.com/v1/chat/completions
```

### `engine/requirements.txt`

```diff
diff --git a/engine/requirements.txt b/engine/requirements.txt
index 87f4a88..b83e15d 100644
--- a/engine/requirements.txt
+++ b/engine/requirements.txt
@@ -3,4 +3,11 @@ uvicorn>=0.28.0
 pydantic>=2.6.0
 httpx>=0.27.0
 python-dotenv>=1.0.1
-openai>=1.12.0
+websockets>=14.0
+tree-sitter==0.26.1
+tree-sitter-python==0.25.0
+tree-sitter-javascript==0.25.0
+tree-sitter-typescript==0.23.2
+langgraph==1.2.22
+watchdog==7.1.0
+pytest>=9.0.0
```

### `engine/database.py`

```diff
diff --git a/engine/database.py b/engine/database.py
index 3d8f610..254a03c 100644
--- a/engine/database.py
+++ b/engine/database.py
@@ -1,18 +1,61 @@
-import sqlite3
+import hashlib
 import json
 import os
-from typing import List, Dict, Any, Optional
+import sqlite3
+import uuid
+from datetime import datetime, timezone
+from typing import Any, Dict, List, Optional
+
+SPEC_VERSION = "spec-v1.0.0"
+
+
+def _utc_now_iso() -> str:
+    return datetime.now(timezone.utc).isoformat()
+
+
+def _configure_connection(conn: sqlite3.Connection) -> sqlite3.Connection:
+    conn.row_factory = sqlite3.Row
+    conn.execute("PRAGMA journal_mode=WAL;")
+    conn.execute("PRAGMA foreign_keys = ON;")
+    conn.execute("PRAGMA busy_timeout = 5000;")
+    return conn
+
+
+def _ensure_workspace_exists(
+    conn: sqlite3.Connection,
+    workspace_id: str,
+    root_path: Optional[str] = None,
+) -> None:
+    cursor = conn.cursor()
+    cursor.execute("SELECT id FROM workspaces WHERE id = ?", (workspace_id,))
+    if not cursor.fetchone():
+        cursor.execute(
+            "INSERT OR IGNORE INTO workspaces (id, root_path, state) VALUES (?, ?, ?)",
+            (workspace_id, root_path or ".", "READY"),
+        )
+
 
-def init_db(db_path: str):
+def _compute_file_sha256(file_path: str) -> Optional[str]:
+    try:
+        h = hashlib.sha256()
+        with open(file_path, "rb") as f:
+            for chunk in iter(lambda: f.read(65536), b""):
+                h.update(chunk)
+        return h.hexdigest()
+    except OSError:
+        return None
+
+
+def init_db(db_path: str) -> None:
     """Initialize the SQLite database and create tables if they do not exist."""
     db_dir = os.path.dirname(db_path)
     if db_dir:
         os.makedirs(db_dir, exist_ok=True)
-        
-    conn = sqlite3.connect(db_path)
+
+    conn = sqlite3.connect(db_path, timeout=10.0)
+    _configure_connection(conn)
     cursor = conn.cursor()
-    
-    # Create Workspaces Table
+
     cursor.execute("""
     CREATE TABLE IF NOT EXISTS workspaces (
         id TEXT PRIMARY KEY,
@@ -21,8 +64,7 @@ def init_db(db_path: str):
         last_indexed_at TEXT
     )
     """)
-    
-    # Create Sessions Table
+
     cursor.execute("""
     CREATE TABLE IF NOT EXISTS sessions (
         id TEXT PRIMARY KEY,
@@ -31,100 +73,190 @@ def init_db(db_path: str):
         FOREIGN KEY (workspace_id) REFERENCES workspaces(id) ON DELETE CASCADE
     )
     """)
-    
-    # Create Messages Table
+
     cursor.execute("""
     CREATE TABLE IF NOT EXISTS messages (
         id TEXT PRIMARY KEY,
         session_id TEXT NOT NULL,
         role TEXT NOT NULL,
         content TEXT NOT NULL,
-        file_references TEXT, -- JSON string array of file paths
+        file_references TEXT,
         created_at TEXT NOT NULL,
         FOREIGN KEY (session_id) REFERENCES sessions(id) ON DELETE CASCADE
     )
     """)
-    
-    # Create Symbols Table for the Semantic Knowledge Graph
+
     cursor.execute("""
     CREATE TABLE IF NOT EXISTS symbols (
         id TEXT PRIMARY KEY,
         workspace_id TEXT NOT NULL,
         file_path TEXT NOT NULL,
-        kind TEXT NOT NULL, -- class, function, variable, import, export
+        kind TEXT NOT NULL,
         name TEXT NOT NULL,
-        depends_on TEXT, -- JSON string array of other Symbol Node IDs
+        depends_on TEXT,
+        FOREIGN KEY (workspace_id) REFERENCES workspaces(id) ON DELETE CASCADE
+    )
+    """)
+
+    cursor.execute("""
+    CREATE TABLE IF NOT EXISTS schema_version (
+        id INTEGER PRIMARY KEY CHECK (id = 1),
+        spec_version TEXT NOT NULL,
+        updated_at TEXT NOT NULL
+    )
+    """)
+
+    cursor.execute("""
+    CREATE TABLE IF NOT EXISTS file_hashes (
+        workspace_id TEXT NOT NULL,
+        file_path TEXT NOT NULL,
+        sha256 TEXT NOT NULL,
+        updated_at TEXT NOT NULL,
+        PRIMARY KEY (workspace_id, file_path),
         FOREIGN KEY (workspace_id) REFERENCES workspaces(id) ON DELETE CASCADE
     )
     """)
-    
+
+    cursor.execute("""
+    CREATE TABLE IF NOT EXISTS project_memory (
+        id TEXT PRIMARY KEY,
+        workspace_id TEXT NOT NULL,
+        key TEXT NOT NULL,
+        category TEXT NOT NULL,
+        value TEXT NOT NULL,
+        updated_at TEXT NOT NULL,
+        UNIQUE(workspace_id, key),
+        FOREIGN KEY (workspace_id) REFERENCES workspaces(id) ON DELETE CASCADE
+    )
+    """)
+
+    cursor.execute(
+        "CREATE INDEX IF NOT EXISTS idx_symbols_ws_file ON symbols(workspace_id, file_path)"
+    )
+    cursor.execute(
+        "CREATE INDEX IF NOT EXISTS idx_symbols_ws_name ON symbols(workspace_id, name)"
+    )
+    cursor.execute(
+        "CREATE INDEX IF NOT EXISTS idx_messages_session ON messages(session_id, created_at)"
+    )
+
+    cursor.execute(
+        """
+        INSERT OR IGNORE INTO schema_version (id, spec_version, updated_at)
+        VALUES (1, ?, ?)
+        """,
+        (SPEC_VERSION, _utc_now_iso()),
+    )
+
     conn.commit()
     conn.close()
 
+
 def get_connection(db_path: str) -> sqlite3.Connection:
-    """Get a connection to the SQLite database."""
-    conn = sqlite3.connect(db_path)
-    conn.row_factory = sqlite3.Row
-    # Enable foreign keys
-    conn.execute("PRAGMA foreign_keys = ON")
-    return conn
+    """Get a WAL-configured SQLite connection with foreign keys and busy timeout."""
+    conn = sqlite3.connect(db_path, timeout=10.0)
+    return _configure_connection(conn)
+
 
-# Helper Functions for Workspace Management
-def save_workspace(conn: sqlite3.Connection, ws_id: str, root_path: str, state: str, last_indexed_at: Optional[str] = None):
+def get_schema_version(conn: sqlite3.Connection) -> Optional[str]:
+    """Return the persisted spec_version string from schema_version, or None if missing."""
+    try:
+        cursor = conn.cursor()
+        cursor.execute("SELECT spec_version FROM schema_version WHERE id = 1")
+        row = cursor.fetchone()
+        return row["spec_version"] if row else None
+    except sqlite3.OperationalError:
+        return None
+
+
+def save_workspace(
+    conn: sqlite3.Connection,
+    ws_id: str,
+    root_path: str,
+    state: str,
+    last_indexed_at: Optional[str] = None,
+) -> None:
     cursor = conn.cursor()
-    cursor.execute("""
-    INSERT INTO workspaces (id, root_path, state, last_indexed_at)
-    VALUES (?, ?, ?, ?)
-    ON CONFLICT(id) DO UPDATE SET
-        state = excluded.state,
-        last_indexed_at = COALESCE(excluded.last_indexed_at, workspaces.last_indexed_at)
-    """, (ws_id, root_path, state, last_indexed_at))
+    cursor.execute(
+        """
+        INSERT INTO workspaces (id, root_path, state, last_indexed_at)
+        VALUES (?, ?, ?, ?)
+        ON CONFLICT(id) DO UPDATE SET
+            state = excluded.state,
+            last_indexed_at = COALESCE(excluded.last_indexed_at, workspaces.last_indexed_at)
+        """,
+        (ws_id, root_path, state, last_indexed_at),
+    )
     conn.commit()
 
+
 def get_workspace(conn: sqlite3.Connection, ws_id: str) -> Optional[Dict[str, Any]]:
     cursor = conn.cursor()
     cursor.execute("SELECT * FROM workspaces WHERE id = ?", (ws_id,))
     row = cursor.fetchone()
-    if row:
-        return dict(row)
-    return None
+    return dict(row) if row else None
+
 
-# Helper Functions for Session Management
-def create_session(conn: sqlite3.Connection, session_id: str, workspace_id: str, created_at: str):
+def create_session(
+    conn: sqlite3.Connection,
+    session_id: str,
+    workspace_id: str,
+    created_at: str,
+) -> None:
+    _ensure_workspace_exists(conn, workspace_id)
     cursor = conn.cursor()
-    # Guard against foreign key violation by ensuring workspace exists
-    cursor.execute("SELECT id FROM workspaces WHERE id = ?", (workspace_id,))
-    if not cursor.fetchone():
-        cursor.execute("INSERT OR IGNORE INTO workspaces (id, root_path, state) VALUES (?, ?, ?)",
-                       (workspace_id, ".", "READY"))
-    cursor.execute("""
-    INSERT INTO sessions (id, workspace_id, created_at)
-    VALUES (?, ?, ?)
-    ON CONFLICT(id) DO NOTHING
-    """, (session_id, workspace_id, created_at))
+    cursor.execute(
+        """
+        INSERT INTO sessions (id, workspace_id, created_at)
+        VALUES (?, ?, ?)
+        ON CONFLICT(id) DO NOTHING
+        """,
+        (session_id, workspace_id, created_at),
+    )
     conn.commit()
 
-def save_message(conn: sqlite3.Connection, msg_id: str, session_id: str, role: str, content: str, created_at: str, file_references: Optional[List[str]] = None):
+
+def save_message(
+    conn: sqlite3.Connection,
+    msg_id: str,
+    session_id: str,
+    role: str,
+    content: str,
+    created_at: str,
+    file_references: Optional[List[str]] = None,
+) -> None:
     cursor = conn.cursor()
-    # Guard against foreign key violation by ensuring session exists
     cursor.execute("SELECT id FROM sessions WHERE id = ?", (session_id,))
     if not cursor.fetchone():
         cursor.execute("SELECT id FROM workspaces LIMIT 1")
         ws_row = cursor.fetchone()
         ws_id = ws_row[0] if ws_row else "default"
         if not ws_row:
-            cursor.execute("INSERT OR IGNORE INTO workspaces (id, root_path, state) VALUES (?, ?, ?)", (ws_id, ".", "READY"))
-        cursor.execute("INSERT OR IGNORE INTO sessions (id, workspace_id, created_at) VALUES (?, ?, ?)", (session_id, ws_id, created_at))
+            cursor.execute(
+                "INSERT OR IGNORE INTO workspaces (id, root_path, state) VALUES (?, ?, ?)",
+                (ws_id, ".", "READY"),
+            )
+        cursor.execute(
+            "INSERT OR IGNORE INTO sessions (id, workspace_id, created_at) VALUES (?, ?, ?)",
+            (session_id, ws_id, created_at),
+        )
     file_refs_str = json.dumps(file_references) if file_references else None
-    cursor.execute("""
-    INSERT INTO messages (id, session_id, role, content, file_references, created_at)
-    VALUES (?, ?, ?, ?, ?, ?)
-    """, (msg_id, session_id, role, content, file_refs_str, created_at))
+    cursor.execute(
+        """
+        INSERT INTO messages (id, session_id, role, content, file_references, created_at)
+        VALUES (?, ?, ?, ?, ?, ?)
+        """,
+        (msg_id, session_id, role, content, file_refs_str, created_at),
+    )
     conn.commit()
 
+
 def get_messages(conn: sqlite3.Connection, session_id: str) -> List[Dict[str, Any]]:
     cursor = conn.cursor()
-    cursor.execute("SELECT * FROM messages WHERE session_id = ? ORDER BY created_at ASC", (session_id,))
+    cursor.execute(
+        "SELECT * FROM messages WHERE session_id = ? ORDER BY created_at ASC",
+        (session_id,),
+    )
     rows = cursor.fetchall()
     messages = []
     for r in rows:
@@ -136,44 +268,168 @@ def get_messages(conn: sqlite3.Connection, session_id: str) -> List[Dict[str, An
                 msg["file_references"] = []
         else:
             msg["file_references"] = []
-        # SPEC.md Section 9 camelCase aliases
         msg["sessionId"] = msg["session_id"]
         msg["fileReferences"] = msg["file_references"]
         msg["createdAt"] = msg["created_at"]
         messages.append(msg)
     return messages
 
-# Helper Functions for Symbols (Knowledge Graph)
-def save_symbols(conn: sqlite3.Connection, workspace_id: str, symbols: List[Dict[str, Any]], root_path: Optional[str] = None):
-    """Batch save symbols. Deletes all existing symbols for this workspace first to keep graph fresh."""
+
+def clear_session_messages(conn: sqlite3.Connection, session_id: str) -> int:
+    """Delete all messages for a session and return deleted count."""
     cursor = conn.cursor()
-    # Ensure workspace exists to satisfy foreign key constraint
-    cursor.execute("SELECT id FROM workspaces WHERE id = ?", (workspace_id,))
-    if not cursor.fetchone():
-        cursor.execute("INSERT OR IGNORE INTO workspaces (id, root_path, state) VALUES (?, ?, ?)",
-                       (workspace_id, root_path or ".", "READY"))
-    cursor.execute("DELETE FROM symbols WHERE workspace_id = ?", (workspace_id,))
-    
-    seen_ids = set()
+    cursor.execute("DELETE FROM messages WHERE session_id = ?", (session_id,))
+    deleted = cursor.rowcount
+    conn.commit()
+    return deleted
+
+
+def _insert_symbol_rows(
+    cursor: sqlite3.Cursor,
+    workspace_id: str,
+    symbols: List[Dict[str, Any]],
+    seen_ids: set,
+) -> None:
     for s in symbols:
         sid = s["id"]
         if sid in seen_ids:
             continue
         seen_ids.add(sid)
-        dep_list = s.get("depends_on") or s.get("dependsOn") or []
-        depends_on_str = json.dumps(dep_list)
-        fpath = s.get("file_path") or s.get("filePath") or ""
-        cursor.execute("""
-        INSERT OR REPLACE INTO symbols (id, workspace_id, file_path, kind, name, depends_on)
-        VALUES (?, ?, ?, ?, ?, ?)
-        """, (sid, workspace_id, fpath, s["kind"], s["name"], depends_on_str))
-        
+        dep_list = s.get("depends_on")
+        if dep_list is None:
+            dep_list = s.get("dependsOn")
+        depends_on_str = json.dumps(dep_list or [])
+        fpath = (s.get("file_path") or s.get("filePath") or "").replace("\\", "/")
+        cursor.execute(
+            """
+            INSERT OR REPLACE INTO symbols (id, workspace_id, file_path, kind, name, depends_on)
+            VALUES (?, ?, ?, ?, ?, ?)
+            """,
+            (sid, workspace_id, fpath, s["kind"], s["name"], depends_on_str),
+        )
+
+
+def save_symbols(
+    conn: sqlite3.Connection,
+    workspace_id: str,
+    symbols: List[Dict[str, Any]],
+    root_path: Optional[str] = None,
+    file_hashes: Optional[Dict[str, str]] = None,
+) -> None:
+    """Batch save symbols for a full scan and update file_hashes cleanly."""
+    _ensure_workspace_exists(conn, workspace_id, root_path)
+    cursor = conn.cursor()
+    cursor.execute("DELETE FROM symbols WHERE workspace_id = ?", (workspace_id,))
+
+    seen_ids = set()
+    _insert_symbol_rows(cursor, workspace_id, symbols, seen_ids)
+
+    cursor.execute("DELETE FROM file_hashes WHERE workspace_id = ?", (workspace_id,))
+    now = _utc_now_iso()
+
+    resolved_hashes: Dict[str, str] = {}
+    if file_hashes is not None:
+        for fpath, sha in file_hashes.items():
+            resolved_hashes[fpath.replace("\\", "/")] = sha
+    elif root_path and os.path.isdir(root_path):
+        seen_files = {
+            (s.get("file_path") or s.get("filePath") or "").replace("\\", "/")
+            for s in symbols
+        }
+        for fpath in seen_files:
+            if not fpath:
+                continue
+            abs_file = os.path.join(root_path, fpath)
+            if os.path.isfile(abs_file):
+                sha = _compute_file_sha256(abs_file)
+                if sha:
+                    resolved_hashes[fpath] = sha
+
+    for fpath, sha in resolved_hashes.items():
+        cursor.execute(
+            """
+            INSERT INTO file_hashes (workspace_id, file_path, sha256, updated_at)
+            VALUES (?, ?, ?, ?)
+            ON CONFLICT(workspace_id, file_path) DO UPDATE SET
+                sha256 = excluded.sha256,
+                updated_at = excluded.updated_at
+            """,
+            (workspace_id, fpath, sha, now),
+        )
+
+    conn.commit()
+
+
+def get_file_hashes(conn: sqlite3.Connection, workspace_id: str) -> Dict[str, str]:
+    """Return {file_path: sha256} for all persisted file hashes in a workspace."""
+    cursor = conn.cursor()
+    cursor.execute(
+        "SELECT file_path, sha256 FROM file_hashes WHERE workspace_id = ?",
+        (workspace_id,),
+    )
+    return {row["file_path"]: row["sha256"] for row in cursor.fetchall()}
+
+
+def save_symbols_incremental(
+    conn: sqlite3.Connection,
+    workspace_id: str,
+    changed_symbols_by_file: Dict[str, List[Dict[str, Any]]],
+    removed_files: List[str],
+    updated_hashes: Dict[str, str],
+    root_path: Optional[str] = None,
+) -> None:
+    """Incrementally persist symbols only for changed/removed files without wiping untouched symbols."""
+    _ensure_workspace_exists(conn, workspace_id, root_path)
+    cursor = conn.cursor()
+    now = _utc_now_iso()
+
+    normalized_removed = [f.replace("\\", "/") for f in (removed_files or [])]
+    normalized_changed: Dict[str, List[Dict[str, Any]]] = {
+        k.replace("\\", "/"): v for k, v in (changed_symbols_by_file or {}).items()
+    }
+
+    target_files = set(normalized_removed) | set(normalized_changed.keys())
+    for fpath in target_files:
+        cursor.execute(
+            "DELETE FROM symbols WHERE workspace_id = ? AND file_path = ?",
+            (workspace_id, fpath),
+        )
+
+    for fpath in normalized_removed:
+        cursor.execute(
+            "DELETE FROM file_hashes WHERE workspace_id = ? AND file_path = ?",
+            (workspace_id, fpath),
+        )
+
+    seen_ids = set()
+    for sym_list in normalized_changed.values():
+        _insert_symbol_rows(cursor, workspace_id, sym_list, seen_ids)
+
+    for fpath, sha in (updated_hashes or {}).items():
+        norm_path = fpath.replace("\\", "/")
+        cursor.execute(
+            """
+            INSERT INTO file_hashes (workspace_id, file_path, sha256, updated_at)
+            VALUES (?, ?, ?, ?)
+            ON CONFLICT(workspace_id, file_path) DO UPDATE SET
+                sha256 = excluded.sha256,
+                updated_at = excluded.updated_at
+            """,
+            (workspace_id, norm_path, sha, now),
+        )
+
     conn.commit()
 
-def get_symbols(conn: sqlite3.Connection, workspace_id: str, kind: Optional[str] = None, query: Optional[str] = None) -> List[Dict[str, Any]]:
+
+def get_symbols(
+    conn: sqlite3.Connection,
+    workspace_id: str,
+    kind: Optional[str] = None,
+    query: Optional[str] = None,
+) -> List[Dict[str, Any]]:
     cursor = conn.cursor()
     sql = "SELECT * FROM symbols WHERE workspace_id = ?"
-    params = [workspace_id]
+    params: List[Any] = [workspace_id]
     if kind:
         sql += " AND LOWER(kind) = ?"
         params.append(kind.lower())
@@ -194,9 +450,76 @@ def get_symbols(conn: sqlite3.Connection, workspace_id: str, kind: Optional[str]
                 sym["depends_on"] = []
         else:
             sym["depends_on"] = []
-        # SPEC.md Section 9 camelCase aliases
         sym["workspaceId"] = sym["workspace_id"]
         sym["filePath"] = sym["file_path"]
         sym["dependsOn"] = sym["depends_on"]
         symbols.append(sym)
     return symbols
+
+
+def upsert_project_memory(
+    conn: sqlite3.Connection,
+    workspace_id: str,
+    key: str,
+    category: str,
+    value: str,
+) -> Dict[str, Any]:
+    """Insert or update a workspace-scoped project_memory entry."""
+    clean_key = (key or "").strip()
+    if not clean_key:
+        raise ValueError("Project memory key cannot be empty.")
+    clean_category = (category or "general").strip() or "general"
+    clean_value = "" if value is None else str(value)
+
+    _ensure_workspace_exists(conn, workspace_id)
+    now = _utc_now_iso()
+    mem_id = str(uuid.uuid4())
+    cursor = conn.cursor()
+    cursor.execute(
+        """
+        INSERT INTO project_memory (id, workspace_id, key, category, value, updated_at)
+        VALUES (?, ?, ?, ?, ?, ?)
+        ON CONFLICT(workspace_id, key) DO UPDATE SET
+            category = excluded.category,
+            value = excluded.value,
+            updated_at = excluded.updated_at
+        """,
+        (mem_id, workspace_id, clean_key, clean_category, clean_value, now),
+    )
+    conn.commit()
+
+    cursor.execute(
+        "SELECT * FROM project_memory WHERE workspace_id = ? AND key = ?",
+        (workspace_id, clean_key),
+    )
+    row = cursor.fetchone()
+    item = dict(row)
+    item["workspaceId"] = item["workspace_id"]
+    item["updatedAt"] = item["updated_at"]
+    return item
+
+
+def get_project_memory(
+    conn: sqlite3.Connection,
+    workspace_id: str,
+    limit: int = 20,
+) -> List[Dict[str, Any]]:
+    """Fetch recent project_memory entries for a workspace."""
+    safe_limit = max(1, int(limit))
+    cursor = conn.cursor()
+    cursor.execute(
+        """
+        SELECT * FROM project_memory
+        WHERE workspace_id = ?
+        ORDER BY updated_at DESC, rowid DESC
+        LIMIT ?
+        """,
+        (workspace_id, safe_limit),
+    )
+    items = []
+    for row in cursor.fetchall():
+        item = dict(row)
+        item["workspaceId"] = item["workspace_id"]
+        item["updatedAt"] = item["updated_at"]
+        items.append(item)
+    return items
```

### `engine/scanner.py`

```diff
diff --git a/engine/scanner.py b/engine/scanner.py
index 6ac12b9..e35ebf2 100644
--- a/engine/scanner.py
+++ b/engine/scanner.py
@@ -1,242 +1,879 @@
-import os
-import ast
-import re
 import hashlib
-from typing import List, Dict, Any
+import os
+import posixpath
+import threading
+from typing import Any, Callable, Dict, List, Optional, Set, Tuple
+
+from tree_sitter import Language, Node, Parser, Query, QueryCursor  # noqa: F401
+import tree_sitter_javascript
+import tree_sitter_python
+import tree_sitter_typescript
+from watchdog.events import FileSystemEvent, FileSystemEventHandler
+from watchdog.observers import Observer
+
+IGNORED_DIRS: Set[str] = {
+    ".git",
+    ".intellego",
+    "__pycache__",
+    "node_modules",
+    ".venv",
+    "venv",
+    "env",
+    "dist",
+    "build",
+    "out",
+    ".next",
+    ".vite",
+    "graphify-out",
+}
+
+IGNORED_EXTS: Set[str] = {
+    ".pyc",
+    ".pyo",
+    ".pyd",
+    ".png",
+    ".jpg",
+    ".jpeg",
+    ".gif",
+    ".ico",
+    ".pdf",
+    ".zip",
+    ".tar",
+    ".gz",
+    ".exe",
+    ".dll",
+    ".so",
+    ".dylib",
+    ".woff",
+    ".woff2",
+    ".eot",
+    ".ttf",
+    ".db",
+    ".db-wal",
+    ".db-shm",
+    ".sqlite",
+    ".bin",
+    ".obj",
+    ".class",
+    ".lock",
+}
+
+_PY_LANGUAGE = Language(tree_sitter_python.language())
+_JS_LANGUAGE = Language(tree_sitter_javascript.language())
+_TS_LANGUAGE = Language(tree_sitter_typescript.language_typescript())
+_TSX_LANGUAGE = Language(tree_sitter_typescript.language_tsx())
+
+_PYTHON_BUILTINS: Set[str] = {
+    "self",
+    "cls",
+    "True",
+    "False",
+    "None",
+    "print",
+    "len",
+    "str",
+    "int",
+    "float",
+    "bool",
+    "list",
+    "dict",
+    "set",
+    "tuple",
+    "range",
+    "enumerate",
+    "zip",
+    "isinstance",
+    "issubclass",
+    "hasattr",
+    "getattr",
+    "setattr",
+    "super",
+    "Exception",
+    "ValueError",
+    "TypeError",
+    "KeyError",
+    "RuntimeError",
+    "OSError",
+    "FileNotFoundError",
+    "Any",
+    "Dict",
+    "List",
+    "Optional",
+    "Set",
+    "Tuple",
+    "Callable",
+}
+
+_JS_BUILTINS: Set[str] = {
+    "this",
+    "super",
+    "undefined",
+    "null",
+    "true",
+    "false",
+    "console",
+    "window",
+    "document",
+    "Promise",
+    "Array",
+    "Object",
+    "String",
+    "Number",
+    "Boolean",
+    "Map",
+    "Set",
+    "Error",
+    "JSON",
+    "Math",
+    "Date",
+    "RegExp",
+    "setTimeout",
+    "clearTimeout",
+    "setInterval",
+    "clearInterval",
+    "fetch",
+    "require",
+    "module",
+    "exports",
+    "process",
+}
+
 
 def get_relative_path(root_path: str, absolute_path: str) -> str:
     """Get the relative path of a file with forward slashes for cross-platform safety."""
     rel = os.path.relpath(absolute_path, root_path)
     return rel.replace("\\", "/")
 
-class PythonSymbolExtractor(ast.NodeVisitor):
-    def __init__(self, relative_path: str):
-        self.relative_path = relative_path
-        self.symbols = []
-        self.imports = []
-
-    def visit_ClassDef(self, node: ast.ClassDef):
-        symbol_id = f"{self.relative_path}::{node.name}"
-        self.symbols.append({
-            "id": symbol_id,
-            "file_path": self.relative_path,
-            "kind": "class",
-            "name": node.name,
-            "depends_on": []
-        })
-        self.generic_visit(node)
-
-    def visit_FunctionDef(self, node: ast.FunctionDef):
-        symbol_id = f"{self.relative_path}::{node.name}"
-        self.symbols.append({
-            "id": symbol_id,
-            "file_path": self.relative_path,
-            "kind": "function",
-            "name": node.name,
-            "depends_on": []
-        })
-        self.generic_visit(node)
-
-    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef):
-        symbol_id = f"{self.relative_path}::{node.name}"
-        self.symbols.append({
-            "id": symbol_id,
-            "file_path": self.relative_path,
-            "kind": "function",
-            "name": node.name,
-            "depends_on": []
-        })
-        self.generic_visit(node)
-
-    def visit_Assign(self, node: ast.Assign):
-        for target in node.targets:
-            if isinstance(target, ast.Name) and (target.id.isupper() or len(target.id) > 1):
-                symbol_id = f"{self.relative_path}::{target.id}"
-                self.symbols.append({
-                    "id": symbol_id,
-                    "file_path": self.relative_path,
-                    "kind": "variable",
-                    "name": target.id,
-                    "depends_on": []
-                })
-        self.generic_visit(node)
-
-    def visit_AnnAssign(self, node: ast.AnnAssign):
-        if isinstance(node.target, ast.Name):
-            symbol_id = f"{self.relative_path}::{node.target.id}"
-            self.symbols.append({
-                "id": symbol_id,
-                "file_path": self.relative_path,
-                "kind": "variable",
-                "name": node.target.id,
-                "depends_on": []
-            })
-        self.generic_visit(node)
-
-    def visit_Import(self, node: ast.Import):
-        for alias in node.names:
-            if alias.name not in self.imports:
-                self.imports.append(alias.name)
-        self.generic_visit(node)
-
-    def visit_ImportFrom(self, node: ast.ImportFrom):
-        module = node.module or ""
-        for alias in node.names:
-            name = f"{module}.{alias.name}" if module else alias.name
-            if name not in self.imports:
-                self.imports.append(name)
-        self.generic_visit(node)
-
-def scan_python_file(root_path: str, file_path: str, relative_path: str) -> List[Dict[str, Any]]:
-    try:
-        with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
-            content = f.read()
-        tree = ast.parse(content, filename=file_path)
-        extractor = PythonSymbolExtractor(relative_path)
-        extractor.visit(tree)
-        
-        # Add imports as symbols as well
-        symbols = extractor.symbols
-        seen_import_ids = set()
-        for imp in extractor.imports:
-            symbol_id = f"{relative_path}::import::{imp}"
-            if symbol_id not in seen_import_ids:
-                seen_import_ids.add(symbol_id)
-                symbols.append({
-                    "id": symbol_id,
-                    "file_path": relative_path,
-                    "kind": "import",
-                    "name": imp,
-                    "depends_on": []
-                })
-        return symbols
-    except Exception as e:
-        print(f"Error parsing python file {file_path}: {e}")
-        return []
-
-def scan_js_ts_file(root_path: str, file_path: str, relative_path: str) -> List[Dict[str, Any]]:
-    symbols = []
-    try:
-        with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
-            content = f.read()
-            
-        # Extract Classes: class ClassName
-        class_pattern = re.compile(r'\bclass\s+([A-Za-z0-9_$]+)')
-        for match in class_pattern.finditer(content):
-            name = match.group(1)
-            symbols.append({
-                "id": f"{relative_path}::{name}",
-                "file_path": relative_path,
-                "kind": "class",
-                "name": name,
-                "depends_on": []
-            })
-            
-        # Extract Functions: function name() or const name = () =>
-        func_pattern = re.compile(r'\bfunction\s+([A-Za-z0-9_$]+)\s*\(')
-        for match in func_pattern.finditer(content):
-            name = match.group(1)
-            symbols.append({
-                "id": f"{relative_path}::{name}",
-                "file_path": relative_path,
-                "kind": "function",
-                "name": name,
-                "depends_on": []
-            })
-            
-        arrow_func_pattern = re.compile(r'\b(?:const|let|var)\s+([A-Za-z0-9_$]+)\s*=\s*(?:\([^)]*\)|[A-Za-z0-9_$]+)\s*=>')
-        for match in arrow_func_pattern.finditer(content):
-            name = match.group(1)
-            symbols.append({
-                "id": f"{relative_path}::{name}",
-                "file_path": relative_path,
-                "kind": "function",
-                "name": name,
-                "depends_on": []
-            })
-
-        # Extract Variables: const/let/var NAME = ...
-        var_pattern = re.compile(r'\b(?:export\s+)?(?:const|let|var)\s+([A-Za-z0-9_$]{2,})\s*=')
-        for match in var_pattern.finditer(content):
-            name = match.group(1)
-            # Avoid re-adding if already extracted as function/arrow-function
-            if not any(s["name"] == name for s in symbols):
-                symbols.append({
-                    "id": f"{relative_path}::{name}",
-                    "file_path": relative_path,
-                    "kind": "variable",
-                    "name": name,
-                    "depends_on": []
-                })
-
-        # Extract Imports: import ... from 'module'
-        import_pattern = re.compile(r'\bimport\s+[^;]+?\s+from\s+[\'"]([^\'"]+)[\'"]')
-        for match in import_pattern.finditer(content):
-            imp = match.group(1)
-            symbols.append({
-                "id": f"{relative_path}::import::{imp}",
-                "file_path": relative_path,
-                "kind": "import",
-                "name": imp,
-                "depends_on": []
-            })
-            
-    except Exception as e:
-        print(f"Error parsing JS/TS file {file_path}: {e}")
-    return symbols
-
-def scan_generic_file(root_path: str, file_path: str, relative_path: str) -> List[Dict[str, Any]]:
-    # Just represent the file as a single module node
-    return [{
-        "id": f"{relative_path}::file",
-        "file_path": relative_path,
-        "kind": "export", # represent file container export
-        "name": os.path.basename(relative_path),
-        "depends_on": []
-    }]
 
-def scan_workspace(root_path: str) -> List[Dict[str, Any]]:
-    """Walk through the workspace, parse relevant files, and resolve dependency links."""
-    all_symbols = []
-    
-    ignored_dirs = {
-        ".git", "node_modules", ".venv", "venv", "env", "__pycache__", 
-        ".intellego", "dist", "build", "out", ".next", ".vite"
-    }
-    ignored_exts = {
-        ".png", ".jpg", ".jpeg", ".gif", ".ico", ".pdf", ".zip", ".tar", 
-        ".gz", ".exe", ".dll", ".so", ".dylib", ".woff", ".woff2", ".eot", ".ttf"
+def compute_file_sha256(file_path: str) -> str:
+    """Compute SHA-256 hex digest of a file."""
+    digest = hashlib.sha256()
+    with open(file_path, "rb") as f:
+        for chunk in iter(lambda: f.read(65536), b""):
+            digest.update(chunk)
+    return digest.hexdigest()
+
+
+def is_ignored_relative_path(rel_path: str) -> bool:
+    """Return True if any segment or extension of rel_path should be ignored."""
+    norm = rel_path.replace("\\", "/").strip("/")
+    if not norm or norm == "." or norm.startswith(".."):
+        return True
+    parts = norm.split("/")
+    for part in parts[:-1]:
+        if part in IGNORED_DIRS or part.startswith("."):
+            return True
+    filename = parts[-1]
+    if filename.startswith("."):
+        return True
+    _, ext = os.path.splitext(filename)
+    if ext.lower() in IGNORED_EXTS:
+        return True
+    return False
+
+
+def _node_text(node: Optional[Node], source: bytes) -> str:
+    if node is None:
+        return ""
+    return source[node.start_byte:node.end_byte].decode("utf-8", errors="ignore")
+
+
+def _strip_quotes(text: str) -> str:
+    if len(text) >= 2 and text[0] in ("'", '"', "`") and text[-1] == text[0]:
+        return text[1:-1]
+    return text
+
+
+def _make_symbol(rel_path: str, sym_id: str, kind: str, name: str) -> Dict[str, Any]:
+    return {
+        "id": sym_id,
+        "file_path": rel_path,
+        "filePath": rel_path,
+        "kind": kind,
+        "name": name,
+        "depends_on": [],
+        "dependsOn": [],
     }
-    
-    file_map = {}
-    
-    for root, dirs, files in os.walk(root_path):
-        # In-place modify dirs to skip ignored ones and prevent cyclic symlinks
-        dirs[:] = [d for d in dirs if d not in ignored_dirs and not d.startswith(".") and not os.path.islink(os.path.join(root, d))]
-        
-        for file in files:
-            file_path = os.path.join(root, file)
-            _, ext = os.path.splitext(file)
-            ext = ext.lower()
-            
-            if ext in ignored_exts or file.startswith("."):
-                continue
-                
-            relative_path = get_relative_path(root_path, file_path)
-            
-            if ext == ".py":
-                file_symbols = scan_python_file(root_path, file_path, relative_path)
-            elif ext in [".js", ".jsx", ".ts", ".tsx"]:
-                file_symbols = scan_js_ts_file(root_path, file_path, relative_path)
+
+
+class _FileExtractionResult:
+    def __init__(self, rel_path: str):
+        self.rel_path = rel_path
+        self.symbols: List[Dict[str, Any]] = []
+        self.refs_by_symbol: Dict[str, List[str]] = {}
+        self.import_aliases: Dict[str, str] = {}
+        self.import_targets: Dict[str, Tuple[str, Optional[str]]] = {}
+
+    def add_symbol(self, sym_id: str, kind: str, name: str) -> Dict[str, Any]:
+        sym = _make_symbol(self.rel_path, sym_id, kind, name)
+        self.symbols.append(sym)
+        self.refs_by_symbol.setdefault(sym_id, [])
+        return sym
+
+    def add_ref(self, scope_id: Optional[str], name: str) -> None:
+        if not scope_id or not name:
+            return
+        refs = self.refs_by_symbol.setdefault(scope_id, [])
+        if name not in refs:
+            refs.append(name)
+
+
+def _collect_python_refs(
+    node: Node,
+    source: bytes,
+    res: _FileExtractionResult,
+    scope_id: str,
+) -> None:
+    """Collect call and identifier references inside a Python CST subtree."""
+    ntype = node.type
+    if ntype in ("class_definition", "function_definition", "decorated_definition"):
+        return
+    if ntype == "call":
+        fn_node = node.child_by_field_name("function")
+        if fn_node is not None:
+            if fn_node.type == "identifier":
+                name = _node_text(fn_node, source)
+                if name and name not in _PYTHON_BUILTINS:
+                    res.add_ref(scope_id, name)
+            elif fn_node.type == "attribute":
+                obj_node = fn_node.child_by_field_name("object")
+                attr_node = fn_node.child_by_field_name("attribute")
+                obj_name = _node_text(obj_node, source)
+                attr_name = _node_text(attr_node, source)
+                if obj_name and obj_name not in _PYTHON_BUILTINS and "." not in obj_name:
+                    res.add_ref(scope_id, obj_name)
+                if attr_name and attr_name not in _PYTHON_BUILTINS:
+                    res.add_ref(scope_id, attr_name)
+        args_node = node.child_by_field_name("arguments")
+        if args_node is not None:
+            _collect_python_refs(args_node, source, res, scope_id)
+        return
+    if ntype == "attribute":
+        obj_node = node.child_by_field_name("object")
+        attr_node = node.child_by_field_name("attribute")
+        if obj_node is not None:
+            _collect_python_refs(obj_node, source, res, scope_id)
+        attr_name = _node_text(attr_node, source)
+        if attr_name and attr_name not in _PYTHON_BUILTINS:
+            res.add_ref(scope_id, attr_name)
+        return
+    if ntype == "identifier":
+        name = _node_text(node, source)
+        if name and name not in _PYTHON_BUILTINS:
+            res.add_ref(scope_id, name)
+        return
+
+    for child in node.children:
+        _collect_python_refs(child, source, res, scope_id)
+
+
+def _extract_python_cst(
+    root_node: Node,
+    source: bytes,
+    rel_path: str,
+) -> _FileExtractionResult:
+    res = _FileExtractionResult(rel_path)
+    seen_import_ids: Set[str] = set()
+
+    def add_import(mod_spec: str, imported_item: Optional[str], local_alias: Optional[str]) -> None:
+        display_name = (
+            f"{mod_spec}{imported_item}"
+            if mod_spec.endswith(".") and imported_item
+            else (f"{mod_spec}.{imported_item}" if mod_spec and imported_item else (imported_item or mod_spec))
+        )
+        sym_id = f"{rel_path}::import::{display_name}"
+        if sym_id not in seen_import_ids:
+            seen_import_ids.add(sym_id)
+            res.add_symbol(sym_id, "import", display_name)
+            res.import_targets[sym_id] = (mod_spec, imported_item)
+        if local_alias:
+            res.import_aliases[local_alias] = imported_item or mod_spec.split(".")[-1]
+
+    def walk(node: Node, in_function: bool = False, extra_refs: Optional[List[str]] = None) -> None:
+        ntype = node.type
+
+        if ntype == "decorated_definition":
+            dec_refs: List[str] = []
+            inner: Optional[Node] = None
+            for child in node.children:
+                if child.type == "decorator":
+                    tmp = _FileExtractionResult(rel_path)
+                    _collect_python_refs(child, source, tmp, "__dec__")
+                    dec_refs.extend(tmp.refs_by_symbol.get("__dec__", []))
+                elif child.type in ("class_definition", "function_definition"):
+                    inner = child
+            if inner is not None:
+                walk(inner, in_function=in_function, extra_refs=dec_refs)
+            return
+
+        if ntype == "class_definition":
+            name_node = node.child_by_field_name("name")
+            name = _node_text(name_node, source)
+            if name:
+                sym_id = f"{rel_path}::{name}"
+                res.add_symbol(sym_id, "class", name)
+                for r in (extra_refs or []):
+                    res.add_ref(sym_id, r)
+                supers = node.child_by_field_name("superclasses")
+                if supers is not None:
+                    _collect_python_refs(supers, source, res, sym_id)
+                body = node.child_by_field_name("body")
+                if body is not None:
+                    walk(body, in_function=False)
+            return
+
+        if ntype == "function_definition":
+            name_node = node.child_by_field_name("name")
+            name = _node_text(name_node, source)
+            if name:
+                sym_id = f"{rel_path}::{name}"
+                res.add_symbol(sym_id, "function", name)
+                for r in (extra_refs or []):
+                    res.add_ref(sym_id, r)
+                params = node.child_by_field_name("parameters")
+                if params is not None:
+                    for pchild in params.children:
+                        type_node = pchild.child_by_field_name("type")
+                        if type_node is not None:
+                            _collect_python_refs(type_node, source, res, sym_id)
+                ret_type = node.child_by_field_name("return_type")
+                if ret_type is not None:
+                    _collect_python_refs(ret_type, source, res, sym_id)
+                body = node.child_by_field_name("body")
+                if body is not None:
+                    _collect_python_refs(body, source, res, sym_id)
+                    walk(body, in_function=True)
+            return
+
+        if ntype == "import_statement":
+            for child in node.children:
+                if child.type == "dotted_name":
+                    mod = _node_text(child, source)
+                    add_import(mod, None, mod.split(".")[0])
+                elif child.type == "aliased_import":
+                    mod_node = child.child_by_field_name("name")
+                    alias_node = child.child_by_field_name("alias")
+                    mod = _node_text(mod_node, source)
+                    alias = _node_text(alias_node, source)
+                    add_import(mod, None, alias or mod.split(".")[0])
+            return
+
+        if ntype == "import_from_statement":
+            mod_node = node.child_by_field_name("module_name")
+            mod_spec = _node_text(mod_node, source)
+            after_import = False
+            for child in node.children:
+                if child == mod_node:
+                    continue
+                if not child.is_named and _node_text(child, source) == "import":
+                    after_import = True
+                    continue
+                if not after_import:
+                    continue
+                if child.type == "dotted_name":
+                    item = _node_text(child, source)
+                    add_import(mod_spec, item, item)
+                elif child.type == "aliased_import":
+                    item_node = child.child_by_field_name("name")
+                    alias_node = child.child_by_field_name("alias")
+                    item = _node_text(item_node, source)
+                    alias = _node_text(alias_node, source)
+                    add_import(mod_spec, item, alias or item)
+                elif child.type == "wildcard_import":
+                    add_import(mod_spec, "*", None)
+            return
+
+        if not in_function and ntype in ("assignment", "augmented_assignment"):
+            left = node.child_by_field_name("left")
+            right = node.child_by_field_name("right")
+            if left is not None and left.type == "identifier":
+                vname = _node_text(left, source)
+                if vname == "__all__" and right is not None:
+                    for item_child in right.children:
+                        if item_child.type == "string":
+                            exp_name = _strip_quotes(_node_text(item_child, source))
+                            if exp_name:
+                                exp_id = f"{rel_path}::export::{exp_name}"
+                                res.add_symbol(exp_id, "export", exp_name)
+                                res.add_ref(exp_id, exp_name)
+                elif vname and vname != "_":
+                    sym_id = f"{rel_path}::{vname}"
+                    res.add_symbol(sym_id, "variable", vname)
+                    type_node = node.child_by_field_name("type")
+                    if type_node is not None:
+                        _collect_python_refs(type_node, source, res, sym_id)
+                    if right is not None:
+                        _collect_python_refs(right, source, res, sym_id)
+            return
+
+        for child in node.children:
+            walk(child, in_function=in_function)
+
+    walk(root_node, in_function=False)
+    return res
+
+
+def _collect_jsts_refs(
+    node: Node,
+    source: bytes,
+    res: _FileExtractionResult,
+    scope_id: str,
+) -> None:
+    """Collect call, JSX component, type, and identifier references inside JS/TS CST."""
+    ntype = node.type
+    if ntype in (
+        "class_declaration",
+        "abstract_class_declaration",
+        "function_declaration",
+        "generator_function_declaration",
+        "method_definition",
+        "interface_declaration",
+        "type_alias_declaration",
+        "enum_declaration",
+    ):
+        return
+
+    if ntype == "call_expression":
+        fn_node = node.child_by_field_name("function")
+        if fn_node is not None:
+            if fn_node.type == "identifier":
+                name = _node_text(fn_node, source)
+                if name and name not in _JS_BUILTINS:
+                    res.add_ref(scope_id, name)
+            elif fn_node.type == "member_expression":
+                obj_node = fn_node.child_by_field_name("object")
+                prop_node = fn_node.child_by_field_name("property")
+                obj_name = _node_text(obj_node, source)
+                prop_name = _node_text(prop_node, source)
+                if obj_name and obj_name not in _JS_BUILTINS and "." not in obj_name:
+                    res.add_ref(scope_id, obj_name)
+                if prop_name and prop_name not in _JS_BUILTINS:
+                    res.add_ref(scope_id, prop_name)
+        args = node.child_by_field_name("arguments")
+        if args is not None:
+            _collect_jsts_refs(args, source, res, scope_id)
+        return
+
+    if ntype == "new_expression":
+        ctor = node.child_by_field_name("constructor")
+        if ctor is not None:
+            _collect_jsts_refs(ctor, source, res, scope_id)
+        args = node.child_by_field_name("arguments")
+        if args is not None:
+            _collect_jsts_refs(args, source, res, scope_id)
+        return
+
+    if ntype in ("jsx_self_closing_element", "jsx_opening_element"):
+        tag = node.child_by_field_name("name")
+        if tag is not None:
+            tag_name = _node_text(tag, source)
+            if tag_name and tag_name[0].isupper():
+                res.add_ref(scope_id, tag_name.split(".")[0])
+                if "." in tag_name:
+                    res.add_ref(scope_id, tag_name.split(".")[-1])
+        for child in node.children:
+            if child != tag:
+                _collect_jsts_refs(child, source, res, scope_id)
+        return
+
+    if ntype == "member_expression":
+        obj_node = node.child_by_field_name("object")
+        prop_node = node.child_by_field_name("property")
+        if obj_node is not None:
+            _collect_jsts_refs(obj_node, source, res, scope_id)
+        prop_name = _node_text(prop_node, source)
+        if prop_name and prop_name not in _JS_BUILTINS:
+            res.add_ref(scope_id, prop_name)
+        return
+
+    if ntype in ("identifier", "type_identifier", "shorthand_property_identifier"):
+        name = _node_text(node, source)
+        if name and name not in _JS_BUILTINS:
+            res.add_ref(scope_id, name)
+        return
+
+    if ntype in ("pair", "property_signature"):
+        val_node = node.child_by_field_name("value") or node.child_by_field_name("type")
+        if val_node is not None:
+            _collect_jsts_refs(val_node, source, res, scope_id)
+        return
+
+    for child in node.children:
+        _collect_jsts_refs(child, source, res, scope_id)
+
+
+def _extract_jsts_cst(
+    root_node: Node,
+    source: bytes,
+    rel_path: str,
+) -> _FileExtractionResult:
+    res = _FileExtractionResult(rel_path)
+    seen_import_ids: Set[str] = set()
+    seen_export_ids: Set[str] = set()
+
+    def add_import(mod_spec: str, imported_item: Optional[str], local_alias: Optional[str]) -> None:
+        if not mod_spec:
+            return
+        sym_id = f"{rel_path}::import::{mod_spec}"
+        if sym_id not in seen_import_ids:
+            seen_import_ids.add(sym_id)
+            res.add_symbol(sym_id, "import", mod_spec)
+            res.import_targets[sym_id] = (mod_spec, imported_item)
+        if local_alias:
+            res.import_aliases[local_alias] = imported_item or local_alias
+
+    def add_export(export_name: str, ref_target: Optional[str] = None) -> None:
+        if not export_name:
+            return
+        exp_id = f"{rel_path}::export::{export_name}"
+        if exp_id not in seen_export_ids:
+            seen_export_ids.add(exp_id)
+            res.add_symbol(exp_id, "export", export_name)
+        if ref_target:
+            res.add_ref(exp_id, ref_target)
+
+    def extract_require_spec(val_node: Optional[Node]) -> Optional[str]:
+        if val_node is None or val_node.type != "call_expression":
+            return None
+        fn = val_node.child_by_field_name("function")
+        if fn is None or _node_text(fn, source) != "require":
+            return None
+        args = val_node.child_by_field_name("arguments")
+        if args is None:
+            return None
+        for c in args.children:
+            if c.type == "string":
+                return _strip_quotes(_node_text(c, source))
+        return None
+
+    def walk(node: Node, in_function: bool = False, exported: bool = False) -> None:
+        ntype = node.type
+
+        if ntype == "export_statement":
+            src_node = node.child_by_field_name("source")
+            reexport_mod = _strip_quotes(_node_text(src_node, source)) if src_node else None
+            if reexport_mod:
+                add_import(reexport_mod, None, None)
+
+            decl_node = node.child_by_field_name("declaration")
+            if decl_node is not None:
+                walk(decl_node, in_function=in_function, exported=True)
+                return
+
+            has_default = any(not c.is_named and _node_text(c, source) == "default" for c in node.children)
+            handled_child = False
+            for child in node.children:
+                if child.type in (
+                    "class_declaration",
+                    "abstract_class_declaration",
+                    "function_declaration",
+                    "generator_function_declaration",
+                    "lexical_declaration",
+                    "variable_declaration",
+                    "interface_declaration",
+                    "type_alias_declaration",
+                    "enum_declaration",
+                ):
+                    walk(child, in_function=in_function, exported=True)
+                    handled_child = True
+                elif child.type == "export_clause":
+                    for spec in child.children:
+                        if spec.type == "export_specifier":
+                            orig = _node_text(spec.child_by_field_name("name"), source)
+                            alias = _node_text(spec.child_by_field_name("alias"), source)
+                            add_export(alias or orig, orig)
+                    handled_child = True
+
+            if has_default and not handled_child:
+                val = node.child_by_field_name("value")
+                if val is not None and val.type == "identifier":
+                    ident = _node_text(val, source)
+                    add_export(ident, ident)
+                else:
+                    for child in node.children:
+                        if child.is_named and child.type == "identifier":
+                            ident = _node_text(child, source)
+                            add_export(ident, ident)
+                            handled_child = True
+                            break
+                    if not handled_child:
+                        add_export("default", None)
+            return
+
+        if ntype in ("class_declaration", "abstract_class_declaration"):
+            name_node = node.child_by_field_name("name")
+            name = _node_text(name_node, source)
+            if name:
+                sym_id = f"{rel_path}::{name}"
+                res.add_symbol(sym_id, "class", name)
+                if exported:
+                    add_export(name, name)
+                for child in node.children:
+                    if child.type in ("class_heritage", "extends_clause", "implements_clause"):
+                        _collect_jsts_refs(child, source, res, sym_id)
+                body = node.child_by_field_name("body")
+                if body is not None:
+                    walk(body, in_function=False, exported=False)
+            return
+
+        if ntype in ("function_declaration", "generator_function_declaration"):
+            name_node = node.child_by_field_name("name")
+            name = _node_text(name_node, source)
+            if name:
+                sym_id = f"{rel_path}::{name}"
+                res.add_symbol(sym_id, "function", name)
+                if exported:
+                    add_export(name, name)
+                params = node.child_by_field_name("parameters")
+                if params is not None:
+                    _collect_jsts_refs(params, source, res, sym_id)
+                ret = node.child_by_field_name("return_type")
+                if ret is not None:
+                    _collect_jsts_refs(ret, source, res, sym_id)
+                body = node.child_by_field_name("body")
+                if body is not None:
+                    _collect_jsts_refs(body, source, res, sym_id)
+                    walk(body, in_function=True, exported=False)
+            return
+
+        if ntype == "method_definition":
+            name_node = node.child_by_field_name("name")
+            name = _node_text(name_node, source)
+            if name:
+                sym_id = f"{rel_path}::{name}"
+                res.add_symbol(sym_id, "function", name)
+                params = node.child_by_field_name("parameters")
+                if params is not None:
+                    _collect_jsts_refs(params, source, res, sym_id)
+                ret = node.child_by_field_name("return_type")
+                if ret is not None:
+                    _collect_jsts_refs(ret, source, res, sym_id)
+                body = node.child_by_field_name("body")
+                if body is not None:
+                    _collect_jsts_refs(body, source, res, sym_id)
+                    walk(body, in_function=True, exported=False)
+            return
+
+        if ntype in ("interface_declaration", "enum_declaration"):
+            name_node = node.child_by_field_name("name")
+            name = _node_text(name_node, source)
+            if name:
+                sym_id = f"{rel_path}::{name}"
+                res.add_symbol(sym_id, "class", name)
+                if exported:
+                    add_export(name, name)
+                body = node.child_by_field_name("body")
+                if body is not None:
+                    _collect_jsts_refs(body, source, res, sym_id)
+            return
+
+        if ntype == "type_alias_declaration":
+            name_node = node.child_by_field_name("name")
+            name = _node_text(name_node, source)
+            if name:
+                sym_id = f"{rel_path}::{name}"
+                res.add_symbol(sym_id, "variable", name)
+                if exported:
+                    add_export(name, name)
+                val = node.child_by_field_name("value")
+                if val is not None:
+                    _collect_jsts_refs(val, source, res, sym_id)
+            return
+
+        if not in_function and ntype in ("lexical_declaration", "variable_declaration"):
+            for child in node.children:
+                if child.type != "variable_declarator":
+                    continue
+                name_node = child.child_by_field_name("name")
+                val_node = child.child_by_field_name("value")
+                type_node = child.child_by_field_name("type")
+                req_spec = extract_require_spec(val_node)
+
+                if name_node is not None and name_node.type == "identifier":
+                    vname = _node_text(name_node, source)
+                    if req_spec:
+                        add_import(req_spec, None, vname)
+                    if val_node is not None and val_node.type in (
+                        "arrow_function",
+                        "function_expression",
+                        "function",
+                        "generator_function",
+                    ):
+                        sym_id = f"{rel_path}::{vname}"
+                        res.add_symbol(sym_id, "function", vname)
+                        if exported:
+                            add_export(vname, vname)
+                        _collect_jsts_refs(val_node, source, res, sym_id)
+                        body = val_node.child_by_field_name("body")
+                        if body is not None:
+                            walk(body, in_function=True, exported=False)
+                    elif vname:
+                        sym_id = f"{rel_path}::{vname}"
+                        res.add_symbol(sym_id, "variable", vname)
+                        if exported:
+                            add_export(vname, vname)
+                        if type_node is not None:
+                            _collect_jsts_refs(type_node, source, res, sym_id)
+                        if val_node is not None:
+                            _collect_jsts_refs(val_node, source, res, sym_id)
+                elif name_node is not None and name_node.type in ("object_pattern", "array_pattern"):
+                    for sub in name_node.children:
+                        if sub.type in ("identifier", "shorthand_property_identifier_pattern"):
+                            bname = _node_text(sub, source)
+                            if req_spec:
+                                add_import(req_spec, bname, bname)
+                            else:
+                                sym_id = f"{rel_path}::{bname}"
+                                res.add_symbol(sym_id, "variable", bname)
+                                if exported:
+                                    add_export(bname, bname)
+            return
+
+        if ntype == "import_statement":
+            src_node = node.child_by_field_name("source")
+            mod_spec = _strip_quotes(_node_text(src_node, source))
+            imported_items: List[Tuple[Optional[str], Optional[str]]] = []
+
+            def collect_import_clause(cnode: Node) -> None:
+                if cnode.type == "identifier":
+                    ident = _node_text(cnode, source)
+                    imported_items.append((ident, ident))
+                elif cnode.type == "import_specifier":
+                    orig = _node_text(cnode.child_by_field_name("name"), source)
+                    alias = _node_text(cnode.child_by_field_name("alias"), source)
+                    imported_items.append((orig, alias or orig))
+                elif cnode.type == "namespace_import":
+                    for nc in cnode.children:
+                        if nc.type == "identifier":
+                            ident = _node_text(nc, source)
+                            imported_items.append((None, ident))
+                else:
+                    for nc in cnode.children:
+                        collect_import_clause(nc)
+
+            for child in node.children:
+                if child.type == "import_clause":
+                    collect_import_clause(child)
+
+            if imported_items:
+                for orig, alias in imported_items:
+                    add_import(mod_spec, orig, alias)
             else:
-                file_symbols = scan_generic_file(root_path, file_path, relative_path)
-                
-            all_symbols.extend(file_symbols)
-            
-    # Deduplicate symbols by ID, adding index suffix if name collision occurs
-    unique_symbols = []
-    seen_ids = set()
-    for s in all_symbols:
+                add_import(mod_spec, None, None)
+            return
+
+        if not in_function and ntype == "assignment_expression":
+            left = node.child_by_field_name("left")
+            right = node.child_by_field_name("right")
+            left_text = _node_text(left, source)
+            if left_text == "module.exports" and right is not None:
+                if right.type == "identifier":
+                    ident = _node_text(right, source)
+                    add_export(ident, ident)
+                elif right.type == "object":
+                    for oc in right.children:
+                        if oc.type == "shorthand_property_identifier":
+                            ident = _node_text(oc, source)
+                            add_export(ident, ident)
+                        elif oc.type == "pair":
+                            key_n = oc.child_by_field_name("key")
+                            val_n = oc.child_by_field_name("value")
+                            kname = _node_text(key_n, source)
+                            vname = _node_text(val_n, source) if val_n and val_n.type == "identifier" else None
+                            add_export(kname, vname)
+                return
+            if left_text.startswith("exports."):
+                exp_name = left_text.split(".", 1)[1]
+                vname = _node_text(right, source) if right and right.type == "identifier" else None
+                add_export(exp_name, vname)
+                return
+
+        for child in node.children:
+            walk(child, in_function=in_function, exported=False)
+
+    walk(root_node, in_function=False, exported=False)
+    return res
+
+
+def _parse_file(file_path: str, rel_path: str, ext: str) -> _FileExtractionResult:
+    try:
+        with open(file_path, "rb") as f:
+            source = f.read()
+    except OSError:
+        return _FileExtractionResult(rel_path)
+
+    if ext == ".py":
+        parser = Parser(_PY_LANGUAGE)
+        tree = parser.parse(source)
+        return _extract_python_cst(tree.root_node, source, rel_path)
+    if ext in (".js", ".jsx", ".mjs", ".cjs"):
+        parser = Parser(_JS_LANGUAGE)
+        tree = parser.parse(source)
+        return _extract_jsts_cst(tree.root_node, source, rel_path)
+    if ext in (".ts", ".mts", ".cts"):
+        parser = Parser(_TS_LANGUAGE)
+        tree = parser.parse(source)
+        return _extract_jsts_cst(tree.root_node, source, rel_path)
+    if ext == ".tsx":
+        parser = Parser(_TSX_LANGUAGE)
+        tree = parser.parse(source)
+        return _extract_jsts_cst(tree.root_node, source, rel_path)
+
+    res = _FileExtractionResult(rel_path)
+    res.add_symbol(f"{rel_path}::file", "export", os.path.basename(rel_path))
+    return res
+
+
+def _resolve_module_file(
+    from_file: str,
+    mod_spec: str,
+    all_files: Set[str],
+) -> Optional[str]:
+    if not mod_spec:
+        return None
+    from_dir = posixpath.dirname(from_file)
+
+    # JS/TS relative import (e.g. './calc', '../lib/helper')
+    if mod_spec.startswith(".") and "/" in mod_spec:
+        base = posixpath.normpath(posixpath.join(from_dir, mod_spec))
+        candidates = [base] + [
+            f"{base}{ext}"
+            for ext in (".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".py")
+        ] + [
+            f"{base}/index{ext}"
+            for ext in (".ts", ".tsx", ".js", ".jsx")
+        ]
+        for cand in candidates:
+            if cand in all_files:
+                return cand
+
+    # Python relative import (e.g. '.utils', '..pkg.mod')
+    if mod_spec.startswith("."):
+        dots = 0
+        while dots < len(mod_spec) and mod_spec[dots] == ".":
+            dots += 1
+        rest = mod_spec[dots:].replace(".", "/")
+        base_dir = from_dir
+        for _ in range(max(0, dots - 1)):
+            base_dir = posixpath.dirname(base_dir)
+        base = posixpath.normpath(posixpath.join(base_dir, rest)) if rest else base_dir
+        for cand in (f"{base}.py", f"{base}/__init__.py", base):
+            norm_cand = cand.lstrip("./")
+            if norm_cand in all_files:
+                return norm_cand
+
+    # Python dotted module import (e.g. 'pkg.mod')
+    mod_path = mod_spec.replace(".", "/")
+    for cand in (f"{mod_path}.py", f"{mod_path}/__init__.py"):
+        if cand in all_files:
+            return cand
+    return None
+
+
+def _deduplicate_symbols(raw_symbols: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
+    unique: List[Dict[str, Any]] = []
+    seen_ids: Set[str] = set()
+    for s in raw_symbols:
         sid = s["id"]
         if sid in seen_ids:
             counter = 2
@@ -245,28 +882,325 @@ def scan_workspace(root_path: str) -> List[Dict[str, Any]]:
                 counter += 1
                 candidate = f"{sid}#{counter}"
             s["id"] = candidate
-            sid = candidate
-        seen_ids.add(sid)
-        unique_symbols.append(s)
+        seen_ids.add(s["id"])
+        unique.append(s)
+    return unique
+
+
+def _resolve_dependencies(
+    file_results: List[_FileExtractionResult],
+    all_files: Set[str],
+    existing_symbols: Optional[List[Dict[str, Any]]] = None,
+) -> List[Dict[str, Any]]:
+    raw_symbols: List[Dict[str, Any]] = []
+    refs_map: Dict[str, List[str]] = {}
+    aliases_by_file: Dict[str, Dict[str, str]] = {}
+    import_targets_by_file: Dict[str, Dict[str, Tuple[str, Optional[str]]]] = {}
 
-    # Resolve simple dependencies between symbols based on names
-    # Create lookup map of all defined symbols
-    defined_symbols = {}
+    for fr in file_results:
+        raw_symbols.extend(fr.symbols)
+        refs_map.update(fr.refs_by_symbol)
+        aliases_by_file[fr.rel_path] = fr.import_aliases
+        import_targets_by_file[fr.rel_path] = fr.import_targets
+
+    unique_symbols = _deduplicate_symbols(raw_symbols)
+
+    # Combine newly parsed symbols with unchanged workspace symbols for edge resolution
+    lookup_pool: List[Dict[str, Any]] = list(unique_symbols)
+    if existing_symbols:
+        scanned_ids = {s["id"] for s in unique_symbols}
+        for es in existing_symbols:
+            if es.get("id") and es["id"] not in scanned_ids:
+                lookup_pool.append(es)
+
+    by_file_and_name: Dict[Tuple[str, str], str] = {}
+    by_name: Dict[str, List[str]] = {}
+    by_file: Dict[str, List[Dict[str, Any]]] = {}
+
+    for s in lookup_pool:
+        fpath = s.get("file_path") or s.get("filePath") or ""
+        by_file.setdefault(fpath, []).append(s)
+        if s["kind"] not in ("import", "export"):
+            by_file_and_name.setdefault((fpath, s["name"]), s["id"])
+            by_name.setdefault(s["name"], [])
+            if s["id"] not in by_name[s["name"]]:
+                by_name[s["name"]].append(s["id"])
+
+    imported_files_by_file: Dict[str, List[str]] = {}
     for s in unique_symbols:
-        if s["kind"] not in ["import"]:
-            # Map symbol name to its ID
-            defined_symbols[s["name"]] = s["id"]
-            
-    # Connect imports/functions to defined symbols if they share a name
+        fpath = s["file_path"]
+        if s["kind"] == "import":
+            mod_spec, item_name = import_targets_by_file.get(fpath, {}).get(
+                s["id"], (s["name"], None)
+            )
+            target_file = _resolve_module_file(fpath, mod_spec, all_files)
+            if target_file is None and item_name and item_name != "*":
+                sub_spec = (
+                    f"{mod_spec}{item_name}"
+                    if mod_spec.endswith(".")
+                    else f"{mod_spec}.{item_name}"
+                )
+                target_file = _resolve_module_file(fpath, sub_spec, all_files)
+            if target_file:
+                imported_files_by_file.setdefault(fpath, [])
+                if target_file not in imported_files_by_file[fpath]:
+                    imported_files_by_file[fpath].append(target_file)
+                if item_name and (target_file, item_name) in by_file_and_name:
+                    tid = by_file_and_name[(target_file, item_name)]
+                    if tid not in s["depends_on"]:
+                        s["depends_on"].append(tid)
+                else:
+                    for ts in by_file.get(target_file, []):
+                        if ts["kind"] not in ("import", "export") and ts["id"] not in s["depends_on"]:
+                            s["depends_on"].append(ts["id"])
+                            break
+            else:
+                fallback_name = item_name or mod_spec.split(".")[-1].split("/")[-1]
+                for tid in by_name.get(fallback_name, []):
+                    if tid != s["id"] and tid not in s["depends_on"]:
+                        s["depends_on"].append(tid)
+
     for s in unique_symbols:
         if s["kind"] == "import":
-            imported_name = s["name"].split(".")[-1] # take last part
-            if imported_name in defined_symbols:
-                target_id = defined_symbols[imported_name]
-                if target_id not in s["depends_on"]:
-                    s["depends_on"].append(target_id)
-        # SPEC.md Section 9 camelCase aliases
-        s["filePath"] = s["file_path"]
+            s["dependsOn"] = s["depends_on"]
+            s["filePath"] = s["file_path"]
+            continue
+
+        sid = s["id"]
+        fpath = s["file_path"]
+        file_aliases = aliases_by_file.get(fpath, {})
+        imported_files = imported_files_by_file.get(fpath, [])
+
+        for ref in refs_map.get(sid, []):
+            resolved_name = file_aliases.get(ref, ref)
+            if resolved_name == s["name"] and (fpath, resolved_name) in by_file_and_name:
+                if by_file_and_name[(fpath, resolved_name)] == sid:
+                    continue
+
+            target_id: Optional[str] = None
+            for imp_file in imported_files:
+                cand = by_file_and_name.get((imp_file, resolved_name))
+                if cand and cand != sid:
+                    target_id = cand
+                    break
+
+            if target_id is None:
+                cand = by_file_and_name.get((fpath, resolved_name))
+                if cand and cand != sid:
+                    target_id = cand
+
+            if target_id is None:
+                cands = [c for c in by_name.get(resolved_name, []) if c != sid]
+                if cands:
+                    target_id = cands[0]
+
+            if target_id and target_id not in s["depends_on"]:
+                s["depends_on"].append(target_id)
+
         s["dependsOn"] = s["depends_on"]
-                
+        s["filePath"] = s["file_path"]
+
     return unique_symbols
+
+
+def _discover_workspace_files(root_path: str) -> List[Tuple[str, str, str]]:
+    """Return sorted list of (rel_path, abs_path, ext) for all eligible files."""
+    abs_root = os.path.abspath(root_path)
+    discovered: List[Tuple[str, str, str]] = []
+    for root, dirs, files in os.walk(abs_root, followlinks=False):
+        dirs[:] = sorted(
+            d
+            for d in dirs
+            if d not in IGNORED_DIRS
+            and not d.startswith(".")
+            and not os.path.islink(os.path.join(root, d))
+        )
+        for fname in sorted(files):
+            abs_file = os.path.join(root, fname)
+            if os.path.islink(abs_file):
+                continue
+            rel_path = get_relative_path(abs_root, abs_file)
+            if is_ignored_relative_path(rel_path):
+                continue
+            _, ext = os.path.splitext(fname)
+            discovered.append((rel_path, abs_file, ext.lower()))
+    return discovered
+
+
+def scan_workspace(root_path: str) -> List[Dict[str, Any]]:
+    """Walk the workspace, parse files with Tree-sitter, and resolve symbol dependencies."""
+    files = _discover_workspace_files(root_path)
+    all_rel_files = {rel for rel, _, _ in files}
+    results = [_parse_file(abs_file, rel, ext) for rel, abs_file, ext in files]
+    return _resolve_dependencies(results, all_rel_files)
+
+
+def scan_workspace_incremental(
+    root_path: str,
+    existing_hashes: Dict[str, str],
+    existing_symbols: Optional[List[Dict[str, Any]]] = None,
+) -> Dict[str, Any]:
+    """Incrementally scan only files whose SHA-256 hash changed or are newly added."""
+    norm_existing = {k.replace("\\", "/"): v for k, v in (existing_hashes or {}).items()}
+    files = _discover_workspace_files(root_path)
+    all_rel_files = {rel for rel, _, _ in files}
+
+    updated_hashes: Dict[str, str] = {}
+    scanned_files: List[str] = []
+    skipped_files: List[str] = []
+    parsed_results: List[_FileExtractionResult] = []
+
+    for rel, abs_file, ext in files:
+        try:
+            sha = compute_file_sha256(abs_file)
+        except OSError:
+            continue
+        updated_hashes[rel] = sha
+        if norm_existing.get(rel) == sha:
+            skipped_files.append(rel)
+        else:
+            scanned_files.append(rel)
+            parsed_results.append(_parse_file(abs_file, rel, ext))
+
+    removed_files = sorted(set(norm_existing.keys()) - all_rel_files)
+
+    active_existing: Optional[List[Dict[str, Any]]] = None
+    if existing_symbols is not None:
+        changed_or_removed = set(scanned_files) | set(removed_files)
+        active_existing = [
+            s
+            for s in existing_symbols
+            if (s.get("file_path") or s.get("filePath") or "") not in changed_or_removed
+        ]
+
+    resolved_symbols = _resolve_dependencies(
+        parsed_results, all_rel_files, existing_symbols=active_existing
+    )
+
+    symbols_by_file: Dict[str, List[Dict[str, Any]]] = {rel: [] for rel in scanned_files}
+    for sym in resolved_symbols:
+        symbols_by_file.setdefault(sym["file_path"], []).append(sym)
+
+    return {
+        "symbols_by_file": symbols_by_file,
+        "removed_files": removed_files,
+        "updated_hashes": updated_hashes,
+        "all_symbols": resolved_symbols,
+        "skipped_files": skipped_files,
+        "scanned_files": scanned_files,
+    }
+
+
+class WorkspaceWatcher:
+    """Debounced watchdog observer that tracks workspace file changes without handle leaks."""
+
+    def __init__(
+        self,
+        root_path: str,
+        on_files_changed: Callable[[List[str]], None],
+        debounce_seconds: float = 0.4,
+    ):
+        self.root_path = os.path.abspath(root_path)
+        self.on_files_changed = on_files_changed
+        self.debounce_seconds = debounce_seconds
+        self._lock = threading.Lock()
+        self._pending_paths: Set[str] = set()
+        self._timer: Optional[threading.Timer] = None
+        self._observer: Optional[Observer] = None
+        self._stopped = False
+
+    @property
+    def is_running(self) -> bool:
+        with self._lock:
+            return self._observer is not None and not self._stopped
+
+    def _to_eligible_rel(self, path: str) -> Optional[str]:
+        if not path:
+            return None
+        try:
+            rel = get_relative_path(self.root_path, os.path.abspath(path))
+        except ValueError:
+            return None
+        if is_ignored_relative_path(rel):
+            return None
+        return rel
+
+    def _enqueue_path(self, path: str) -> None:
+        rel = self._to_eligible_rel(path)
+        if not rel:
+            return
+        with self._lock:
+            if self._stopped:
+                return
+            self._pending_paths.add(rel)
+            if self._timer is not None:
+                self._timer.cancel()
+            timer = threading.Timer(self.debounce_seconds, self._flush)
+            timer.daemon = True
+            self._timer = timer
+            timer.start()
+
+    def _flush(self) -> None:
+        with self._lock:
+            if self._stopped or not self._pending_paths:
+                self._timer = None
+                return
+            changed = sorted(self._pending_paths)
+            self._pending_paths.clear()
+            self._timer = None
+        try:
+            self.on_files_changed(changed)
+        except Exception:
+            pass
+
+    def start(self) -> None:
+        with self._lock:
+            if self._observer is not None and not self._stopped:
+                return
+            self._stopped = False
+            watcher_ref = self
+
+            class _Handler(FileSystemEventHandler):
+                def on_created(self, event: FileSystemEvent) -> None:
+                    if not event.is_directory:
+                        watcher_ref._enqueue_path(event.src_path)
+
+                def on_modified(self, event: FileSystemEvent) -> None:
+                    if not event.is_directory:
+                        watcher_ref._enqueue_path(event.src_path)
+
+                def on_deleted(self, event: FileSystemEvent) -> None:
+                    if not event.is_directory:
+                        watcher_ref._enqueue_path(event.src_path)
+
+                def on_moved(self, event: FileSystemEvent) -> None:
+                    if not event.is_directory:
+                        watcher_ref._enqueue_path(event.src_path)
+                        dest = getattr(event, "dest_path", None)
+                        if dest:
+                            watcher_ref._enqueue_path(dest)
+
+            observer = Observer()
+            observer.schedule(_Handler(), self.root_path, recursive=True)
+            observer.start()
+            self._observer = observer
+
+    def stop(self, timeout: float = 3.0) -> None:
+        with self._lock:
+            self._stopped = True
+            if self._timer is not None:
+                self._timer.cancel()
+                self._timer = None
+            self._pending_paths.clear()
+            obs = self._observer
+            self._observer = None
+
+        if obs is not None:
+            try:
+                obs.stop()
+            except Exception:
+                pass
+            try:
+                obs.join(timeout=timeout)
+            except Exception:
+                pass
```

### `engine/tool_runtime.py`

```diff
diff --git a/engine/tool_runtime.py b/engine/tool_runtime.py
index 4bcf400..08c7103 100644
--- a/engine/tool_runtime.py
+++ b/engine/tool_runtime.py
@@ -1,12 +1,91 @@
+import difflib
 import os
 import uuid
-import difflib
-from datetime import datetime, timezone, timedelta
-from typing import Dict, Any, Optional
+from datetime import datetime, timedelta, timezone
+from typing import Any, Dict, List, Optional, Set
 
 # In-memory store for pending edit previews: {preview_id: preview_data}
 pending_previews: Dict[str, Dict[str, Any]] = {}
 
+_IGNORED_DIRS: Set[str] = {
+    ".git",
+    ".intellego",
+    "__pycache__",
+    "node_modules",
+    ".venv",
+    "venv",
+    "env",
+    "dist",
+    "build",
+    "out",
+    ".next",
+    ".vite",
+    "graphify-out",
+}
+
+_BINARY_EXTS: Set[str] = {
+    ".pyc",
+    ".pyo",
+    ".pyd",
+    ".png",
+    ".jpg",
+    ".jpeg",
+    ".gif",
+    ".ico",
+    ".pdf",
+    ".zip",
+    ".tar",
+    ".gz",
+    ".exe",
+    ".dll",
+    ".so",
+    ".dylib",
+    ".woff",
+    ".woff2",
+    ".eot",
+    ".ttf",
+    ".db",
+    ".db-wal",
+    ".db-shm",
+    ".sqlite",
+    ".bin",
+    ".obj",
+    ".class",
+}
+
+
+def _resolve_candidate_path(abs_root: str, target_path: str) -> str:
+    clean_target = str(target_path).strip()
+    if clean_target.startswith("\\\\") or clean_target.startswith("//"):
+        raise ValueError(
+            f"Path traversal detected: UNC/network path '{target_path}' is outside workspace root."
+        )
+
+    is_absolute_drive = os.path.isabs(clean_target) and (
+        len(clean_target) >= 2 and clean_target[1] == ":"
+    )
+    if not is_absolute_drive and not (os.name != "nt" and os.path.isabs(clean_target)):
+        clean_rel = clean_target.lstrip("/\\")
+        return os.path.abspath(os.path.join(abs_root, clean_rel))
+    return os.path.abspath(clean_target)
+
+
+def _assert_within_root(abs_root: str, abs_target: str, raw_target: str, root_path: str) -> None:
+    real_root = os.path.realpath(abs_root)
+    real_target = os.path.realpath(abs_target)
+    for root_cand, target_cand in ((abs_root, abs_target), (real_root, real_target)):
+        try:
+            common = os.path.commonpath([root_cand, target_cand])
+        except ValueError:
+            raise ValueError(
+                f"Path traversal detected: target path '{raw_target}' is on a different drive than workspace root '{root_path}'"
+            )
+        if os.path.normcase(common) != os.path.normcase(root_cand):
+            raise ValueError(
+                f"Path traversal detected: target path '{raw_target}' is outside workspace root '{root_path}'"
+            )
+
+
 def validate_workspace_path(root_path: str, target_path: str) -> str:
     """Validate that target_path resolves strictly within root_path and return its absolute path.
     Raises ValueError if outside root_path or if target is a directory.
@@ -15,49 +94,43 @@ def validate_workspace_path(root_path: str, target_path: str) -> str:
         raise ValueError("Target file path cannot be empty.")
 
     abs_root = os.path.abspath(root_path)
-    clean_target = str(target_path).strip()
-
-    # Target path can be relative or absolute.
-    # On Windows or POSIX, strip leading slashes if not a drive-letter absolute path to avoid jumping to drive root.
-    is_absolute_drive = os.path.isabs(clean_target) and (len(clean_target) >= 2 and clean_target[1] == ":")
-    if not is_absolute_drive and not (os.name != "nt" and os.path.isabs(clean_target)):
-        clean_rel = clean_target.lstrip("/\\")
-        abs_target = os.path.abspath(os.path.join(abs_root, clean_rel))
-    else:
-        abs_target = os.path.abspath(clean_target)
-        
-    # Check that abs_target starts with abs_root, using normcase for case-insensitive platforms
-    try:
-        common = os.path.commonpath([abs_root, abs_target])
-    except ValueError:
-        raise ValueError(f"Path traversal detected: target path '{target_path}' is on a different drive than workspace root '{root_path}'")
-
-    if os.path.normcase(common) != os.path.normcase(abs_root):
-        raise ValueError(f"Path traversal detected: target path '{target_path}' is outside workspace root '{root_path}'")
+    abs_target = _resolve_candidate_path(abs_root, target_path)
+    _assert_within_root(abs_root, abs_target, target_path, root_path)
 
     if os.path.normcase(abs_target) == os.path.normcase(abs_root):
-        raise ValueError(f"Target path '{target_path}' resolves to the workspace root directory, not a file.")
+        raise ValueError(
+            f"Target path '{target_path}' resolves to the workspace root directory, not a file."
+        )
 
     if os.path.exists(abs_target) and os.path.isdir(abs_target):
         raise ValueError(f"Target path '{target_path}' is a directory, not a file.")
-        
+
     return abs_target
 
-def generate_unified_diff(file_path_rel: str, original_content: str, proposed_content: str) -> str:
+
+def generate_unified_diff(
+    file_path_rel: str, original_content: str, proposed_content: str
+) -> str:
     """Generate a clean unified diff string."""
     original_lines = original_content.splitlines()
     proposed_lines = proposed_content.splitlines()
-    
+
     diff = difflib.unified_diff(
         original_lines,
         proposed_lines,
         fromfile=f"a/{file_path_rel}",
         tofile=f"b/{file_path_rel}",
-        lineterm=""
+        lineterm="",
     )
     return "\n".join(diff)
 
-def create_edit_preview(workspace_root: str, file_path_rel: str, proposed_content: str, operation: str = "replace") -> Dict[str, Any]:
+
+def create_edit_preview(
+    workspace_root: str,
+    file_path_rel: str,
+    proposed_content: str,
+    operation: str = "replace",
+) -> Dict[str, Any]:
     """Create a pending edit preview and store it in memory with 1-hour TTL. Returns the EditPreview dict."""
     try:
         abs_path = validate_workspace_path(workspace_root, file_path_rel)
@@ -72,9 +145,8 @@ def create_edit_preview(workspace_root: str, file_path_rel: str, proposed_conten
         except Exception as e:
             original_content = f"<Error reading file: {e}>"
 
-    # Generate the diff
     diff_text = generate_unified_diff(file_path_rel, original_content, proposed_content)
-    
+
     preview_id = str(uuid.uuid4())
     now = datetime.now(timezone.utc)
     expires_at = now + timedelta(hours=1)
@@ -87,29 +159,28 @@ def create_edit_preview(workspace_root: str, file_path_rel: str, proposed_conten
         "proposed_content": proposed_content,
         "createdAt": now.isoformat(),
         "expiresAt": expires_at.isoformat(),
-        "requiresApproval": True
+        "requiresApproval": True,
     }
-    
-    # Store in memory
+
     pending_previews[preview_id] = {
         "workspace_root": workspace_root,
         "file_path_abs": abs_path,
         "proposed_content": proposed_content,
         "operation": operation,
         "expires_at": expires_at,
-        "preview_data": preview_data
+        "preview_data": preview_data,
     }
-    
+
     return preview_data
 
+
 def apply_edit(preview_id: str) -> Dict[str, Any]:
     """Apply a pending edit preview, writing the changes to disk."""
     if preview_id not in pending_previews:
         return {"success": False, "error": f"Preview ID '{preview_id}' not found or expired."}
-        
+
     edit_info = pending_previews[preview_id]
-    
-    # Verify preview is unexpired (SPEC.md Section 8 & 10)
+
     if "expires_at" in edit_info and datetime.now(timezone.utc) > edit_info["expires_at"]:
         del pending_previews[preview_id]
         return {"success": False, "error": f"Preview ID '{preview_id}' has expired."}
@@ -117,7 +188,7 @@ def apply_edit(preview_id: str) -> Dict[str, Any]:
     abs_path = edit_info["file_path_abs"]
     proposed_content = edit_info["proposed_content"]
     operation = edit_info.get("operation", "replace")
-    
+
     try:
         if operation == "delete":
             if os.path.exists(abs_path):
@@ -125,30 +196,173 @@ def apply_edit(preview_id: str) -> Dict[str, Any]:
             del pending_previews[preview_id]
             return {"success": True, "message": f"Successfully deleted {abs_path}"}
 
-        # Create directories if they do not exist
         os.makedirs(os.path.dirname(abs_path), exist_ok=True)
-        
-        # Write to disk
+
         with open(abs_path, "w", encoding="utf-8") as f:
             f.write(proposed_content)
-            
-        # Clean up
+
         del pending_previews[preview_id]
         return {"success": True, "message": f"Successfully applied changes to {abs_path}"}
     except Exception as e:
         return {"success": False, "error": f"Failed to write file: {e}"}
 
+
 def get_preview(preview_id: str) -> Optional[Dict[str, Any]]:
     """Retrieve details of a pending preview."""
     if preview_id in pending_previews:
         return pending_previews[preview_id]["preview_data"]
     return None
 
-def clear_previews(workspace_root: Optional[str] = None):
+
+def clear_previews(workspace_root: Optional[str] = None) -> None:
     """Clear pending edit previews for a workspace or all."""
     global pending_previews
     if workspace_root:
         abs_root = os.path.abspath(workspace_root)
-        pending_previews = {k: v for k, v in pending_previews.items() if os.path.normcase(v.get("workspace_root", "")) != os.path.normcase(abs_root)}
+        pending_previews = {
+            k: v
+            for k, v in pending_previews.items()
+            if os.path.normcase(v.get("workspace_root", "")) != os.path.normcase(abs_root)
+        }
     else:
         pending_previews.clear()
+
+
+def _is_binary_file(file_path: str) -> bool:
+    _, ext = os.path.splitext(file_path)
+    if ext.lower() in _BINARY_EXTS:
+        return True
+    try:
+        with open(file_path, "rb") as f:
+            chunk = f.read(4096)
+        return b"\x00" in chunk
+    except OSError:
+        return True
+
+
+def _search_single_file(
+    abs_root: str,
+    abs_file: str,
+    query_lower: str,
+    results: List[Dict[str, Any]],
+    max_results: int,
+) -> None:
+    if len(results) >= max_results:
+        return
+    try:
+        validated = validate_workspace_path(abs_root, abs_file)
+    except ValueError:
+        return
+    if not os.path.isfile(validated):
+        return
+    try:
+        if os.path.getsize(validated) > 2_000_000:
+            return
+    except OSError:
+        return
+    if _is_binary_file(validated):
+        return
+
+    rel_path = os.path.relpath(validated, abs_root).replace("\\", "/")
+    try:
+        with open(validated, "r", encoding="utf-8", errors="ignore") as f:
+            for line_num, line in enumerate(f, start=1):
+                if query_lower in line.lower():
+                    results.append(
+                        {
+                            "filePath": rel_path,
+                            "line": line_num,
+                            "snippet": line.strip()[:240],
+                        }
+                    )
+                    if len(results) >= max_results:
+                        return
+    except OSError:
+        return
+
+
+def search_workspace(
+    workspace_root: str,
+    query: str,
+    max_results: int = 25,
+    subpath: Optional[str] = None,
+) -> List[Dict[str, Any]]:
+    """Strictly workspace-jailed read-only text search across non-ignored text files."""
+    if not workspace_root or not os.path.isdir(workspace_root):
+        raise ValueError("Invalid workspace root directory.")
+    clean_query = "" if query is None else str(query).strip()
+    if not clean_query:
+        raise ValueError("Search query cannot be empty.")
+
+    abs_root = os.path.abspath(workspace_root)
+    search_root = abs_root
+    if subpath is not None and str(subpath).strip():
+        candidate = _resolve_candidate_path(abs_root, str(subpath))
+        _assert_within_root(abs_root, candidate, str(subpath), workspace_root)
+        search_root = candidate
+
+    limit = max(1, int(max_results))
+    query_lower = clean_query.lower()
+    results: List[Dict[str, Any]] = []
+
+    if os.path.isfile(search_root):
+        _search_single_file(abs_root, search_root, query_lower, results, limit)
+        return results
+
+    if not os.path.isdir(search_root):
+        return results
+
+    for root, dirs, files in os.walk(search_root, followlinks=False):
+        dirs[:] = sorted(
+            d
+            for d in dirs
+            if d not in _IGNORED_DIRS
+            and not d.startswith(".")
+            and not os.path.islink(os.path.join(root, d))
+        )
+        for fname in sorted(files):
+            if fname.startswith("."):
+                continue
+            full_path = os.path.join(root, fname)
+            if os.path.islink(full_path):
+                continue
+            _search_single_file(abs_root, full_path, query_lower, results, limit)
+            if len(results) >= limit:
+                return results
+
+    return results
+
+
+def read_file_slice(
+    workspace_root: str,
+    file_path_rel: str,
+    start_line: int = 1,
+    end_line: int = 120,
+) -> Dict[str, Any]:
+    """Read a bounded 1-indexed line slice from a workspace-contained text file."""
+    abs_root = os.path.abspath(workspace_root)
+    abs_path = validate_workspace_path(workspace_root, file_path_rel)
+
+    if not os.path.isfile(abs_path):
+        raise FileNotFoundError(f"File not found inside workspace: '{file_path_rel}'")
+    if _is_binary_file(abs_path):
+        raise ValueError(f"Cannot read binary file '{file_path_rel}'.")
+
+    start = max(1, int(start_line))
+    end = max(start, int(end_line))
+
+    with open(abs_path, "r", encoding="utf-8", errors="ignore") as f:
+        lines = f.read().splitlines()
+
+    total_lines = len(lines)
+    sliced = lines[start - 1 : end]
+    actual_end = min(end, total_lines) if total_lines >= start else start - 1
+    rel_path = os.path.relpath(abs_path, abs_root).replace("\\", "/")
+
+    return {
+        "filePath": rel_path,
+        "startLine": start,
+        "endLine": actual_end,
+        "totalLines": total_lines,
+        "content": "\n".join(sliced),
+    }
```

### `engine/agent.py`

```diff
diff --git a/engine/agent.py b/engine/agent.py
index 3bb3053..2f5f759 100644
--- a/engine/agent.py
+++ b/engine/agent.py
@@ -1,8 +1,15 @@
+import asyncio
+import json
 import os
-import httpx
 import re
-from typing import AsyncGenerator, Dict, Any, List, Optional
-from dotenv import load_dotenv, find_dotenv
+from typing import Any, AsyncGenerator, Dict, List, Optional, TypedDict
+
+import httpx
+from dotenv import find_dotenv, load_dotenv
+from langchain_core.runnables import RunnableConfig
+from langgraph.graph import END, StateGraph
+
+import tool_runtime
 
 load_dotenv(find_dotenv())
 
@@ -10,165 +17,804 @@ NEMOTRON_API_KEY = os.getenv("NEMOTRON_API_KEY") or os.getenv("NVIDIA_API_KEY")
 API_URL = os.getenv("NVIDIA_API_URL", "https://integrate.api.nvidia.com/v1/chat/completions")
 MODEL_NAME = os.getenv("NEMOTRON_MODEL", "nvidia/nemotron-3.5-lightning-30b-a3b")
 
+MAX_RETRIES = 3
+RETRY_BACKOFF_BASE = 0.5
+REQUEST_TIMEOUT_SECONDS = 90.0
+
+_PROPOSED_CHANGE_RE = re.compile(
+    r'<proposed_change[^>]*\bfile=["\']([^"\']+)["\'][^>]*>(.*?)</proposed_change>',
+    re.DOTALL | re.IGNORECASE,
+)
+
+_EDIT_VERB_RE = re.compile(
+    r"\b(create|write|make|add|build|edit|update|modify|fix|refactor|implement|patch|change|generate)\b",
+    re.IGNORECASE,
+)
+
+_QUESTION_PREFIXES = ("how ", "what ", "why ", "where ", "who ", "explain ", "describe ")
+
+_FILENAME_RE = re.compile(
+    r'(?:^|[\s`"\'])((?:\.\.[/\\])+[\w./\\-]+\.[A-Za-z0-9]{1,8}|(?:/|\\|[A-Za-z]:[/\\])[\w./\\-]+\.[A-Za-z0-9]{1,8}|[\w-]+(?:[/\\][\w.-]+)*\.[A-Za-z]{1,8})(?=$|[\s`"\',:;!?)\]])'
+)
+
+_COMMON_STOP_TERMS = {
+    "the", "and", "for", "with", "this", "that", "from", "into", "what", "where",
+    "which", "when", "how", "does", "file", "code", "function", "class", "create",
+    "write", "make", "add", "build", "edit", "update", "modify", "please", "hello",
+    "intellego", "workspace", "about", "explain", "show", "test",
+}
+
+
+class NemotronAPIError(Exception):
+    """Structured error raised when NVIDIA Nemotron Build API fails after retries."""
+
+    def __init__(self, code: str, detail: str, status_code: Optional[int] = None):
+        super().__init__(detail)
+        self.code = code
+        self.detail = detail
+        self.status_code = status_code
+
+
+class AgentState(TypedDict):
+    messages: List[Dict[str, str]]
+    user_query: str
+    context_text: str
+    context_meta: Dict[str, Any]
+    root_path: Optional[str]
+    plan: str
+    code_draft: str
+    review_verdict: str
+    review_feedback: str
+    revision_count: int
+    approved: bool
+    final_response: str
+    proposed_changes: List[Dict[str, str]]
+
+
 def parse_proposed_changes(text: str) -> List[Dict[str, str]]:
-    """Parse XML-like proposed change blocks from agent text.
-    Format:
-    <proposed_change file="relative/path">
-    content
-    </proposed_change>
-    """
-    pattern = re.compile(r'<proposed_change[^>]*\bfile=["\']([^"\']+)["\'][^>]*>(.*?)</proposed_change>', re.DOTALL | re.IGNORECASE)
-    matches = pattern.findall(text)
-    
-    changes = []
+    """Parse XML-like proposed change blocks from agent text."""
+    if not text:
+        return []
+    matches = _PROPOSED_CHANGE_RE.findall(text)
+    changes: List[Dict[str, str]] = []
     for filepath, content in matches:
-        # Strip leading/trailing newlines that might be added by formatting
         clean_content = content.lstrip("\n").rstrip("\n")
         changes.append({
             "filePath": filepath.strip(),
-            "content": clean_content
+            "content": clean_content,
         })
     return changes
 
+
 def clean_agent_response(text: str) -> str:
-    """Remove proposed change blocks from the user-facing text to keep it clean."""
-    pattern = re.compile(r'<proposed_change[^>]*\bfile=["\']([^"\']+)["\'][^>]*>(.*?)</proposed_change>', re.DOTALL | re.IGNORECASE)
-    cleaned = pattern.sub(r"[Proposed changes generated for `\1`. Review them in the preview panel.]", text)
-    # Also remove raw __INTELLEGO_PREVIEW_JSON__ token if present in text
-    cleaned = re.sub(r'\n*__INTELLEGO_PREVIEW_JSON__:[^\n]*', '', cleaned)
+    """Remove proposed change blocks from user-facing text to keep chat clean."""
+    if not text:
+        return ""
+    cleaned = _PROPOSED_CHANGE_RE.sub(
+        r"[Proposed changes generated for `\1`. Review them in the preview panel.]",
+        text,
+    )
+    cleaned = re.sub(r"\n*__INTELLEGO_PREVIEW_JSON__:[^\n]*", "", cleaned)
     return cleaned.strip()
 
-async def call_nemotron_stream(
-    messages: List[Dict[str, str]], 
-    workspace_files: List[str]
-) -> AsyncGenerator[str, None]:
-    """Call the NVIDIA Nemotron API or stream Mock response if no key is configured."""
-    
-    # Context injected as system prompt
-    file_list_str = "\n".join([f"- {f}" for f in workspace_files])
-    
-    system_prompt = (
-        "You are Intellego's Agent Runtime (Planner -> Coder -> Reviewer), a local-first AI software engineer.\n"
-        "You have access to the user's workspace files. Below is the list of files in the workspace:\n"
-        f"{file_list_str}\n\n"
-        "Rules:\n"
-        "1. If you need to write or edit a file, you MUST output the complete proposed content inside a `<proposed_change>` block.\n"
-        "Example:\n"
-        "<proposed_change file=\"utils.py\">\n"
-        "def add(a, b):\n"
-        "    return a + b\n"
-        "</proposed_change>\n"
-        "2. Do not use markdown backticks around the XML block itself.\n"
-        "3. Write production-ready code. Be clear, clean, and helpful.\n"
-    )
-    
-    full_messages = [{"role": "system", "content": system_prompt}] + messages
-    
-    if not NEMOTRON_API_KEY:
-        # Mock Response for Demo Mode
-        yield "⚠️ **NEMOTRON_API_KEY not found in environment.** Running in **Mock Demo Mode**.\n\n"
-        
-        last_user_message = messages[-1]["content"] if messages else ""
-        
-        if any(kw in last_user_message.lower() for kw in ["create", "write", "make", "add", "build"]):
-            # Guessing file name from query
-            match = re.search(r'\b([\w\-]+\.\w+)\b', last_user_message)
-            filename = match.group(1) if match else "demo_file.py"
-            
-            yield f"I've planned your change. Let's create a new file named `{filename}` in the workspace:\n\n"
-            
-            proposed_block = (
-                f'<proposed_change file="{filename}">\n'
-                f'# Demo file generated by Intellego Mock Agent\n'
-                f'# Requested by user: "{last_user_message}"\n\n'
-                f'def hello_world():\n'
-                f'    print("Welcome to Intellego local-first AI workspace!")\n\n'
-                f'if __name__ == "__main__":\n'
-                f'    hello_world()\n'
-                f'</proposed_change>\n'
-            )
-            
-            for line in proposed_block.splitlines(keepends=True):
-                yield line
-                
-            yield f"\nCreated preview for `{filename}`. Please review it on the right and click **Accept** to write it to disk!"
-        else:
-            yield f"Hello! You said: *\"{last_user_message}\"*\n\nSince no API Key is configured, I am running in demo mode. Ask me to \"create a file\" (e.g. *create test.js*) to try out the file edit and preview loop!"
+
+def _get_effective_api_key() -> str:
+    key = (NEMOTRON_API_KEY or "").strip()
+    if not key or key == "your_nvidia_nemotron_api_key_here":
+        return ""
+    return key
+
+
+def _is_mock_mode() -> bool:
+    if os.getenv("INTELLEGO_MOCK_LLM") == "1":
+        return True
+    return not bool(_get_effective_api_key())
+
+
+def _sanitize_secrets(text: str) -> str:
+    """Redact any accidental NVIDIA/Nemotron key occurrences from output text."""
+    if not text:
+        return text
+    sanitized = re.sub(r"nvapi-[A-Za-z0-9_-]{12,}", "[REDACTED_API_KEY]", text)
+    key = _get_effective_api_key()
+    if key and len(key) >= 8 and key in sanitized:
+        sanitized = sanitized.replace(key, "[REDACTED_API_KEY]")
+    return sanitized
+
+
+def _has_secret_leak(text: str) -> bool:
+    if not text:
+        return False
+    if re.search(r"nvapi-[A-Za-z0-9_-]{12,}", text):
+        return True
+    key = _get_effective_api_key()
+    if key and len(key) >= 8 and key in text:
+        return True
+    return False
+
+
+async def _emit_stage(config: Optional[RunnableConfig], stage: str, detail: str) -> None:
+    if not config:
         return
+    queue = config.get("configurable", {}).get("stage_queue")
+    if queue is not None:
+        await queue.put({"type": "stage", "stage": stage, "detail": detail})
+
+
+def _extract_search_terms(user_query: str) -> List[str]:
+    tokens = re.findall(r"[A-Za-z_][A-Za-z0-9_]{2,}", user_query or "")
+    terms: List[str] = []
+    for tok in tokens:
+        if tok.lower() in _COMMON_STOP_TERMS:
+            continue
+        if tok not in terms:
+            terms.append(tok)
+    return terms[:2]
+
+
+def _has_edit_intent(user_query: str) -> bool:
+    q = (user_query or "").strip()
+    if not q:
+        return False
+    q_low = q.lower()
+    if q_low.startswith(_QUESTION_PREFIXES) and not re.search(
+        r"\b(create|write|generate)\s+(a\s+|new\s+)?file\b", q_low
+    ):
+        return False
+    return bool(_EDIT_VERB_RE.search(q_low))
+
+
+def _extract_target_filename(user_query: str) -> str:
+    for match in _FILENAME_RE.finditer(user_query or ""):
+        cand = match.group(1).strip().replace("\\", "/")
+        low = cand.lower()
+        if low in ("e.g.", "i.e.") or low.endswith("."):
+            continue
+        return cand
+    return "demo_file.py"
+
+
+def _build_mock_file_content(filename: str, user_query: str) -> str:
+    ext = os.path.splitext(filename)[1].lower()
+    safe_query = user_query.replace('"', "'")
+    if ext in (".js", ".jsx", ".mjs", ".cjs"):
+        return (
+            f"// Demo file generated by Intellego Mock Agent\n"
+            f'// Requested by user: "{safe_query}"\n\n'
+            f"export function helloWorld() {{\n"
+            f'  return "Welcome to Intellego local-first AI workspace!";\n'
+            f"}}\n"
+        )
+    if ext in (".ts", ".tsx"):
+        return (
+            f"// Demo file generated by Intellego Mock Agent\n"
+            f'// Requested by user: "{safe_query}"\n\n'
+            f"export function helloWorld(): string {{\n"
+            f'  return "Welcome to Intellego local-first AI workspace!";\n'
+            f"}}\n"
+        )
+    if ext in (".md", ".txt"):
+        return (
+            f"# Generated by Intellego Mock Agent\n\n"
+            f'Requested by user: "{safe_query}"\n'
+        )
+    return (
+        f"# Demo file generated by Intellego Mock Agent\n"
+        f'# Requested by user: "{safe_query}"\n\n'
+        f"def hello_world():\n"
+        f'    print("Welcome to Intellego local-first AI workspace!")\n\n'
+        f'if __name__ == "__main__":\n'
+        f"    hello_world()\n"
+    )
+
+
+def _check_proposed_change_containment(
+    filepath: str, root_path: Optional[str]
+) -> Optional[str]:
+    """Return error reason if filepath violates workspace containment or sensitive file rules."""
+    cleaned = (filepath or "").strip()
+    if not cleaned:
+        return "Empty filePath in proposed_change"
+
+    norm = cleaned.replace("\\", "/")
+    parts = [p for p in norm.split("/") if p]
+    if ".git" in parts:
+        return f"Blocked modification inside .git directory: '{cleaned}'"
+    if parts and parts[-1].lower() == ".env":
+        return f"Blocked modification to secret file '{cleaned}'"
+
+    if root_path:
+        try:
+            tool_runtime.validate_workspace_path(root_path, cleaned)
+        except ValueError as exc:
+            return str(exc)
+    else:
+        if norm.startswith("/") or norm.startswith("//") or (len(norm) >= 2 and norm[1] == ":"):
+            return f"Path traversal detected: absolute path '{cleaned}' is not allowed"
+        if ".." in parts:
+            return f"Path traversal detected: '{cleaned}' escapes workspace root"
+
+    return None
+
+
+async def _call_nemotron_chat(
+    messages: List[Dict[str, str]],
+    temperature: float = 0.2,
+    max_tokens: int = 2048,
+) -> str:
+    """Call NVIDIA Nemotron Build API with backoff retries and chat_template_kwargs fallback."""
+    api_key = _get_effective_api_key()
+    if not api_key:
+        raise NemotronAPIError(
+            "MISSING_API_KEY",
+            "NEMOTRON_API_KEY is not configured in the environment.",
+        )
 
-    # Call NVIDIA Build API
     headers = {
-        "Authorization": f"Bearer {NEMOTRON_API_KEY}",
-        "Content-Type": "application/json"
+        "Authorization": f"Bearer {api_key}",
+        "Content-Type": "application/json",
     }
-    payload = {
+    payload: Dict[str, Any] = {
         "model": MODEL_NAME,
-        "messages": full_messages,
-        "temperature": 0.2,
-        "max_tokens": 4096,
+        "messages": messages,
+        "temperature": temperature,
+        "max_tokens": max_tokens,
         "stream": True,
-        "chat_template_kwargs": {"thinking": False}
+        "chat_template_kwargs": {"thinking": False},
     }
-    
-    timeout_cfg = httpx.Timeout(90.0, connect=15.0, read=90.0)
-    try:
-        async with httpx.AsyncClient(timeout=timeout_cfg) as client:
-            async with client.stream("POST", API_URL, headers=headers, json=payload) as stream_resp:
-                if stream_resp.status_code == 400:
-                    error_bytes = await stream_resp.aread()
-                    error_str = error_bytes.decode('utf-8', errors='ignore')
-                    if "chat_template_kwargs" in error_str:
-                        payload.pop("chat_template_kwargs", None)
-                        async with client.stream("POST", API_URL, headers=headers, json=payload) as retry_resp:
-                            if retry_resp.status_code != 200:
-                                retry_err = await retry_resp.aread()
-                                yield f"Error calling NVIDIA API (status {retry_resp.status_code}): {retry_err.decode('utf-8')}"
-                                return
-                            async for line in retry_resp.aiter_lines():
-                                if not line:
-                                    continue
-                                if line.startswith("data: "):
-                                    data_str = line[6:]
-                                    if data_str.strip() == "[DONE]":
-                                        break
+
+    timeout_cfg = httpx.Timeout(
+        REQUEST_TIMEOUT_SECONDS, connect=15.0, read=REQUEST_TIMEOUT_SECONDS
+    )
+    fallback_attempted = False
+
+    for attempt in range(MAX_RETRIES + 1):
+        try:
+            async with httpx.AsyncClient(timeout=timeout_cfg) as client:
+                while True:
+                    async with client.stream(
+                        "POST", API_URL, headers=headers, json=payload
+                    ) as resp:
+                        if resp.status_code == 400:
+                            err_bytes = await resp.aread()
+                            err_str = err_bytes.decode("utf-8", errors="ignore")
+                            if (
+                                not fallback_attempted
+                                and "chat_template_kwargs" in err_str.lower()
+                                and "chat_template_kwargs" in payload
+                            ):
+                                payload.pop("chat_template_kwargs", None)
+                                fallback_attempted = True
+                                continue
+                            raise NemotronAPIError(
+                                "NEMOTRON_BAD_REQUEST",
+                                f"NVIDIA API rejected request (400): {err_str[:300]}",
+                                400,
+                            )
+
+                        if resp.status_code in (429, 500, 502, 503, 504):
+                            err_bytes = await resp.aread()
+                            err_str = err_bytes.decode("utf-8", errors="ignore")
+                            if attempt < MAX_RETRIES:
+                                delay = RETRY_BACKOFF_BASE * (2 ** attempt)
+                                retry_after = resp.headers.get("Retry-After")
+                                if retry_after:
                                     try:
-                                        import json
-                                        chunk_json = json.loads(data_str)
-                                        choices = chunk_json.get("choices", [])
-                                        if choices:
-                                            delta = choices[0].get("delta", {})
-                                            token = delta.get("content") or delta.get("reasoning_content") or ""
-                                            if token:
-                                                yield token
-                                    except Exception:
+                                        delay = min(max(delay, float(retry_after)), 5.0)
+                                    except ValueError:
                                         pass
-                        return
-                    else:
-                        yield f"Error calling NVIDIA API (status 400): {error_str}"
-                        return
-                elif stream_resp.status_code != 200:
-                    error_bytes = await stream_resp.aread()
-                    yield f"Error calling NVIDIA API (status {stream_resp.status_code}): {error_bytes.decode('utf-8')}"
-                    return
-                    
-                async for line in stream_resp.aiter_lines():
-                    if not line:
-                        continue
-                    if line.startswith("data: "):
-                        data_str = line[6:]
-                        if data_str.strip() == "[DONE]":
-                            break
-                        try:
-                            import json
-                            chunk_json = json.loads(data_str)
-                            choices = chunk_json.get("choices", [])
+                                await asyncio.sleep(delay)
+                                break
+                            code = (
+                                "NEMOTRON_RATE_LIMITED"
+                                if resp.status_code == 429
+                                else "NEMOTRON_SERVER_ERROR"
+                            )
+                            raise NemotronAPIError(
+                                code,
+                                f"NVIDIA API failed after retries (status {resp.status_code}): {err_str[:300]}",
+                                resp.status_code,
+                            )
+
+                        if resp.status_code != 200:
+                            err_bytes = await resp.aread()
+                            err_str = err_bytes.decode("utf-8", errors="ignore")
+                            raise NemotronAPIError(
+                                f"NEMOTRON_HTTP_{resp.status_code}",
+                                f"NVIDIA API error (status {resp.status_code}): {err_str[:300]}",
+                                resp.status_code,
+                            )
+
+                        content_type = (resp.headers.get("content-type") or "").lower()
+                        if "application/json" in content_type:
+                            raw = await resp.aread()
+                            data = json.loads(raw.decode("utf-8", errors="ignore"))
+                            choices = data.get("choices", [])
                             if choices:
-                                delta = choices[0].get("delta", {})
-                                token = delta.get("content") or delta.get("reasoning_content") or ""
-                                if token:
-                                    yield token
-                        except Exception:
-                            pass
-    except Exception as e:
-        yield f"Connection Error: Failed to talk to NVIDIA API. {e}"
+                                msg = choices[0].get("message", {})
+                                return (
+                                    msg.get("content")
+                                    or msg.get("reasoning_content")
+                                    or ""
+                                )
+                            return ""
+
+                        content_parts: List[str] = []
+                        reasoning_parts: List[str] = []
+                        async for line in resp.aiter_lines():
+                            if not line or not line.startswith("data: "):
+                                continue
+                            data_str = line[6:].strip()
+                            if data_str == "[DONE]":
+                                break
+                            try:
+                                chunk_json = json.loads(data_str)
+                            except Exception:
+                                continue
+                            choices = chunk_json.get("choices", [])
+                            if not choices:
+                                continue
+                            delta = choices[0].get("delta", {})
+                            c_tok = delta.get("content")
+                            r_tok = delta.get("reasoning_content")
+                            if c_tok:
+                                content_parts.append(c_tok)
+                            elif r_tok:
+                                reasoning_parts.append(r_tok)
+
+                        return (
+                            "".join(content_parts)
+                            if content_parts
+                            else "".join(reasoning_parts)
+                        )
+
+        except NemotronAPIError:
+            raise
+        except (httpx.TimeoutException, httpx.TransportError) as exc:
+            if attempt < MAX_RETRIES:
+                await asyncio.sleep(RETRY_BACKOFF_BASE * (2 ** attempt))
+                continue
+            err_code = (
+                "NEMOTRON_TIMEOUT"
+                if isinstance(exc, httpx.TimeoutException)
+                else "NEMOTRON_CONNECTION_ERROR"
+            )
+            raise NemotronAPIError(
+                err_code,
+                f"Failed to reach NVIDIA Nemotron API after retries ({type(exc).__name__}).",
+            )
+
+    raise NemotronAPIError(
+        "NEMOTRON_RETRY_EXHAUSTED",
+        "NVIDIA Nemotron API failed after exhausting retries.",
+    )
+
+
+async def planner_node(
+    state: AgentState, config: Optional[RunnableConfig] = None
+) -> Dict[str, Any]:
+    """Node 1: Analyze user query + Context Engine slice (+ workspace search if needed)."""
+    await _emit_stage(
+        config, "planner", "Planner: analyzing query & context graph..."
+    )
+
+    user_query = state.get("user_query", "")
+    context_text = state.get("context_text", "")
+    context_meta = state.get("context_meta") or {}
+    root_path = state.get("root_path")
+
+    search_hits: List[Dict[str, Any]] = []
+    if root_path and os.path.isdir(root_path):
+        for term in _extract_search_terms(user_query):
+            try:
+                hits = tool_runtime.search_workspace(root_path, term, max_results=4)
+                for h in hits:
+                    if h not in search_hits:
+                        search_hits.append(h)
+            except Exception:
+                continue
+            if len(search_hits) >= 6:
+                break
+
+    search_summary = ""
+    if search_hits:
+        search_summary = "\n".join(
+            f"- {h['filePath']}:{h['line']}: {h['snippet']}" for h in search_hits[:6]
+        )
+
+    if _is_mock_mode():
+        sym_count = context_meta.get("matched_symbol_count", 0)
+        mem_count = context_meta.get("memory_count", 0)
+        degraded = bool(context_meta.get("degraded", False))
+        edit_intent = _has_edit_intent(user_query)
+        target_file = _extract_target_filename(user_query) if edit_intent else None
+        action_desc = (
+            f"Propose workspace-contained edit for `{target_file}` via <proposed_change>."
+            if edit_intent
+            else "Answer user query directly using Knowledge Graph and Project Memory context."
+        )
+        plan_lines = [
+            f"1. Query Goal: {user_query.strip() or 'General inquiry'}",
+            f"2. Context Retrieved: {sym_count} symbols, {mem_count} memory entries (degraded={degraded})",
+            f"3. Action Strategy: {action_desc}",
+        ]
+        if search_summary:
+            plan_lines.append(f"4. Workspace Search Matches:\n{search_summary}")
+        return {"plan": "\n".join(plan_lines)}
+
+    planner_system = (
+        "You are the Planner node in Intellego's LangGraph runtime (Planner -> Coder -> Reviewer).\n"
+        "Produce a concise, structured engineering plan (max 6 bullet points) based strictly on the "
+        "Context Engine slice and workspace search hits.\n"
+        "Do NOT write full file contents yet. Identify target relative file paths if edits are needed."
+    )
+    planner_user = (
+        f"User Query:\n{user_query}\n\n"
+        f"Context Engine Slice:\n{context_text or '(empty)'}\n\n"
+        f"Workspace Search Hits:\n{search_summary or '(none)'}"
+    )
+    plan_text = await _call_nemotron_chat(
+        [
+            {"role": "system", "content": planner_system},
+            {"role": "user", "content": planner_user},
+        ],
+        temperature=0.1,
+        max_tokens=512,
+    )
+    return {"plan": plan_text.strip() or f"Analyze and answer: {user_query}"}
+
+
+async def coder_node(
+    state: AgentState, config: Optional[RunnableConfig] = None
+) -> Dict[str, Any]:
+    """Node 2: Draft complete user answer + <proposed_change> blocks per plan and context."""
+    revision_count = int(state.get("revision_count", 0))
+    if revision_count > 0:
+        await _emit_stage(
+            config, "coder", "Coder: revising draft per Reviewer feedback..."
+        )
+    else:
+        await _emit_stage(
+            config, "coder", "Coder: generating solution & proposed changes..."
+        )
+
+    user_query = state.get("user_query", "")
+    context_text = state.get("context_text", "")
+    context_meta = state.get("context_meta") or {}
+    plan = state.get("plan", "")
+    review_feedback = state.get("review_feedback", "")
+    messages = state.get("messages") or []
+
+    if _is_mock_mode():
+        if revision_count > 0 and review_feedback:
+            prev_draft = state.get("code_draft", "")
+            root_path = state.get("root_path")
+            kept_blocks: List[str] = []
+            for ch in parse_proposed_changes(prev_draft):
+                if _check_proposed_change_containment(ch["filePath"], root_path) is None:
+                    kept_blocks.append(
+                        f'<proposed_change file="{ch["filePath"]}">\n'
+                        f'{ch["content"]}\n'
+                        f"</proposed_change>"
+                    )
+            sanitized = _sanitize_secrets(clean_agent_response(prev_draft))
+            draft = (
+                f"{sanitized}\n\n"
+                f"Revised per Reviewer feedback: {review_feedback}."
+            ).strip()
+            if kept_blocks:
+                draft += "\n\n" + "\n\n".join(kept_blocks)
+            return {
+                "code_draft": draft,
+                "proposed_changes": parse_proposed_changes(draft),
+            }
+
+        degraded_note = (
+            "\n\n> *Note: Workspace index is currently re-indexing; served from last-known-good context.*"
+            if context_meta.get("degraded")
+            else ""
+        )
+        header = (
+            "⚠️ **NEMOTRON_API_KEY not found in environment.** "
+            "Running in **Mock Demo Mode** (LangGraph Planner → Coder → Reviewer).\n\n"
+        )
+        if _has_edit_intent(user_query):
+            filename = _extract_target_filename(user_query)
+            file_body = _build_mock_file_content(filename, user_query)
+            draft = (
+                f"{header}"
+                f"I've planned your change. Let's create/update `{filename}` in the workspace:\n\n"
+                f'<proposed_change file="{filename}">\n'
+                f"{file_body.rstrip()}\n"
+                f"</proposed_change>\n\n"
+                f"Created preview for `{filename}`. Please review it in the Diff Viewer and click **Accept** to write it to disk!"
+                f"{degraded_note}"
+            )
+        else:
+            sym_count = context_meta.get("matched_symbol_count", 0)
+            mem_count = context_meta.get("memory_count", 0)
+            draft = (
+                f"{header}"
+                f'Hello! You asked: *"{user_query}"*\n\n'
+                f"Context Engine retrieved **{sym_count}** relevant symbols and **{mem_count}** project memory item(s)."
+                f"{degraded_note}\n\n"
+                f'Ask me to `"create <filename>"` (e.g., *create test.js*) to test the LangGraph → Diff Preview → Apply workflow!'
+            )
+
+        return {
+            "code_draft": draft,
+            "proposed_changes": parse_proposed_changes(draft),
+        }
+
+    coder_system = (
+        "You are the Coder node in Intellego's LangGraph runtime (Planner -> Coder -> Reviewer).\n"
+        "Follow the Planner's plan and the Context Engine slice below.\n\n"
+        f"Context Engine Slice:\n{context_text or '(none)'}\n\n"
+        f"Planner Output:\n{plan or '(none)'}\n\n"
+        "Strict Rules:\n"
+        "1. If you create or edit any workspace file, output its COMPLETE proposed content inside:\n"
+        '<proposed_change file="relative/path.ext">\n...\n</proposed_change>\n'
+        "2. Do NOT wrap <proposed_change> tags in markdown backticks.\n"
+        "3. Every file path MUST be relative to the active workspace root (never use '..', absolute paths, '.git/', or '.env').\n"
+        "4. Never output secrets or API keys.\n"
+        "5. Keep explanations concise, accurate, and grounded in the retrieved context."
+    )
+    if revision_count > 0 and review_feedback:
+        coder_system += f"\n\nReviewer Feedback to Fix:\n{review_feedback}"
+
+    recent_history = [
+        {"role": m.get("role", "user"), "content": m.get("content", "")}
+        for m in messages[-8:]
+        if m.get("role") in ("user", "assistant") and m.get("content")
+    ]
+    if not recent_history or recent_history[-1].get("content") != user_query:
+        recent_history.append({"role": "user", "content": user_query})
+
+    draft = await _call_nemotron_chat(
+        [{"role": "system", "content": coder_system}] + recent_history,
+        temperature=0.2,
+        max_tokens=2048,
+    )
+    return {
+        "code_draft": draft,
+        "proposed_changes": parse_proposed_changes(draft),
+    }
+
+
+async def reviewer_node(
+    state: AgentState, config: Optional[RunnableConfig] = None
+) -> Dict[str, Any]:
+    """Node 3: Validate containment, secrets/guardrails, completeness; max 1 revision."""
+    await _emit_stage(
+        config,
+        "reviewer",
+        "Reviewer: validating containment, guardrails & completeness...",
+    )
+
+    draft = state.get("code_draft") or ""
+    root_path = state.get("root_path")
+    revision_count = int(state.get("revision_count", 0))
+    parsed_changes = parse_proposed_changes(draft)
+
+    safe_changes: List[Dict[str, str]] = []
+    unsafe_reasons: List[str] = []
+    issues: List[str] = []
+
+    if not draft.strip():
+        issues.append("Draft response is empty")
+
+    open_tags = len(re.findall(r"<proposed_change\b", draft, re.IGNORECASE))
+    close_tags = len(re.findall(r"</proposed_change>", draft, re.IGNORECASE))
+    if open_tags != close_tags:
+        issues.append("Unclosed or malformed <proposed_change> block")
+
+    if _has_secret_leak(draft):
+        issues.append("Detected secret/API key literal in draft")
+
+    for ch in parsed_changes:
+        err = _check_proposed_change_containment(ch["filePath"], root_path)
+        if err:
+            unsafe_reasons.append(err)
+            issues.append(err)
+        else:
+            safe_changes.append(ch)
+
+    # Optional LLM review in live mode on pass 0 when deterministic checks succeeded
+    if not _is_mock_mode() and not issues and revision_count == 0:
+        reviewer_system = (
+            "You are the Reviewer node in Intellego's LangGraph runtime.\n"
+            "Verify the Coder's draft against the plan and user query for completeness and safety.\n"
+            "Reply with EXACTLY 'APPROVED' on the first line if acceptable, or 'REVISE: <reason>' if a concrete fix is needed."
+        )
+        reviewer_user = (
+            f"User Query: {state.get('user_query', '')}\n\n"
+            f"Plan:\n{state.get('plan', '')}\n\n"
+            f"Draft:\n{draft[:6000]}"
+        )
+        verdict_raw = await _call_nemotron_chat(
+            [
+                {"role": "system", "content": reviewer_system},
+                {"role": "user", "content": reviewer_user},
+            ],
+            temperature=0.0,
+            max_tokens=200,
+        )
+        verdict_line = verdict_raw.strip().splitlines()[0] if verdict_raw.strip() else "APPROVED"
+        if verdict_line.upper().startswith("REVISE"):
+            reason = verdict_line.split(":", 1)[1].strip() if ":" in verdict_line else verdict_line
+            issues.append(reason or "Reviewer requested revision")
+
+    # Enforce max 1 revision loop (revision_count < 1 -> coder, else finalize)
+    if issues and revision_count < 1:
+        return {
+            "review_verdict": "REVISION_REQUESTED",
+            "review_feedback": "; ".join(issues),
+            "revision_count": revision_count + 1,
+            "approved": False,
+        }
+
+    sanitized_draft = _sanitize_secrets(draft)
+    cleaned_final = clean_agent_response(sanitized_draft)
+
+    if unsafe_reasons:
+        blocked_note = "\n\n> **Reviewer Security Gate:** Blocked out-of-workspace/unsafe file change(s): " + "; ".join(unsafe_reasons)
+        cleaned_final = (cleaned_final + blocked_note).strip()
+
+    if not cleaned_final:
+        cleaned_final = "Completed analysis. No file modifications were approved."
+
+    verdict = "APPROVED_WITH_SANITIZATION" if unsafe_reasons else "APPROVED"
+    feedback = "; ".join(unsafe_reasons) if unsafe_reasons else "All checks passed."
+
+    return {
+        "review_verdict": verdict,
+        "review_feedback": feedback,
+        "approved": True,
+        "final_response": cleaned_final,
+        "proposed_changes": safe_changes,
+    }
+
+
+def _route_after_reviewer(state: AgentState) -> str:
+    if state.get("approved", False):
+        return END
+    return "coder"
+
+
+def build_agent_graph():
+    """Build and compile the Planner -> Coder -> Reviewer LangGraph StateGraph."""
+    workflow = StateGraph(AgentState)
+    workflow.add_node("planner", planner_node)
+    workflow.add_node("coder", coder_node)
+    workflow.add_node("reviewer", reviewer_node)
+
+    workflow.set_entry_point("planner")
+    workflow.add_edge("planner", "coder")
+    workflow.add_edge("coder", "reviewer")
+    workflow.add_conditional_edges(
+        "reviewer",
+        _route_after_reviewer,
+        {
+            "coder": "coder",
+            END: END,
+        },
+    )
+    return workflow.compile()
+
+
+AGENT_GRAPH = build_agent_graph()
+
+
+def _extract_user_query(messages: List[Dict[str, str]]) -> str:
+    for msg in reversed(messages or []):
+        if msg.get("role") == "user" and msg.get("content"):
+            return str(msg["content"])
+    if messages:
+        return str(messages[-1].get("content", ""))
+    return ""
+
+
+def _summarize_context_meta(context_bundle: Optional[Dict[str, Any]]) -> Dict[str, Any]:
+    bundle = context_bundle or {}
+    return {
+        "matched_symbol_count": len(bundle.get("matched_symbols") or []),
+        "memory_count": len(bundle.get("memory_items") or []),
+        "git_commit_count": len(bundle.get("git_commits") or []),
+        "degraded": bool(bundle.get("degraded", False)),
+        "source": bundle.get("source", "graph"),
+        "estimated_tokens": int(bundle.get("estimated_tokens", 0)),
+        "baseline_tokens": int(bundle.get("baseline_tokens", 0)),
+        "savings_pct": float(bundle.get("savings_pct", 0.0)),
+    }
+
+
+def _chunk_text(text: str, chunk_size: int = 36) -> List[str]:
+    if not text:
+        return []
+    return [text[i : i + chunk_size] for i in range(0, len(text), chunk_size)]
+
+
+async def stream_agent_run(
+    messages: List[Dict[str, str]],
+    context_bundle: Optional[Dict[str, Any]],
+    root_path: Optional[str] = None,
+) -> AsyncGenerator[Dict[str, Any], None]:
+    """Execute LangGraph Planner -> Coder -> Reviewer and stream stage & approved token events."""
+    bundle = context_bundle or {}
+    initial_state: AgentState = {
+        "messages": list(messages or []),
+        "user_query": _extract_user_query(messages or []),
+        "context_text": str(bundle.get("context_text") or ""),
+        "context_meta": _summarize_context_meta(bundle),
+        "root_path": root_path,
+        "plan": "",
+        "code_draft": "",
+        "review_verdict": "",
+        "review_feedback": "",
+        "revision_count": 0,
+        "approved": False,
+        "final_response": "",
+        "proposed_changes": [],
+    }
+
+    stage_queue: asyncio.Queue = asyncio.Queue()
+
+    async def _run_graph() -> AgentState:
+        try:
+            return await AGENT_GRAPH.ainvoke(
+                initial_state,
+                config={"configurable": {"stage_queue": stage_queue}},
+            )
+        finally:
+            await stage_queue.put(None)
+
+    graph_task = asyncio.create_task(_run_graph())
+
+    while True:
+        item = await stage_queue.get()
+        if item is None:
+            break
+        yield item
+
+    final_state = await graph_task
+
+    final_response = final_state.get("final_response") or clean_agent_response(
+        final_state.get("code_draft") or ""
+    )
+    for token in _chunk_text(final_response):
+        yield {"type": "token", "token": token}
+
+    yield {
+        "type": "result",
+        "final_response": final_response,
+        "proposed_changes": list(final_state.get("proposed_changes") or []),
+        "plan": final_state.get("plan", ""),
+        "review_verdict": final_state.get("review_verdict", "APPROVED"),
+        "approved": bool(final_state.get("approved", True)),
+        "revision_count": int(final_state.get("revision_count", 0)),
+    }
+
+
+async def call_nemotron_stream(
+    messages: List[Dict[str, str]],
+    workspace_files: Optional[List[str]] = None,
+    context_bundle: Optional[Dict[str, Any]] = None,
+    root_path: Optional[str] = None,
+) -> AsyncGenerator[str, None]:
+    """Compatibility wrapper routing through the LangGraph StateGraph and yielding approved text tokens."""
+    if context_bundle is None:
+        file_list_str = "\n".join(f"- {f}" for f in (workspace_files or [])[:50])
+        context_bundle = {
+            "context_text": f"Workspace Files:\n{file_list_str}" if file_list_str else "",
+            "matched_symbols": [],
+            "memory_items": [],
+            "git_commits": [],
+            "degraded": False,
+            "source": "workspace_files",
+        }
 
+    async for event in stream_agent_run(
+        messages, context_bundle, root_path=root_path
+    ):
+        if event.get("type") == "token" and event.get("token"):
+            yield event["token"]
```

### `engine/main.py`

```diff
diff --git a/engine/main.py b/engine/main.py
index cf5c894..61d696c 100644
--- a/engine/main.py
+++ b/engine/main.py
@@ -1,27 +1,26 @@
+import hashlib
+import json
 import os
+import subprocess
+import threading
 import uuid
+from contextlib import asynccontextmanager
 from datetime import datetime
-from fastapi import FastAPI, HTTPException, Body, WebSocket, WebSocketDisconnect
+from typing import Any, Dict, List, Optional
+
+import uvicorn
+from fastapi import Body, FastAPI, Request, WebSocket, WebSocketDisconnect
 from fastapi.middleware.cors import CORSMiddleware
-from fastapi.responses import StreamingResponse
+from fastapi.responses import JSONResponse, StreamingResponse
 from pydantic import BaseModel
-from typing import List, Dict, Any, Optional
 
+import agent
+import context_engine
 import database as db
 import scanner
-import agent
 import tool_runtime
 
-app = FastAPI(title="Intellego Backend Sidecar")
-
-# Allow CORS for local frontend development
-app.add_middleware(
-    CORSMiddleware,
-    allow_origins=["*"],
-    allow_credentials=True,
-    allow_methods=["*"],
-    allow_headers=["*"],
-)
+SPEC_VERSION = db.SPEC_VERSION
 
 # Active State Store
 active_workspace: Dict[str, Any] = {
@@ -29,22 +28,187 @@ active_workspace: Dict[str, Any] = {
     "rootPath": None,
     "state": "UNOPENED",
     "lastIndexedAt": None,
-    "db_path": None
+    "db_path": None,
 }
 
 active_session_id: Optional[str] = None
 
+_watcher_lock = threading.RLock()
+_active_watcher: Optional[scanner.WorkspaceWatcher] = None
+_reindex_lock = threading.Lock()
+
+
+def _stop_active_watcher() -> None:
+    """Synchronously stop and join the active file watcher so Windows handles never leak."""
+    global _active_watcher
+    with _watcher_lock:
+        watcher = _active_watcher
+        _active_watcher = None
+    if watcher is not None:
+        watcher.stop(timeout=3.0)
+
+
+def _make_watcher_callback(ws_id: str, root_path: str, db_path: str):
+    def _on_files_changed(changed_paths: List[str]) -> None:
+        if not changed_paths:
+            return
+        with _reindex_lock:
+            if (
+                active_workspace.get("id") != ws_id
+                or active_workspace.get("rootPath") != root_path
+                or not os.path.isdir(root_path)
+            ):
+                return
+
+            active_workspace["state"] = "RE-INDEXING"
+            conn = None
+            try:
+                conn = db.get_connection(db_path)
+                existing_hashes = db.get_file_hashes(conn, ws_id)
+                existing_symbols = db.get_symbols(conn, ws_id)
+                delta = scanner.scan_workspace_incremental(
+                    root_path, existing_hashes, existing_symbols=existing_symbols
+                )
+                db.save_symbols_incremental(
+                    conn,
+                    ws_id,
+                    delta["symbols_by_file"],
+                    delta["removed_files"],
+                    delta["updated_hashes"],
+                    root_path=root_path,
+                )
+                last_indexed = datetime.now().isoformat()
+                db.save_workspace(conn, ws_id, root_path, "READY", last_indexed)
+                if active_workspace.get("id") == ws_id:
+                    active_workspace["state"] = "READY"
+                    active_workspace["lastIndexedAt"] = last_indexed
+            except Exception:
+                if active_workspace.get("id") == ws_id:
+                    active_workspace["state"] = "READY"
+            finally:
+                if conn is not None:
+                    try:
+                        conn.close()
+                    except Exception:
+                        pass
+
+    return _on_files_changed
+
+
+def _start_watcher_for_active() -> None:
+    global _active_watcher
+    ws_id = active_workspace.get("id")
+    root_path = active_workspace.get("rootPath")
+    db_path = active_workspace.get("db_path")
+    if not ws_id or not root_path or not db_path or not os.path.isdir(root_path):
+        return
+
+    _stop_active_watcher()
+    watcher = scanner.WorkspaceWatcher(
+        root_path,
+        on_files_changed=_make_watcher_callback(ws_id, root_path, db_path),
+        debounce_seconds=0.4,
+    )
+    watcher.start()
+    with _watcher_lock:
+        _active_watcher = watcher
+
+
+def _ensure_watcher_started() -> None:
+    with _watcher_lock:
+        running = _active_watcher is not None and _active_watcher.is_running
+    if not running:
+        _start_watcher_for_active()
+
+
+@asynccontextmanager
+async def lifespan(fastapi_app: FastAPI):
+    yield
+    _stop_active_watcher()
+    tool_runtime.clear_previews()
+    context_engine.clear_cache()
+
+
+app = FastAPI(title="Intellego Backend Sidecar", lifespan=lifespan)
+
+# Allow CORS for local frontend development
+app.add_middleware(
+    CORSMiddleware,
+    allow_origins=["*"],
+    allow_credentials=True,
+    allow_methods=["*"],
+    allow_headers=["*"],
+)
+
+
 class OpenWorkspaceRequest(BaseModel):
     path: str
 
+
 class ChatRequest(BaseModel):
     message: str
     sessionId: Optional[str] = None
 
-def get_envelope(success: bool, message: str, data: Any = None, error: Any = None) -> Dict[str, Any]:
-    envelope = {
+
+class ClearSessionRequest(BaseModel):
+    sessionId: Optional[str] = None
+
+
+class MemoryUpsertRequest(BaseModel):
+    key: str
+    category: str = "general"
+    value: str
+
+
+class ToolSearchRequest(BaseModel):
+    query: str
+    maxResults: Optional[int] = None
+    max_results: Optional[int] = None
+    subpath: Optional[str] = None
+
+
+class EditPreviewRequest(BaseModel):
+    filePath: Optional[str] = None
+    file_path: Optional[str] = None
+    proposedContent: Optional[str] = None
+    proposed_content: Optional[str] = None
+    operation: Optional[str] = "replace"
+
+    @property
+    def target_file(self) -> str:
+        return (self.filePath or self.file_path or "").strip()
+
+    @property
+    def content(self) -> str:
+        return (
+            self.proposedContent
+            if self.proposedContent is not None
+            else (self.proposed_content or "")
+        )
+
+
+class ApplyEditRequest(BaseModel):
+    previewId: Optional[str] = None
+    preview_id: Optional[str] = None
+
+
+class CommitRequest(BaseModel):
+    message: str
+
+
+class UpdateConfigRequest(BaseModel):
+    modelName: Optional[str] = None
+    apiBase: Optional[str] = None
+    apiKey: Optional[str] = None
+
+
+def get_envelope(
+    success: bool, message: str, data: Any = None, error: Any = None
+) -> Dict[str, Any]:
+    envelope: Dict[str, Any] = {
         "success": success,
-        "message": message
+        "message": message,
+        "specVersion": SPEC_VERSION,
     }
     if data is not None:
         envelope["data"] = data
@@ -52,134 +216,221 @@ def get_envelope(success: bool, message: str, data: Any = None, error: Any = Non
         envelope["error"] = error
     return envelope
 
+
+def ensure_active_workspace() -> Optional[Dict[str, Any]]:
+    """Return None when a workspace is open, or a structured NO_ACTIVE_WORKSPACE ApiResponse error."""
+    if (
+        not active_workspace.get("id")
+        or not active_workspace.get("db_path")
+        or not active_workspace.get("rootPath")
+    ):
+        return get_envelope(
+            False,
+            "No active workspace open",
+            error={
+                "code": "NO_ACTIVE_WORKSPACE",
+                "detail": "A workspace must be opened before performing this action.",
+            },
+        )
+    return None
+
+
 @app.get("/health")
 def health_check():
     return get_envelope(True, "Engine is alive", {"status": "ok"})
 
+
 @app.post("/workspace/open")
 def open_workspace(req: OpenWorkspaceRequest):
     global active_workspace, active_session_id
-    
+
     if not req.path or not req.path.strip():
-        return get_envelope(False, "Workspace path cannot be empty", error={"code": "EMPTY_PATH", "detail": "A non-empty path is required."})
+        return get_envelope(
+            False,
+            "Workspace path cannot be empty",
+            error={"code": "EMPTY_PATH", "detail": "A non-empty path is required."},
+        )
 
     root_path = os.path.abspath(req.path.strip())
     if not os.path.exists(root_path):
-        return get_envelope(False, "Directory does not exist", error={"code": "PATH_NOT_FOUND", "detail": f"Path '{req.path}' was not found on this machine."})
-        
+        return get_envelope(
+            False,
+            "Directory does not exist",
+            error={
+                "code": "PATH_NOT_FOUND",
+                "detail": f"Path '{req.path}' was not found on this machine.",
+            },
+        )
+
     if not os.path.isdir(root_path):
-        return get_envelope(False, "Path is not a directory", error={"code": "NOT_A_DIRECTORY", "detail": f"Path '{req.path}' is a file, not a directory."})
+        return get_envelope(
+            False,
+            "Path is not a directory",
+            error={
+                "code": "NOT_A_DIRECTORY",
+                "detail": f"Path '{req.path}' is a file, not a directory.",
+            },
+        )
+
+    _stop_active_watcher()
 
     ws_id = hashlib_path(root_path)
     db_dir = os.path.join(root_path, ".intellego")
     db_path = os.path.join(db_dir, "workspace.db")
-    
-    # Initialize SQLite database in workspace
+
     try:
         db.init_db(db_path)
     except Exception as e:
-        return get_envelope(False, "Failed to initialize workspace database", error={"code": "DB_INIT_ERROR", "detail": str(e)})
+        return get_envelope(
+            False,
+            "Failed to initialize workspace database",
+            error={"code": "DB_INIT_ERROR", "detail": str(e)},
+        )
 
-    # Fetch last_indexed_at if previously saved
     last_indexed = None
+    conn = None
     try:
         conn = db.get_connection(db_path)
         existing_ws = db.get_workspace(conn, ws_id)
         if existing_ws:
             last_indexed = existing_ws.get("last_indexed_at")
         db.save_workspace(conn, ws_id, root_path, "READY", last_indexed)
-        conn.close()
     except Exception:
         pass
-        
+    finally:
+        if conn is not None:
+            try:
+                conn.close()
+            except Exception:
+                pass
+
     active_workspace = {
         "id": ws_id,
         "rootPath": root_path,
         "state": "READY",
         "lastIndexedAt": last_indexed,
-        "db_path": db_path
+        "db_path": db_path,
     }
-    
-    # Start fresh session for UI convenience
     active_session_id = str(uuid.uuid4())
-    
-    return get_envelope(True, "Workspace opened successfully", {
-        "id": ws_id,
-        "rootPath": root_path,
-        "state": "READY",
-        "lastIndexedAt": last_indexed,
-        "sessionId": active_session_id
-    })
+    _start_watcher_for_active()
+
+    return get_envelope(
+        True,
+        "Workspace opened successfully",
+        {
+            "id": ws_id,
+            "rootPath": root_path,
+            "state": "READY",
+            "lastIndexedAt": last_indexed,
+            "sessionId": active_session_id,
+        },
+    )
+
 
 @app.get("/workspace/status")
 def workspace_status():
     if not active_workspace["id"]:
-        return get_envelope(True, "No workspace open", {
-            "id": None,
-            "rootPath": None,
-            "state": active_workspace.get("state", "UNOPENED"),
-            "lastIndexedAt": None
-        })
-        
-    return get_envelope(True, "Current workspace status", {
-        "id": active_workspace["id"],
-        "rootPath": active_workspace["rootPath"],
-        "state": active_workspace["state"],
-        "lastIndexedAt": active_workspace["lastIndexedAt"]
-    })
+        return get_envelope(
+            True,
+            "No workspace open",
+            {
+                "id": None,
+                "rootPath": None,
+                "state": active_workspace.get("state", "UNOPENED"),
+                "lastIndexedAt": None,
+            },
+        )
+
+    return get_envelope(
+        True,
+        "Current workspace status",
+        {
+            "id": active_workspace["id"],
+            "rootPath": active_workspace["rootPath"],
+            "state": active_workspace["state"],
+            "lastIndexedAt": active_workspace["lastIndexedAt"],
+            "sessionId": active_session_id,
+        },
+    )
+
 
 @app.post("/workspace/index")
 def index_workspace():
-    if not active_workspace.get("id") or not active_workspace.get("rootPath"):
-        return get_envelope(False, "No workspace open to index", error={"code": "NO_ACTIVE_WORKSPACE", "detail": "A workspace must be open before indexing."})
-        
+    ws_err = ensure_active_workspace()
+    if ws_err:
+        return get_envelope(
+            False,
+            "No workspace open to index",
+            error=ws_err["error"],
+        )
+
     root_path = active_workspace["rootPath"]
     db_path = active_workspace["db_path"]
     ws_id = active_workspace["id"]
-    
-    active_workspace["state"] = "INDEXING"
-    
-    try:
-        # Scan files and extract symbols
-        symbols = scanner.scan_workspace(root_path)
-        
-        # Save to database
-        conn = db.get_connection(db_path)
-        db.save_symbols(conn, ws_id, symbols, root_path)
-        
-        last_indexed = datetime.now().isoformat()
-        db.save_workspace(conn, ws_id, root_path, "READY", last_indexed)
-        conn.close()
-        
-        active_workspace["state"] = "READY"
-        active_workspace["lastIndexedAt"] = last_indexed
-        
-        return get_envelope(True, "Indexing complete", {
-            "symbolCount": len(symbols),
-            "lastIndexedAt": last_indexed
-        })
-    except Exception as e:
-        active_workspace["state"] = "ERROR"
-        return get_envelope(False, "Indexing failed", error={"code": "INDEXING_FAILED", "detail": str(e)})
-
-def ensure_active_workspace():
-    global active_workspace
-    if not active_workspace["id"] or not active_workspace.get("db_path"):
-        default_dir = os.path.abspath(".")
-        ws_id = hashlib_path(default_dir)
-        db_dir = os.path.join(default_dir, ".intellego")
-        db_path = os.path.join(db_dir, "workspace.db")
-        db.init_db(db_path)
-        active_workspace["id"] = ws_id
-        active_workspace["rootPath"] = default_dir
-        active_workspace["state"] = "READY"
-        active_workspace["db_path"] = db_path
+
+    with _reindex_lock:
+        active_workspace["state"] = "INDEXING"
+        conn = None
         try:
+            symbols = scanner.scan_workspace(root_path)
+            discovered = scanner._discover_workspace_files(root_path)
+            file_hashes: Dict[str, str] = {}
+            for rel_path, abs_file, _ in discovered:
+                try:
+                    file_hashes[rel_path] = scanner.compute_file_sha256(abs_file)
+                except OSError:
+                    continue
+
             conn = db.get_connection(db_path)
-            db.save_workspace(conn, ws_id, default_dir, "READY")
-            conn.close()
-        except Exception:
-            pass
+            db.save_symbols(conn, ws_id, symbols, root_path, file_hashes=file_hashes)
+
+            last_indexed = datetime.now().isoformat()
+            db.save_workspace(conn, ws_id, root_path, "READY", last_indexed)
+
+            active_workspace["state"] = "READY"
+            active_workspace["lastIndexedAt"] = last_indexed
+            context_engine.clear_cache(ws_id)
+            _ensure_watcher_started()
+
+            return get_envelope(
+                True,
+                "Indexing complete",
+                {
+                    "symbolCount": len(symbols),
+                    "lastIndexedAt": last_indexed,
+                },
+            )
+        except Exception as e:
+            active_workspace["state"] = "ERROR"
+            return get_envelope(
+                False,
+                "Indexing failed",
+                error={"code": "INDEXING_FAILED", "detail": str(e)},
+            )
+        finally:
+            if conn is not None:
+                try:
+                    conn.close()
+                except Exception:
+                    pass
+
+
+@app.post("/workspace/close")
+def close_workspace():
+    global active_workspace, active_session_id
+    _stop_active_watcher()
+    tool_runtime.clear_previews()
+    context_engine.clear_cache()
+    active_workspace = {
+        "id": None,
+        "rootPath": None,
+        "state": "CLOSED",
+        "lastIndexedAt": None,
+        "db_path": None,
+    }
+    active_session_id = None
+    return get_envelope(True, "Workspace closed")
+
 
 @app.websocket("/chat/stream")
 async def websocket_chat_stream(websocket: WebSocket):
@@ -187,195 +438,385 @@ async def websocket_chat_stream(websocket: WebSocket):
     global active_session_id
     try:
         data = await websocket.receive_json()
-        message = data.get("message", "")
+        ws_err = ensure_active_workspace()
+        if ws_err:
+            await websocket.send_json(
+                {
+                    "type": "error",
+                    "success": False,
+                    "message": ws_err["message"],
+                    "error": ws_err["error"],
+                }
+            )
+            await websocket.close()
+            return
+
+        message = str(data.get("message", ""))
         session_id = data.get("sessionId") or active_session_id or str(uuid.uuid4())
         active_session_id = session_id
-        
-        ensure_active_workspace()
+
         db_path = active_workspace["db_path"]
         root_path = active_workspace["rootPath"]
-        
+        ws_id = active_workspace["id"]
+
         conn = db.get_connection(db_path)
-        db.create_session(conn, session_id, active_workspace["id"], datetime.now().isoformat())
-        user_msg_id = str(uuid.uuid4())
-        db.save_message(conn, user_msg_id, session_id, "user", message, datetime.now().isoformat())
-        history_rows = db.get_messages(conn, session_id)
-        conn.close()
-        
+        try:
+            db.create_session(conn, session_id, ws_id, datetime.now().isoformat())
+            user_msg_id = str(uuid.uuid4())
+            db.save_message(
+                conn, user_msg_id, session_id, "user", message, datetime.now().isoformat()
+            )
+            history_rows = db.get_messages(conn, session_id)
+        finally:
+            conn.close()
+
         messages = [{"role": r["role"], "content": r["content"]} for r in history_rows]
-        
-        workspace_files = []
-        if root_path and os.path.exists(root_path):
-            for root, dirs, files in os.walk(root_path):
-                dirs[:] = [d for d in dirs if d not in {".git", "node_modules", ".venv", "venv", ".intellego", "dist"}]
-                for f in files:
-                    full_f = os.path.join(root, f)
-                    rel_f = os.path.relpath(full_f, root_path).replace("\\", "/")
-                    if not rel_f.startswith("."):
-                        workspace_files.append(rel_f)
-                        
-        full_text = ""
-        async for chunk in agent.call_nemotron_stream(messages, workspace_files):
-            full_text += chunk
-            await websocket.send_text(chunk)
-            
-        proposed_changes = agent.parse_proposed_changes(full_text)
-        preview_ids = []
+        context_bundle = context_engine.assemble_context(
+            workspace_id=ws_id,
+            db_path=db_path,
+            root_path=root_path,
+            user_query=message,
+            workspace_state=active_workspace.get("state", "READY"),
+        )
+
+        full_clean_text = ""
+        proposed_changes: List[Dict[str, str]] = []
+        async for event in agent.stream_agent_run(
+            messages, context_bundle, root_path=root_path
+        ):
+            ev_type = event.get("type")
+            if ev_type == "stage":
+                await websocket.send_json(
+                    {
+                        "type": "stage",
+                        "stage": event.get("stage", ""),
+                        "detail": event.get("detail", ""),
+                    }
+                )
+            elif ev_type == "token":
+                tok = event.get("token", "")
+                if tok:
+                    full_clean_text += tok
+                    await websocket.send_json({"type": "token", "token": tok})
+            elif ev_type == "result":
+                full_clean_text = event.get("final_response", full_clean_text)
+                proposed_changes = event.get("proposed_changes", [])
+
+        preview_ids: List[Dict[str, Any]] = []
         for change in proposed_changes:
-            preview = tool_runtime.create_edit_preview(root_path, change["filePath"], change["content"])
+            preview = tool_runtime.create_edit_preview(
+                root_path,
+                change["filePath"],
+                change["content"],
+                operation=change.get("operation", "replace"),
+            )
             if "id" in preview:
                 preview_ids.append(preview)
-                
-        clean_text = agent.clean_agent_response(full_text)
+
+        clean_text = agent.clean_agent_response(full_clean_text)
         conn = db.get_connection(db_path)
-        asst_msg_id = str(uuid.uuid4())
-        file_refs = [p["filePath"] for p in preview_ids]
-        db.save_message(conn, asst_msg_id, session_id, "assistant", clean_text, datetime.now().isoformat(), file_refs)
-        conn.close()
-        
+        try:
+            asst_msg_id = str(uuid.uuid4())
+            file_refs = [p["filePath"] for p in preview_ids]
+            db.save_message(
+                conn,
+                asst_msg_id,
+                session_id,
+                "assistant",
+                clean_text,
+                datetime.now().isoformat(),
+                file_refs,
+            )
+        finally:
+            conn.close()
+
         if preview_ids:
-            import json
-            await websocket.send_text(f"\n\n__INTELLEGO_PREVIEW_JSON__:{json.dumps(preview_ids)}")
-            
+            await websocket.send_json({"type": "previews", "previews": preview_ids})
+
         await websocket.close()
     except WebSocketDisconnect:
         pass
+    except agent.NemotronAPIError as e:
+        try:
+            await websocket.send_json(
+                {
+                    "type": "error",
+                    "success": False,
+                    "message": "Agent Runtime error",
+                    "error": {"code": e.code, "detail": e.detail},
+                }
+            )
+            await websocket.close()
+        except Exception:
+            pass
     except Exception as e:
         try:
-            await websocket.send_json({
-                "error": {
-                    "code": "CHAT_STREAM_ERROR",
-                    "detail": str(e)
+            await websocket.send_json(
+                {
+                    "type": "error",
+                    "success": False,
+                    "message": "Agent Runtime error",
+                    "error": {
+                        "code": "CHAT_STREAM_ERROR",
+                        "detail": str(e),
+                    },
                 }
-            })
+            )
             await websocket.close()
         except Exception:
             pass
 
+
 @app.post("/chat/stream")
 async def chat_stream(req: ChatRequest):
     global active_session_id
-    ensure_active_workspace()
-        
+    ws_err = ensure_active_workspace()
+    if ws_err:
+        return JSONResponse(status_code=400, content=ws_err)
+
     session_id = req.sessionId or active_session_id or str(uuid.uuid4())
     active_session_id = session_id
-    
+
     db_path = active_workspace["db_path"]
     root_path = active_workspace["rootPath"]
-    
-    # Save user message to database
+    ws_id = active_workspace["id"]
+
     conn = db.get_connection(db_path)
-    db.create_session(conn, session_id, active_workspace["id"], datetime.now().isoformat())
-    user_msg_id = str(uuid.uuid4())
-    db.save_message(conn, user_msg_id, session_id, "user", req.message, datetime.now().isoformat())
-    
-    # Fetch conversation history
-    history_rows = db.get_messages(conn, session_id)
-    conn.close()
-    
-    messages = []
-    for r in history_rows:
-        messages.append({"role": r["role"], "content": r["content"]})
-        
-    # Get all file paths in workspace to feed to agent as context
-    workspace_files = []
-    if root_path and os.path.exists(root_path):
-        for root, dirs, files in os.walk(root_path):
-            dirs[:] = [d for d in dirs if d not in {".git", "node_modules", ".venv", "venv", ".intellego", "dist"}]
-            for f in files:
-                full_f = os.path.join(root, f)
-                rel_f = os.path.relpath(full_f, root_path).replace("\\", "/")
-                if not rel_f.startswith("."):
-                    workspace_files.append(rel_f)
-                
+    try:
+        db.create_session(conn, session_id, ws_id, datetime.now().isoformat())
+        user_msg_id = str(uuid.uuid4())
+        db.save_message(
+            conn, user_msg_id, session_id, "user", req.message, datetime.now().isoformat()
+        )
+        history_rows = db.get_messages(conn, session_id)
+    finally:
+        conn.close()
+
+    messages = [{"role": r["role"], "content": r["content"]} for r in history_rows]
+    context_bundle = context_engine.assemble_context(
+        workspace_id=ws_id,
+        db_path=db_path,
+        root_path=root_path,
+        user_query=req.message,
+        workspace_state=active_workspace.get("state", "READY"),
+    )
+
     async def generate_response():
-        full_text = ""
-        # Stream response from Nemotron
-        async for chunk in agent.call_nemotron_stream(messages, workspace_files):
-            full_text += chunk
-            yield chunk
-            
-        # Parse any proposed changes at the end of the text
-        proposed_changes = agent.parse_proposed_changes(full_text)
-        preview_ids = []
+        full_clean_text = ""
+        proposed_changes: List[Dict[str, str]] = []
+        try:
+            async for event in agent.stream_agent_run(
+                messages, context_bundle, root_path=root_path
+            ):
+                ev_type = event.get("type")
+                if ev_type == "token":
+                    tok = event.get("token", "")
+                    if tok:
+                        full_clean_text += tok
+                        yield tok
+                elif ev_type == "result":
+                    full_clean_text = event.get("final_response", full_clean_text)
+                    proposed_changes = event.get("proposed_changes", [])
+        except agent.NemotronAPIError as e:
+            yield f"\nError [{e.code}]: {e.detail}"
+            return
+        except Exception as e:
+            yield f"\nError [CHAT_STREAM_ERROR]: {e}"
+            return
+
+        preview_ids: List[Dict[str, Any]] = []
         for change in proposed_changes:
-            # Create the edit preview in tool runtime
-            preview = tool_runtime.create_edit_preview(root_path, change["filePath"], change["content"])
+            preview = tool_runtime.create_edit_preview(
+                root_path,
+                change["filePath"],
+                change["content"],
+                operation=change.get("operation", "replace"),
+            )
             if "id" in preview:
                 preview_ids.append(preview)
-                
-        # Save assistant message in DB (with XML tags cleaned for chat view)
-        clean_text = agent.clean_agent_response(full_text)
-        conn = db.get_connection(db_path)
-        asst_msg_id = str(uuid.uuid4())
-        
-        file_refs = [p["filePath"] for p in preview_ids]
-        db.save_message(conn, asst_msg_id, session_id, "assistant", clean_text, datetime.now().isoformat(), file_refs)
-        conn.close()
-        
-        # If there are previews, send a payload token at the very end
+
+        clean_text = agent.clean_agent_response(full_clean_text)
+        conn_inner = db.get_connection(db_path)
+        try:
+            asst_msg_id = str(uuid.uuid4())
+            file_refs = [p["filePath"] for p in preview_ids]
+            db.save_message(
+                conn_inner,
+                asst_msg_id,
+                session_id,
+                "assistant",
+                clean_text,
+                datetime.now().isoformat(),
+                file_refs,
+            )
+        finally:
+            conn_inner.close()
+
         if preview_ids:
-            import json
             yield f"\n\n__INTELLEGO_PREVIEW_JSON__:{json.dumps(preview_ids)}"
 
     return StreamingResponse(generate_response(), media_type="text/plain")
 
+
 @app.get("/session/history")
 def get_session_history(sessionId: Optional[str] = None):
     session_id = sessionId or active_session_id
     if not session_id or not active_workspace["id"]:
         return get_envelope(True, "No session active", {"messages": []})
-        
+
     db_path = active_workspace["db_path"]
     conn = db.get_connection(db_path)
-    messages = db.get_messages(conn, session_id)
-    conn.close()
-    
+    try:
+        messages = db.get_messages(conn, session_id)
+    finally:
+        conn.close()
+
     return get_envelope(True, "Session history retrieved", {"messages": messages})
 
-class EditPreviewRequest(BaseModel):
-    filePath: Optional[str] = None
-    file_path: Optional[str] = None
-    proposedContent: Optional[str] = None
-    proposed_content: Optional[str] = None
-    operation: Optional[str] = "replace"
 
-    @property
-    def target_file(self) -> str:
-        return (self.filePath or self.file_path or "").strip()
+@app.post("/session/clear")
+def clear_session(
+    req: Optional[ClearSessionRequest] = Body(default=None),
+    sessionId: Optional[str] = None,
+):
+    ws_err = ensure_active_workspace()
+    if ws_err:
+        return ws_err
 
-    @property
-    def content(self) -> str:
-        return self.proposedContent if self.proposedContent is not None else (self.proposed_content or "")
+    target_sid = (req.sessionId if req else None) or sessionId or active_session_id
+    if not target_sid:
+        return get_envelope(
+            True,
+            "No active session to clear",
+            {"sessionId": None, "clearedCount": 0},
+        )
+
+    conn = db.get_connection(active_workspace["db_path"])
+    try:
+        cleared = db.clear_session_messages(conn, target_sid)
+    finally:
+        conn.close()
+
+    return get_envelope(
+        True,
+        "Session history cleared",
+        {"sessionId": target_sid, "clearedCount": cleared},
+    )
+
+
+@app.get("/memory")
+def get_memory(limit: int = 20):
+    ws_err = ensure_active_workspace()
+    if ws_err:
+        return ws_err
+
+    conn = db.get_connection(active_workspace["db_path"])
+    try:
+        items = db.get_project_memory(conn, active_workspace["id"], limit=limit)
+    finally:
+        conn.close()
+
+    return get_envelope(
+        True,
+        "Project memory retrieved",
+        {"items": items, "total": len(items)},
+    )
+
+
+@app.post("/memory")
+def upsert_memory(req: MemoryUpsertRequest):
+    ws_err = ensure_active_workspace()
+    if ws_err:
+        return ws_err
+
+    conn = db.get_connection(active_workspace["db_path"])
+    try:
+        item = db.upsert_project_memory(
+            conn,
+            active_workspace["id"],
+            req.key,
+            req.category,
+            req.value,
+        )
+    except ValueError as e:
+        return get_envelope(
+            False,
+            str(e),
+            error={"code": "INVALID_MEMORY_KEY", "detail": str(e)},
+        )
+    finally:
+        conn.close()
+
+    return get_envelope(True, "Project memory saved", item)
+
+
+@app.post("/tool/search")
+def tool_search(req: ToolSearchRequest):
+    ws_err = ensure_active_workspace()
+    if ws_err:
+        return ws_err
+
+    max_results = req.maxResults if req.maxResults is not None else (req.max_results or 25)
+    try:
+        results = tool_runtime.search_workspace(
+            active_workspace["rootPath"],
+            req.query,
+            max_results=max_results,
+            subpath=req.subpath,
+        )
+    except ValueError as e:
+        return get_envelope(
+            False,
+            str(e),
+            error={"code": "SEARCH_REJECTED", "detail": str(e)},
+        )
+
+    return get_envelope(
+        True,
+        "Workspace search completed",
+        {"results": results, "total": len(results)},
+    )
 
-class ApplyEditRequest(BaseModel):
-    previewId: Optional[str] = None
-    preview_id: Optional[str] = None
 
 @app.post("/edit/preview")
 def create_preview(req: EditPreviewRequest):
-    ensure_active_workspace()
-    root_path = active_workspace.get("rootPath")
-    if not root_path:
-        return get_envelope(False, "No active workspace open", error={"code": "NO_ACTIVE_WORKSPACE", "detail": "A workspace must be open before requesting an edit preview."})
+    ws_err = ensure_active_workspace()
+    if ws_err:
+        return ws_err
 
+    root_path = active_workspace.get("rootPath")
     if not req.target_file:
-        return get_envelope(False, "filePath is required", error={"code": "MISSING_FILE_PATH", "detail": "Target file path must be specified."})
+        return get_envelope(
+            False,
+            "filePath is required",
+            error={
+                "code": "MISSING_FILE_PATH",
+                "detail": "Target file path must be specified.",
+            },
+        )
 
     preview = tool_runtime.create_edit_preview(
         workspace_root=root_path,
         file_path_rel=req.target_file,
         proposed_content=req.content,
-        operation=req.operation or "replace"
+        operation=req.operation or "replace",
     )
 
     if "error" in preview:
-        return get_envelope(False, preview["error"], error={"code": "PREVIEW_ERROR", "detail": preview["error"]})
+        return get_envelope(
+            False,
+            preview["error"],
+            error={"code": "PREVIEW_ERROR", "detail": preview["error"]},
+        )
 
     return get_envelope(True, "Edit preview generated successfully", preview)
 
+
 @app.post("/edit/apply")
-def apply_edit(req: Optional[ApplyEditRequest] = None, previewId: Optional[str] = Body(None, embed=True)):
+def apply_edit(
+    req: Optional[ApplyEditRequest] = None,
+    previewId: Optional[str] = Body(None, embed=True),
+):
     pid = None
     if req and (req.previewId or req.preview_id):
         pid = req.previewId or req.preview_id
@@ -383,145 +824,226 @@ def apply_edit(req: Optional[ApplyEditRequest] = None, previewId: Optional[str]
         pid = previewId
 
     if not pid or not pid.strip():
-        return get_envelope(False, "previewId is required", error={"code": "INVALID_PREVIEW_ID", "detail": "A valid preview ID is strictly required before changes can be applied."})
+        return get_envelope(
+            False,
+            "previewId is required",
+            error={
+                "code": "INVALID_PREVIEW_ID",
+                "detail": "A valid preview ID is strictly required before changes can be applied.",
+            },
+        )
 
     result = tool_runtime.apply_edit(pid.strip())
     if result.get("success"):
-        return get_envelope(True, result["message"], {"applied": True, "previewId": pid.strip()})
-    else:
-        err_msg = result.get("error", "Failed to apply edit")
-        err_code = "PREVIEW_EXPIRED" if "expired" in err_msg.lower() else "APPLY_REJECTED"
-        return get_envelope(False, err_msg, error={"code": err_code, "detail": err_msg})
+        return get_envelope(
+            True, result["message"], {"applied": True, "previewId": pid.strip()}
+        )
+
+    err_msg = result.get("error", "Failed to apply edit")
+    err_code = "PREVIEW_EXPIRED" if "expired" in err_msg.lower() else "APPLY_REJECTED"
+    return get_envelope(
+        False, err_msg, error={"code": err_code, "detail": err_msg}
+    )
+
 
 @app.get("/git/status")
 def git_status():
-    if not active_workspace.get("id") or not active_workspace.get("rootPath"):
-        return get_envelope(False, "No active workspace open", error={"code": "NO_ACTIVE_WORKSPACE", "detail": "A workspace must be opened before checking git status."})
-        
+    ws_err = ensure_active_workspace()
+    if ws_err:
+        return ws_err
+
     root_path = active_workspace["rootPath"]
-    import subprocess
     try:
-        # Run git status --porcelain to get a clean list of changes
         result = subprocess.run(
-            ["git", "status", "--porcelain"], 
-            cwd=root_path, 
-            capture_output=True, 
-            text=True, 
-            check=False
+            ["git", "status", "--porcelain"],
+            cwd=root_path,
+            capture_output=True,
+            text=True,
+            check=False,
         )
         if result.returncode != 0:
-            # Not a git repo or git not found
-            return get_envelope(True, "Not a git repository or git error", {"status": "untracked", "changes": []})
-            
+            return get_envelope(
+                True,
+                "Not a git repository or git error",
+                {"status": "untracked", "changes": []},
+            )
+
         changes = []
         for line in result.stdout.splitlines():
             if len(line) > 3:
                 state = line[:2].strip()
                 file_path = line[3:].strip().strip('"')
                 changes.append({"file": file_path, "state": state})
-                
-        return get_envelope(True, "Git status retrieved", {"status": "tracked", "changes": changes})
+
+        return get_envelope(
+            True, "Git status retrieved", {"status": "tracked", "changes": changes}
+        )
     except Exception as e:
-        return get_envelope(False, "Failed to check git status", error={"code": "GIT_STATUS_FAILED", "detail": str(e)})
+        return get_envelope(
+            False,
+            "Failed to check git status",
+            error={"code": "GIT_STATUS_FAILED", "detail": str(e)},
+        )
 
-class CommitRequest(BaseModel):
-    message: str
 
 @app.post("/git/commit")
 def git_commit(req: CommitRequest):
-    if not active_workspace.get("id") or not active_workspace.get("rootPath"):
-        return get_envelope(False, "No active workspace open", error={"code": "NO_ACTIVE_WORKSPACE", "detail": "A workspace must be opened before committing."})
+    ws_err = ensure_active_workspace()
+    if ws_err:
+        return ws_err
 
     if not req.message or not req.message.strip():
-        return get_envelope(False, "Commit message cannot be empty", error={"code": "EMPTY_COMMIT_MESSAGE", "detail": "A descriptive commit message is required."})
-        
+        return get_envelope(
+            False,
+            "Commit message cannot be empty",
+            error={
+                "code": "EMPTY_COMMIT_MESSAGE",
+                "detail": "A descriptive commit message is required.",
+            },
+        )
+
     root_path = active_workspace["rootPath"]
-    import subprocess
     try:
-        # Stage all changes
-        add_res = subprocess.run(["git", "add", "."], cwd=root_path, capture_output=True, text=True, check=False)
+        add_res = subprocess.run(
+            ["git", "add", "."],
+            cwd=root_path,
+            capture_output=True,
+            text=True,
+            check=False,
+        )
         if add_res.returncode != 0:
-            err_detail = (add_res.stderr or add_res.stdout or "Failed to stage changes with git add.").strip()
-            err_code = "NOT_A_GIT_REPO" if "not a git repository" in err_detail.lower() else "GIT_ADD_FAILED"
-            return get_envelope(False, "Git add failed", error={"code": err_code, "detail": err_detail})
+            err_detail = (
+                add_res.stderr or add_res.stdout or "Failed to stage changes with git add."
+            ).strip()
+            err_code = (
+                "NOT_A_GIT_REPO"
+                if "not a git repository" in err_detail.lower()
+                else "GIT_ADD_FAILED"
+            )
+            return get_envelope(
+                False, "Git add failed", error={"code": err_code, "detail": err_detail}
+            )
 
-        # Commit
-        commit_res = subprocess.run(["git", "commit", "-m", req.message.strip()], cwd=root_path, capture_output=True, text=True, check=False)
+        commit_res = subprocess.run(
+            ["git", "commit", "-m", req.message.strip()],
+            cwd=root_path,
+            capture_output=True,
+            text=True,
+            check=False,
+        )
         if commit_res.returncode != 0:
-            err_detail = (commit_res.stderr or commit_res.stdout or "Git commit command failed.").strip()
-            err_code = "NOTHING_TO_COMMIT" if "nothing to commit" in err_detail.lower() else "GIT_COMMIT_FAILED"
-            err_msg = "Nothing to commit, working tree is clean" if err_code == "NOTHING_TO_COMMIT" else "Git commit failed"
-            return get_envelope(False, err_msg, error={"code": err_code, "detail": err_detail})
+            err_detail = (
+                commit_res.stderr or commit_res.stdout or "Git commit command failed."
+            ).strip()
+            err_code = (
+                "NOTHING_TO_COMMIT"
+                if "nothing to commit" in err_detail.lower()
+                else "GIT_COMMIT_FAILED"
+            )
+            err_msg = (
+                "Nothing to commit, working tree is clean"
+                if err_code == "NOTHING_TO_COMMIT"
+                else "Git commit failed"
+            )
+            return get_envelope(
+                False, err_msg, error={"code": err_code, "detail": err_detail}
+            )
 
-        return get_envelope(True, "Changes committed successfully", {"message": req.message.strip(), "output": commit_res.stdout.strip()})
+        return get_envelope(
+            True,
+            "Changes committed successfully",
+            {"message": req.message.strip(), "output": commit_res.stdout.strip()},
+        )
     except Exception as e:
-        return get_envelope(False, "Failed to commit changes", error={"code": "GIT_COMMIT_ERROR", "detail": str(e)})
+        return get_envelope(
+            False,
+            "Failed to commit changes",
+            error={"code": "GIT_COMMIT_ERROR", "detail": str(e)},
+        )
+
 
 @app.get("/workspace/symbols")
 def get_workspace_symbols(kind: Optional[str] = None, query: Optional[str] = None):
     if not active_workspace.get("id") or not active_workspace.get("db_path"):
         return get_envelope(True, "No workspace open", {"symbols": [], "total": 0})
-        
+
     db_path = active_workspace["db_path"]
+    conn = None
     try:
         conn = db.get_connection(db_path)
         symbols = db.get_symbols(conn, active_workspace["id"], kind=kind, query=query)
-        conn.close()
-        return get_envelope(True, "Symbols retrieved successfully", {"symbols": symbols, "total": len(symbols)})
+        return get_envelope(
+            True,
+            "Symbols retrieved successfully",
+            {"symbols": symbols, "total": len(symbols)},
+        )
     except Exception as e:
-        return get_envelope(False, "Failed to retrieve symbols", error={"code": "SYMBOLS_QUERY_FAILED", "detail": str(e)})
+        return get_envelope(
+            False,
+            "Failed to retrieve symbols",
+            error={"code": "SYMBOLS_QUERY_FAILED", "detail": str(e)},
+        )
+    finally:
+        if conn is not None:
+            try:
+                conn.close()
+            except Exception:
+                pass
 
-@app.get("/config")
-def get_config():
-    # Return effective configuration
-    config = {
+
+def _resolve_port(request: Optional[Request] = None) -> int:
+    env_port = os.getenv("ENGINE_PORT")
+    if env_port:
+        try:
+            return int(env_port)
+        except ValueError:
+            pass
+    if request is not None and request.url.port:
+        return int(request.url.port)
+    return 8000
+
+
+def _build_safe_config_data(request: Optional[Request] = None) -> Dict[str, Any]:
+    return {
         "modelName": agent.MODEL_NAME,
         "apiBase": agent.API_URL,
-        "hasApiKey": bool(agent.NEMOTRON_API_KEY)
+        "hasApiKey": bool(agent._get_effective_api_key()),
+        "host": "127.0.0.1",
+        "port": _resolve_port(request),
+        "specVersion": SPEC_VERSION,
     }
-    return get_envelope(True, "Configuration retrieved", config)
 
-class UpdateConfigRequest(BaseModel):
-    modelName: Optional[str] = None
-    apiBase: Optional[str] = None
-    apiKey: Optional[str] = None
+
+@app.get("/config")
+def get_config(request: Request):
+    return get_envelope(True, "Configuration retrieved", _build_safe_config_data(request))
+
 
 @app.post("/config")
-def update_config(req: UpdateConfigRequest):
+def update_config(req: UpdateConfigRequest, request: Request):
     if req.modelName:
         agent.MODEL_NAME = req.modelName
     if req.apiBase:
         agent.API_URL = req.apiBase
     if req.apiKey:
         agent.NEMOTRON_API_KEY = req.apiKey
-        # Write to environment in-memory
         os.environ["NEMOTRON_API_KEY"] = req.apiKey
-        
-    return get_envelope(True, "Configuration updated successfully", {
-        "modelName": agent.MODEL_NAME,
-        "apiBase": agent.API_URL,
-        "hasApiKey": bool(agent.NEMOTRON_API_KEY)
-    })
 
-@app.post("/workspace/close")
-def close_workspace():
-    global active_workspace, active_session_id
-    tool_runtime.clear_previews()
-    active_workspace = {
-        "id": None,
-        "rootPath": None,
-        "state": "CLOSED",
-        "lastIndexedAt": None,
-        "db_path": None
-    }
-    active_session_id = None
-    return get_envelope(True, "Workspace closed")
+    return get_envelope(
+        True,
+        "Configuration updated successfully",
+        _build_safe_config_data(request),
+    )
+
 
 def hashlib_path(path: str) -> str:
     """Generate a unique deterministic ID for a workspace path."""
-    return hashlib_md5(path.lower().encode("utf-8")).hexdigest()
+    return hashlib.md5(path.lower().encode("utf-8")).hexdigest()
 
-def hashlib_md5(data: bytes):
-    import hashlib
-    return hashlib.md5(data)
 
+if __name__ == "__main__":
+    uvicorn.run(
+        "main:app",
+        host="127.0.0.1",
+        port=int(os.getenv("ENGINE_PORT", "8000")),
+    )
```

### `engine/test_suite.py`

```diff
diff --git a/engine/test_suite.py b/engine/test_suite.py
index 884ae33..45a73d2 100644
--- a/engine/test_suite.py
+++ b/engine/test_suite.py
@@ -1,26 +1,71 @@
+import asyncio
+import json
 import os
+import shutil
+import subprocess
 import sys
 import tempfile
-import shutil
+import time
 import unittest
-import json
+from unittest.mock import patch
+
 from starlette.testclient import TestClient
 
 # Add engine directory to sys.path
-sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
+ENGINE_DIR = os.path.dirname(os.path.abspath(__file__))
+sys.path.insert(0, ENGINE_DIR)
 
-import main
+import agent
+import context_engine
 import database as db
+import main
 import scanner
 import tool_runtime
-import agent
+
+
+class _MockStreamResponse:
+    def __init__(self, status_code: int, lines=None, body: bytes = b"", headers=None):
+        self.status_code = status_code
+        self._lines = lines or []
+        self._body = body
+        self.headers = headers or {}
+
+    async def aread(self) -> bytes:
+        return self._body
+
+    async def aiter_lines(self):
+        for line in self._lines:
+            yield line
+
+    async def __aenter__(self):
+        return self
+
+    async def __aexit__(self, exc_type, exc, tb):
+        return False
+
 
 class IntellegoEngineTestSuite(unittest.TestCase):
     @classmethod
     def setUpClass(cls):
+        cls._prev_mock_env = os.environ.get("INTELLEGO_MOCK_LLM")
+        os.environ["INTELLEGO_MOCK_LLM"] = "1"
+        cls._orig_model_name = agent.MODEL_NAME
+        cls._orig_api_url = agent.API_URL
+        cls._orig_api_key = agent.NEMOTRON_API_KEY
         cls.client = TestClient(main.app)
 
+    @classmethod
+    def tearDownClass(cls):
+        if cls._prev_mock_env is None:
+            os.environ.pop("INTELLEGO_MOCK_LLM", None)
+        else:
+            os.environ["INTELLEGO_MOCK_LLM"] = cls._prev_mock_env
+        agent.MODEL_NAME = cls._orig_model_name
+        agent.API_URL = cls._orig_api_url
+        agent.NEMOTRON_API_KEY = cls._orig_api_key
+
     def setUp(self):
+        os.environ["INTELLEGO_MOCK_LLM"] = "1"
         # Create a fresh temporary directory for testing workspace operations
         self.test_dir = tempfile.mkdtemp(prefix="intellego_test_ws_")
         # Create a sample python file and js file
@@ -50,8 +95,12 @@ function renderApp() {
 """)
 
     def tearDown(self):
-        # Close workspace on engine
+        # Close workspace on engine (synchronously stops watcher & clears caches)
         self.client.post("/workspace/close")
+        agent.MODEL_NAME = self._orig_model_name
+        agent.API_URL = self._orig_api_url
+        agent.NEMOTRON_API_KEY = self._orig_api_key
+        os.environ["INTELLEGO_MOCK_LLM"] = "1"
         # Clean up temporary directory
         if os.path.exists(self.test_dir):
             shutil.rmtree(self.test_dir, ignore_errors=True)
@@ -62,6 +111,7 @@ function renderApp() {
         self.assertEqual(resp.status_code, 200)
         data = resp.json()
         self.assertTrue(data.get("success"))
+        self.assertEqual(data.get("specVersion"), "spec-v1.0.0")
         self.assertEqual(data.get("data", {}).get("status"), "ok")
 
     # 2. Workspace Open - Path Validation
@@ -250,7 +300,6 @@ class Calculator:
         self.client.post("/workspace/open", json={"path": self.test_dir})
 
         # Initialize git repo in test dir
-        import subprocess
         subprocess.run(["git", "init"], cwd=self.test_dir, capture_output=True, check=True)
         subprocess.run(["git", "config", "user.name", "Intellego Test"], cwd=self.test_dir, capture_output=True, check=True)
         subprocess.run(["git", "config", "user.email", "test@intellego.ai"], cwd=self.test_dir, capture_output=True, check=True)
@@ -346,7 +395,6 @@ class Calculator:
 
     # 15. Git commit on clean tree returns NOTHING_TO_COMMIT
     def test_15_git_commit_clean_tree(self):
-        import subprocess
         self.client.post("/workspace/open", json={"path": self.test_dir})
         subprocess.run(["git", "init"], cwd=self.test_dir, capture_output=True, check=True)
         subprocess.run(["git", "config", "user.name", "Intellego Test"], cwd=self.test_dir, capture_output=True, check=True)
@@ -373,5 +421,578 @@ class Calculator:
         self.client.post("/workspace/close")
         self.assertNotIn(pid, tool_runtime.pending_previews)
 
+    # 17. Absence of demo_cli.py and no silent '.' auto-open
+    def test_17_no_demo_cli_and_no_silent_auto_open(self):
+        self.assertFalse(
+            os.path.exists(os.path.join(ENGINE_DIR, "demo_cli.py")),
+            "demo_cli.py violates GEMINI.md §6 and must remain deleted",
+        )
+        self.client.post("/workspace/close")
+
+        # HTTP endpoints must reject cleanly with NO_ACTIVE_WORKSPACE
+        for method, path, kwargs in [
+            ("post", "/edit/preview", {"json": {"filePath": "x.py", "proposedContent": "1"}}),
+            ("post", "/chat/stream", {"json": {"message": "hello"}}),
+            ("get", "/memory", {}),
+            ("post", "/memory", {"json": {"key": "k", "category": "c", "value": "v"}}),
+            ("post", "/tool/search", {"json": {"query": "hello"}}),
+            ("post", "/session/clear", {"json": {}}),
+            ("post", "/workspace/index", {}),
+            ("get", "/git/status", {}),
+            ("post", "/git/commit", {"json": {"message": "x"}}),
+        ]:
+            resp = getattr(self.client, method)(path, **kwargs)
+            payload = resp.json()
+            self.assertFalse(payload.get("success"), f"Expected failure on {path}")
+            self.assertEqual(payload.get("specVersion"), "spec-v1.0.0")
+            self.assertEqual(payload.get("error", {}).get("code"), "NO_ACTIVE_WORKSPACE")
+
+        # WebSocket /chat/stream must return typed error frame NO_ACTIVE_WORKSPACE
+        with self.client.websocket_connect("/chat/stream") as ws:
+            ws.send_json({"message": "hello without workspace"})
+            frame = ws.receive_json()
+            self.assertEqual(frame.get("type"), "error")
+            self.assertEqual(frame.get("error", {}).get("code"), "NO_ACTIVE_WORKSPACE")
+
+    # 18. Tree-sitter Python/JS/TS/TSX AST extraction & cross-file dependsOn edges
+    def test_18_treesitter_ast_extraction_and_depends_on(self):
+        os.makedirs(os.path.join(self.test_dir, "pkg"), exist_ok=True)
+        with open(os.path.join(self.test_dir, "pkg", "math_utils.py"), "w", encoding="utf-8") as f:
+            f.write("""API_VERSION = 1
+
+async def compute_sum(a: int, b: int) -> int:
+    return a + b
+""")
+        with open(os.path.join(self.test_dir, "pkg", "runner.py"), "w", encoding="utf-8") as f:
+            f.write("""from pkg.math_utils import compute_sum
+
+class Runner:
+    async def run(self):
+        return await compute_sum(2, 3)
+""")
+        with open(os.path.join(self.test_dir, "types.ts"), "w", encoding="utf-8") as f:
+            f.write("""export interface UserProfile {
+    name: string;
+}
+
+export const formatGreeting = (name: string): string => `Hi ${name}`;
+""")
+        with open(os.path.join(self.test_dir, "Widget.tsx"), "w", encoding="utf-8") as f:
+            f.write("""import { formatGreeting } from './types';
+
+export function Widget() {
+    return formatGreeting('Intellego');
+}
+""")
+        # Broken file to verify parser resilience
+        with open(os.path.join(self.test_dir, "broken.py"), "w", encoding="utf-8") as f:
+            f.write("""def valid_before_error():
+    return 1
+
+def broken_syntax(:
+    pass
+""")
+
+        symbols = scanner.scan_workspace(self.test_dir)
+        by_id = {s["id"]: s for s in symbols}
+
+        self.assertIn("pkg/math_utils.py::API_VERSION", by_id)
+        self.assertEqual(by_id["pkg/math_utils.py::API_VERSION"]["kind"], "variable")
+        self.assertIn("pkg/math_utils.py::compute_sum", by_id)
+        self.assertEqual(by_id["pkg/math_utils.py::compute_sum"]["kind"], "function")
+        self.assertIn("pkg/runner.py::Runner", by_id)
+        self.assertIn("pkg/runner.py::run", by_id)
+        self.assertIn("types.ts::UserProfile", by_id)
+        self.assertIn("types.ts::formatGreeting", by_id)
+        self.assertEqual(by_id["types.ts::formatGreeting"]["kind"], "function")
+        self.assertIn("Widget.tsx::Widget", by_id)
+        self.assertIn("broken.py::valid_before_error", by_id)
+
+        # Verify cross-file depends_on / dependsOn edges
+        run_deps = by_id["pkg/runner.py::run"]["dependsOn"]
+        self.assertIn("pkg/math_utils.py::compute_sum", run_deps)
+
+        widget_deps = by_id["Widget.tsx::Widget"]["dependsOn"]
+        self.assertIn("types.ts::formatGreeting", widget_deps)
+
+    # 19. SHA-256 incremental indexing
+    def test_19_sha256_incremental_indexing(self):
+        open_resp = self.client.post("/workspace/open", json={"path": self.test_dir}).json()
+        ws_id = open_resp["data"]["id"]
+        self.client.post("/workspace/index")
+
+        db_path = os.path.join(self.test_dir, ".intellego", "workspace.db")
+        conn = db.get_connection(db_path)
+        try:
+            hashes_initial = db.get_file_hashes(conn, ws_id)
+            symbols_initial = db.get_symbols(conn, ws_id)
+        finally:
+            conn.close()
+
+        self.assertIn("calc.py", hashes_initial)
+        self.assertIn("index.js", hashes_initial)
+
+        # No changes -> 0 scanned files
+        no_change = scanner.scan_workspace_incremental(
+            self.test_dir, hashes_initial, existing_symbols=symbols_initial
+        )
+        self.assertEqual(no_change["scanned_files"], [])
+        self.assertEqual(no_change["removed_files"], [])
+        self.assertIn("calc.py", no_change["skipped_files"])
+
+        # Modify calc.py, add extra.py, remove index.js
+        with open(os.path.join(self.test_dir, "calc.py"), "w", encoding="utf-8") as f:
+            f.write("""def divide(a: int, b: int) -> float:
+    return a / b
+""")
+        with open(os.path.join(self.test_dir, "extra.py"), "w", encoding="utf-8") as f:
+            f.write("""def extra_fn():
+    return 42
+""")
+        os.remove(os.path.join(self.test_dir, "index.js"))
+
+        delta = scanner.scan_workspace_incremental(
+            self.test_dir, hashes_initial, existing_symbols=symbols_initial
+        )
+        self.assertEqual(sorted(delta["scanned_files"]), ["calc.py", "extra.py"])
+        self.assertEqual(delta["removed_files"], ["index.js"])
+
+        conn = db.get_connection(db_path)
+        try:
+            db.save_symbols_incremental(
+                conn,
+                ws_id,
+                delta["symbols_by_file"],
+                delta["removed_files"],
+                delta["updated_hashes"],
+                root_path=self.test_dir,
+            )
+            # Clean stale removed file hash record if updated_hashes only has active files
+            remaining_hashes = db.get_file_hashes(conn, ws_id)
+            remaining_symbols = db.get_symbols(conn, ws_id)
+        finally:
+            conn.close()
+
+        self.assertNotIn("index.js", remaining_hashes)
+        self.assertIn("extra.py", remaining_hashes)
+        sym_names = [s["name"] for s in remaining_symbols]
+        self.assertIn("divide", sym_names)
+        self.assertIn("extra_fn", sym_names)
+        self.assertNotIn("AppView", sym_names)
+
+    # 20. Watchdog incremental RE-INDEXING & clean stop
+    def test_20_watchdog_reindexing_and_clean_stop(self):
+        # Test WorkspaceWatcher ignore filter & debounce directly
+        events = []
+        watcher = scanner.WorkspaceWatcher(
+            self.test_dir,
+            on_files_changed=lambda paths: events.append(paths),
+            debounce_seconds=0.15,
+        )
+        watcher.start()
+        try:
+            self.assertTrue(watcher.is_running)
+            ignored_dir = os.path.join(self.test_dir, "node_modules")
+            os.makedirs(ignored_dir, exist_ok=True)
+            with open(os.path.join(ignored_dir, "lib.js"), "w", encoding="utf-8") as f:
+                f.write("export const x = 1;")
+            with open(os.path.join(self.test_dir, "watched_mod.py"), "w", encoding="utf-8") as f:
+                f.write("def watched_fn():\n    return 99\n")
+
+            deadline = time.time() + 3.0
+            while time.time() < deadline and not events:
+                time.sleep(0.05)
+
+            flattened = [p for batch in events for p in batch]
+            self.assertIn("watched_mod.py", flattened)
+            self.assertFalse(any("node_modules" in p for p in flattened))
+        finally:
+            watcher.stop(timeout=3.0)
+        self.assertFalse(watcher.is_running)
+
+        # Test main.py wired watcher updates SQLite symbols on file save & stops cleanly on close
+        self.client.post("/workspace/open", json={"path": self.test_dir})
+        self.client.post("/workspace/index")
+        self.assertIsNotNone(main._active_watcher)
+        self.assertTrue(main._active_watcher.is_running)
+
+        initial_indexed_at = (
+            self.client.get("/workspace/status").json().get("data", {}).get("lastIndexedAt")
+        )
+
+        with open(os.path.join(self.test_dir, "live_added.py"), "w", encoding="utf-8") as f:
+            f.write("def live_added_symbol():\n    return 'ok'\n")
+
+        # Poll in-memory /workspace/status (no SQLite I/O that could reset Win32 watcher batching)
+        deadline = time.time() + 5.0
+        reindexed = False
+        while time.time() < deadline:
+            st = self.client.get("/workspace/status").json().get("data", {})
+            if st.get("lastIndexedAt") != initial_indexed_at and st.get("state") == "READY":
+                reindexed = True
+                break
+            time.sleep(0.1)
+
+        self.assertTrue(reindexed, "Watcher should trigger incremental re-index and return READY")
+        syms = self.client.get("/workspace/symbols?query=live_added_symbol").json()["data"]["symbols"]
+        found = any(s["name"] == "live_added_symbol" for s in syms)
+        self.assertTrue(found, "Watcher should incrementally index live_added_symbol")
+
+        self.client.post("/workspace/close")
+        self.assertIsNone(main._active_watcher)
+
+    # 21. Context Engine retrieval, 1-hop dependencies, memory, git, LKG fallback & token budget
+    def test_21_context_engine_retrieval_lkg_and_budget(self):
+        with open(os.path.join(self.test_dir, "consumer.py"), "w", encoding="utf-8") as f:
+            f.write("""from calc import multiply
+
+def compute_area(w: int, h: int) -> int:
+    return multiply(w, h)
+""")
+
+        subprocess.run(["git", "init"], cwd=self.test_dir, capture_output=True, check=True)
+        subprocess.run(["git", "config", "user.name", "Intellego Test"], cwd=self.test_dir, capture_output=True, check=True)
+        subprocess.run(["git", "config", "user.email", "test@intellego.ai"], cwd=self.test_dir, capture_output=True, check=True)
+        subprocess.run(["git", "add", "."], cwd=self.test_dir, capture_output=True, check=True)
+        subprocess.run(["git", "commit", "-m", "feat: add consumer"], cwd=self.test_dir, capture_output=True, check=True)
+
+        open_data = self.client.post("/workspace/open", json={"path": self.test_dir}).json()["data"]
+        ws_id = open_data["id"]
+        self.client.post("/workspace/index")
+        self.client.post("/memory", json={
+            "key": "coding_style",
+            "category": "convention",
+            "value": "Use explicit type hints everywhere"
+        })
+
+        db_path = os.path.join(self.test_dir, ".intellego", "workspace.db")
+        bundle = context_engine.assemble_context(
+            ws_id,
+            db_path,
+            self.test_dir,
+            "How does compute_area work?",
+            workspace_state="READY",
+            token_budget=2200,
+        )
+        self.assertFalse(bundle["degraded"])
+        self.assertEqual(bundle["source"], "graph")
+        self.assertLessEqual(bundle["estimated_tokens"], 2200)
+        self.assertGreater(bundle["baseline_tokens"], 0)
+        sym_names = [s["name"] for s in bundle["matched_symbols"]]
+        self.assertIn("compute_area", sym_names)
+        self.assertIn("multiply", sym_names)  # 1-hop dependency
+        self.assertTrue(any("Use explicit type hints everywhere" in m["value"] for m in bundle["memory_items"]))
+        self.assertTrue(any("feat: add consumer" in c for c in bundle["git_commits"]))
+
+        # LKG fallback during RE-INDEXING
+        lkg = context_engine.assemble_context(
+            ws_id,
+            db_path,
+            self.test_dir,
+            "Different query during reindex",
+            workspace_state="RE-INDEXING",
+            token_budget=2200,
+        )
+        self.assertTrue(lkg["degraded"])
+        self.assertEqual(lkg["source"], "last_known_good")
+        self.assertIn("compute_area", lkg["context_text"])
+
+        # Tight token budget check
+        tight = context_engine.assemble_context(
+            ws_id,
+            db_path,
+            self.test_dir,
+            "How does compute_area work?",
+            workspace_state="READY",
+            token_budget=60,
+        )
+        self.assertLessEqual(tight["estimated_tokens"], 60)
+
+    # 22. Search workspace & path-escape rejection
+    def test_22_search_workspace_and_path_escape_rejection(self):
+        self.client.post("/workspace/open", json={"path": self.test_dir})
+
+        ok_resp = self.client.post("/tool/search", json={"query": "Calculator", "maxResults": 10}).json()
+        self.assertTrue(ok_resp["success"])
+        self.assertEqual(ok_resp["specVersion"], "spec-v1.0.0")
+        results = ok_resp["data"]["results"]
+        self.assertTrue(any(r["filePath"] == "calc.py" for r in results))
+
+        # Path traversal rejected via API and directly
+        bad_resp = self.client.post("/tool/search", json={"query": "Calculator", "subpath": "../../etc"}).json()
+        self.assertFalse(bad_resp["success"])
+        self.assertEqual(bad_resp["error"]["code"], "SEARCH_REJECTED")
+        self.assertIn("Path traversal", bad_resp["error"]["detail"])
+
+        with self.assertRaises(ValueError):
+            tool_runtime.search_workspace(self.test_dir, "   ")
+        with self.assertRaises(ValueError):
+            tool_runtime.search_workspace(self.test_dir, "calc", subpath="../outside")
+
+        # read_file_slice bounds & containment
+        slice_data = tool_runtime.read_file_slice(self.test_dir, "calc.py", start_line=1, end_line=5)
+        self.assertEqual(slice_data["filePath"], "calc.py")
+        self.assertIn("import os", slice_data["content"])
+        with self.assertRaises(ValueError):
+            tool_runtime.read_file_slice(self.test_dir, "../../secret.txt")
+
+    # 23. LangGraph 3-stage StateGraph execution & typed WS frames -> Diff Preview -> Apply
+    def test_23_langgraph_three_stage_and_typed_ws_frames(self):
+        self.client.post("/workspace/open", json={"path": self.test_dir})
+        self.client.post("/workspace/index")
+
+        # Direct stream_agent_run verification
+        async def _collect():
+            events = []
+            async for ev in agent.stream_agent_run(
+                [{"role": "user", "content": "create langgraph_demo.py"}],
+                {"context_text": "Workspace files: calc.py", "matched_symbols": [], "memory_items": [], "git_commits": []},
+                root_path=self.test_dir,
+            ):
+                events.append(ev)
+            return events
+
+        events = asyncio.run(_collect())
+        stages = [e["stage"] for e in events if e.get("type") == "stage"]
+        tokens = [e["token"] for e in events if e.get("type") == "token"]
+        results = [e for e in events if e.get("type") == "result"]
+
+        self.assertEqual(stages, ["planner", "coder", "reviewer"])
+        self.assertGreater(len(tokens), 0)
+        token_text = "".join(tokens)
+        self.assertNotIn("<proposed_change", token_text)
+        self.assertEqual(len(results), 1)
+        self.assertTrue(results[0]["approved"])
+        self.assertEqual(results[0]["proposed_changes"][0]["filePath"], "langgraph_demo.py")
+
+        # WebSocket typed frames end-to-end
+        frames = []
+        with self.client.websocket_connect("/chat/stream") as ws:
+            ws.send_json({"message": "create ws_generated.py"})
+            while True:
+                try:
+                    frames.append(ws.receive_json())
+                except Exception:
+                    break
+
+        ws_stages = [f["stage"] for f in frames if f.get("type") == "stage"]
+        ws_tokens = [f["token"] for f in frames if f.get("type") == "token"]
+        ws_previews = [f for f in frames if f.get("type") == "previews"]
+
+        self.assertEqual(ws_stages, ["planner", "coder", "reviewer"])
+        self.assertGreater(len(ws_tokens), 0)
+        self.assertNotIn("<proposed_change", "".join(ws_tokens))
+        self.assertNotIn("__INTELLEGO_PREVIEW_JSON__", "".join(ws_tokens))
+        self.assertEqual(len(ws_previews), 1)
+        preview_obj = ws_previews[0]["previews"][0]
+        self.assertEqual(preview_obj["filePath"], "ws_generated.py")
+
+        # File must NOT exist before explicit apply
+        target_disk_path = os.path.join(self.test_dir, "ws_generated.py")
+        self.assertFalse(os.path.exists(target_disk_path))
+
+        apply_res = self.client.post("/edit/apply", json={"previewId": preview_obj["id"]}).json()
+        self.assertTrue(apply_res["success"])
+        self.assertTrue(os.path.exists(target_disk_path))
+
+    # 24. Reviewer containment, secret redaction & revision cap (max 1 revision)
+    def test_24_reviewer_containment_and_revision_cap(self):
+        async def _run_unsafe():
+            return await agent.AGENT_GRAPH.ainvoke({
+                "messages": [{"role": "user", "content": "create ../../outside_escape.py"}],
+                "user_query": "create ../../outside_escape.py",
+                "context_text": "",
+                "context_meta": {},
+                "root_path": self.test_dir,
+                "plan": "",
+                "code_draft": "",
+                "review_verdict": "",
+                "review_feedback": "",
+                "revision_count": 0,
+                "approved": False,
+                "final_response": "",
+                "proposed_changes": [],
+            })
+
+        res = asyncio.run(_run_unsafe())
+        self.assertTrue(res["approved"])
+        self.assertEqual(res["revision_count"], 1)
+        self.assertEqual(res["proposed_changes"], [])
+
+        # Even if Coder stubbornly leaks a key & bad path on revision, Reviewer caps at 1 and sanitizes
+        with patch.object(
+            agent,
+            "coder_node",
+            side_effect=lambda state, config=None: {
+                "code_draft": (
+                    "Key is nvapi-abcdefghijklmnop1234\n"
+                    '<proposed_change file="../../evil.py">bad</proposed_change>'
+                ),
+                "proposed_changes": [{"filePath": "../../evil.py", "content": "bad"}],
+            },
+        ):
+            async def _run_stubborn():
+                g = agent.build_agent_graph()
+                return await g.ainvoke({
+                    "messages": [{"role": "user", "content": "write ../../evil.py"}],
+                    "user_query": "write ../../evil.py",
+                    "context_text": "",
+                    "context_meta": {},
+                    "root_path": self.test_dir,
+                    "plan": "",
+                    "code_draft": "",
+                    "review_verdict": "",
+                    "review_feedback": "",
+                    "revision_count": 0,
+                    "approved": False,
+                    "final_response": "",
+                    "proposed_changes": [],
+                })
+
+            stubborn_res = asyncio.run(_run_stubborn())
+            self.assertTrue(stubborn_res["approved"])
+            self.assertEqual(stubborn_res["revision_count"], 1)
+            self.assertEqual(stubborn_res["proposed_changes"], [])
+            self.assertNotIn("nvapi-abcdefghijklmnop1234", stubborn_res["final_response"])
+            self.assertIn("[REDACTED_API_KEY]", stubborn_res["final_response"])
+
+    # 25. Live Nemotron retry backoff & chat_template_kwargs 400 fallback (mocked HTTP)
+    def test_25_live_nemotron_retry_and_400_fallback(self):
+        os.environ["INTELLEGO_MOCK_LLM"] = "0"
+        agent.NEMOTRON_API_KEY = "nvapi-unit-test-secret-00001111"
+
+        call_payloads = []
+        sleep_delays = []
+
+        class FakeAsyncClient:
+            def __init__(self, *args, **kwargs):
+                pass
+
+            async def __aenter__(self):
+                return self
+
+            async def __aexit__(self, exc_type, exc, tb):
+                return False
+
+            def stream(self, method, url, headers=None, json=None):
+                call_payloads.append(dict(json or {}))
+                idx = len(call_payloads)
+                if idx == 1:
+                    # 400 rejecting chat_template_kwargs -> immediate fallback without it
+                    return _MockStreamResponse(
+                        400,
+                        body=b'{"detail":"Unknown field chat_template_kwargs"}',
+                    )
+                if idx == 2:
+                    # 429 rate limit -> exponential backoff retry
+                    return _MockStreamResponse(429, body=b"rate limited")
+                if idx == 3:
+                    # 503 transient server error -> exponential backoff retry
+                    return _MockStreamResponse(503, body=b"upstream busy")
+                return _MockStreamResponse(
+                    200,
+                    lines=[
+                        'data: {"choices":[{"delta":{"content":"APPROVED"}}]}',
+                        "data: [DONE]",
+                    ],
+                )
+
+        async def fake_sleep(delay):
+            sleep_delays.append(delay)
+
+        with patch("agent.httpx.AsyncClient", FakeAsyncClient), patch("agent.asyncio.sleep", fake_sleep):
+            text = asyncio.run(agent._call_nemotron_chat([{"role": "user", "content": "hi"}]))
+
+        self.assertEqual(text, "APPROVED")
+        self.assertIn("chat_template_kwargs", call_payloads[0])
+        self.assertNotIn("chat_template_kwargs", call_payloads[1])
+        self.assertEqual(len(sleep_delays), 2)
+        self.assertEqual(sleep_delays, [agent.RETRY_BACKOFF_BASE, agent.RETRY_BACKOFF_BASE * 2])
+
+        # Verify exhausted retries raise structured NemotronAPIError without leaking key
+        class AlwaysFailClient:
+            def __init__(self, *args, **kwargs):
+                pass
+
+            async def __aenter__(self):
+                return self
+
+            async def __aexit__(self, exc_type, exc, tb):
+                return False
+
+            def stream(self, method, url, headers=None, json=None):
+                return _MockStreamResponse(503, body=b"still down")
+
+        with patch("agent.httpx.AsyncClient", AlwaysFailClient), patch("agent.asyncio.sleep", fake_sleep):
+            with self.assertRaises(agent.NemotronAPIError) as ctx:
+                asyncio.run(agent._call_nemotron_chat([{"role": "user", "content": "hi"}]))
+        self.assertEqual(ctx.exception.code, "NEMOTRON_SERVER_ERROR")
+        self.assertNotIn("nvapi-unit-test-secret", ctx.exception.detail)
+
+    # 26. SQLite PRAGMAs, spec-v1.0.0 versioning, memory CRUD, session clear & safe /config
+    def test_26_sqlite_pragmas_versioning_memory_and_session_clear(self):
+        self.client.post("/workspace/open", json={"path": self.test_dir})
+        db_path = os.path.join(self.test_dir, ".intellego", "workspace.db")
+
+        conn = db.get_connection(db_path)
+        try:
+            jm = conn.execute("PRAGMA journal_mode;").fetchone()[0]
+            fk = conn.execute("PRAGMA foreign_keys;").fetchone()[0]
+            bt = conn.execute("PRAGMA busy_timeout;").fetchone()[0]
+            sv = db.get_schema_version(conn)
+        finally:
+            conn.close()
+
+        self.assertEqual(str(jm).lower(), "wal")
+        self.assertEqual(fk, 1)
+        self.assertEqual(bt, 5000)
+        self.assertEqual(sv, "spec-v1.0.0")
+
+        # Memory POST + GET + update + empty key rejection
+        mem_set = self.client.post("/memory", json={
+            "key": "framework",
+            "category": "stack",
+            "value": "FastAPI + LangGraph"
+        }).json()
+        self.assertTrue(mem_set["success"])
+        self.assertEqual(mem_set["specVersion"], "spec-v1.0.0")
+
+        mem_get = self.client.get("/memory").json()
+        self.assertTrue(mem_get["success"])
+        self.assertEqual(mem_get["data"]["items"][0]["value"], "FastAPI + LangGraph")
+
+        bad_mem = self.client.post("/memory", json={"key": "   ", "category": "stack", "value": "x"}).json()
+        self.assertFalse(bad_mem["success"])
+        self.assertEqual(bad_mem["error"]["code"], "INVALID_MEMORY_KEY")
+
+        # Session chat + clear
+        self.client.post("/chat/stream", json={"message": "hello history"})
+        hist_before = self.client.get("/session/history").json()["data"]["messages"]
+        self.assertGreaterEqual(len(hist_before), 2)
+
+        clr = self.client.post("/session/clear", json={}).json()
+        self.assertTrue(clr["success"])
+        self.assertGreaterEqual(clr["data"]["clearedCount"], 2)
+        hist_after = self.client.get("/session/history").json()["data"]["messages"]
+        self.assertEqual(hist_after, [])
+
+        # Config never leaks NEMOTRON_API_KEY
+        agent.NEMOTRON_API_KEY = "nvapi-secret-do-not-leak-99999"
+        cfg = self.client.get("/config").json()
+        self.assertTrue(cfg["success"])
+        self.assertEqual(cfg["specVersion"], "spec-v1.0.0")
+        self.assertEqual(cfg["data"]["host"], "127.0.0.1")
+        self.assertEqual(cfg["data"]["specVersion"], "spec-v1.0.0")
+        self.assertTrue(cfg["data"]["hasApiKey"])
+        self.assertNotIn("nvapi-secret-do-not-leak", json.dumps(cfg))
+
+    # 27. Loopback-only host guardrail check
+    def test_27_loopback_only_guardrail(self):
+        with open(os.path.join(ENGINE_DIR, "main.py"), "r", encoding="utf-8") as f:
+            main_src = f.read()
+        self.assertIn('host="127.0.0.1"', main_src)
+        self.assertNotIn('host="0.0.0.0"', main_src)
+
+
 if __name__ == "__main__":
     unittest.main()
```

### `app/package.json`

```diff
diff --git a/app/package.json b/app/package.json
index 71a9038..806f7f9 100644
--- a/app/package.json
+++ b/app/package.json
@@ -9,6 +9,7 @@
     "build": "vite build",
     "preview": "vite preview",
     "test": "node --test test_services.js",
+    "e2e": "node e2e_verify.mjs",
     "dev": "concurrently -k \"npm run dev:vite\" \"wait-on tcp:5173 && electron .\""
   },
   "dependencies": {
```

### `app/electron/main.cjs`

```diff
diff --git a/app/electron/main.cjs b/app/electron/main.cjs
index c5004c2..fed7052 100644
--- a/app/electron/main.cjs
+++ b/app/electron/main.cjs
@@ -1,5 +1,271 @@
 const { app, BrowserWindow, dialog, ipcMain } = require('electron');
 const path = require('path');
+const fs = require('fs');
+const net = require('net');
+const http = require('http');
+const { spawn, execFileSync } = require('child_process');
+
+let sidecarProc = null;
+let engineGeneration = 0;
+
+let engineState = {
+  status: 'starting', // 'starting' | 'ready' | 'failed'
+  host: '127.0.0.1',
+  port: 8000,
+  baseUrl: 'http://127.0.0.1:8000',
+  wsBaseUrl: 'ws://127.0.0.1:8000',
+  error: null
+};
+
+function emitEngineStatus() {
+  const snapshot = { ...engineState };
+  for (const win of BrowserWindow.getAllWindows()) {
+    if (!win.isDestroyed()) {
+      win.webContents.send('engine:status', snapshot);
+    }
+  }
+}
+
+function setEngineState(partial) {
+  engineState = { ...engineState, ...partial };
+  emitEngineStatus();
+}
+
+function resolvePythonExecutable() {
+  if (process.env.INTELLEGO_PYTHON) {
+    return process.env.INTELLEGO_PYTHON;
+  }
+  const isWin = process.platform === 'win32';
+  const venvPython = isWin
+    ? path.resolve(__dirname, '../../engine/.venv/Scripts/python.exe')
+    : path.resolve(__dirname, '../../engine/.venv/bin/python');
+  if (fs.existsSync(venvPython)) {
+    return venvPython;
+  }
+  return isWin ? 'python' : 'python3';
+}
+
+function probePort(port, host = '127.0.0.1') {
+  return new Promise((resolve, reject) => {
+    const srv = net.createServer();
+    srv.unref();
+    srv.on('error', (err) => reject(err));
+    srv.listen(port, host, () => {
+      const address = srv.address();
+      const boundPort = typeof address === 'object' && address ? address.port : port;
+      srv.close((closeErr) => {
+        if (closeErr) reject(closeErr);
+        else resolve(boundPort);
+      });
+    });
+  });
+}
+
+async function resolveEnginePort() {
+  const envPort = process.env.INTELLEGO_ENGINE_PORT;
+  if (envPort !== undefined && envPort !== '') {
+    const parsed = Number(envPort);
+    if (parsed === 0) {
+      return await probePort(0, '127.0.0.1');
+    }
+    if (Number.isInteger(parsed) && parsed > 0 && parsed <= 65535) {
+      return parsed;
+    }
+  }
+  try {
+    return await probePort(8000, '127.0.0.1');
+  } catch {
+    return await probePort(0, '127.0.0.1');
+  }
+}
+
+function probeHealth(url) {
+  return new Promise((resolve) => {
+    const req = http.get(url, { timeout: 1000 }, (res) => {
+      res.resume();
+      resolve(res.statusCode >= 200 && res.statusCode < 300);
+    });
+    req.on('timeout', () => {
+      req.destroy();
+      resolve(false);
+    });
+    req.on('error', () => {
+      resolve(false);
+    });
+  });
+}
+
+function delay(ms) {
+  return new Promise((resolve) => setTimeout(resolve, ms));
+}
+
+function killSidecarSync() {
+  const proc = sidecarProc;
+  sidecarProc = null;
+  if (!proc || !proc.pid) return;
+
+  const pid = proc.pid;
+  if (process.platform === 'win32') {
+    try {
+      execFileSync('taskkill', ['/PID', String(pid), '/T', '/F'], {
+        stdio: 'ignore',
+        windowsHide: true
+      });
+    } catch {
+      try {
+        proc.kill('SIGKILL');
+      } catch {}
+    }
+  } else {
+    try {
+      process.kill(-pid, 'SIGTERM');
+    } catch {
+      try {
+        proc.kill('SIGTERM');
+      } catch {}
+    }
+  }
+}
+
+async function startEngine() {
+  const gen = ++engineGeneration;
+  killSidecarSync();
+
+  let port = 8000;
+  try {
+    port = await resolveEnginePort();
+  } catch (err) {
+    setEngineState({
+      status: 'failed',
+      host: '127.0.0.1',
+      port: 8000,
+      baseUrl: 'http://127.0.0.1:8000',
+      wsBaseUrl: 'ws://127.0.0.1:8000',
+      error: `Failed to resolve loopback port: ${err?.message || String(err)}`
+    });
+    return { ...engineState };
+  }
+
+  if (gen !== engineGeneration) return { ...engineState };
+
+  const baseUrl = `http://127.0.0.1:${port}`;
+  const wsBaseUrl = `ws://127.0.0.1:${port}`;
+
+  setEngineState({
+    status: 'starting',
+    host: '127.0.0.1',
+    port,
+    baseUrl,
+    wsBaseUrl,
+    error: null
+  });
+
+  let earlyExitError = null;
+  const skipSpawn = process.env.INTELLEGO_SKIP_SPAWN === '1';
+
+  if (!skipSpawn) {
+    const pythonExec = resolvePythonExecutable();
+    const engineDir = path.resolve(__dirname, '../../engine');
+    const args = [
+      '-m', 'uvicorn', 'main:app',
+      '--host', '127.0.0.1',
+      '--port', String(port),
+      '--log-level', 'warning'
+    ];
+
+    let proc;
+    try {
+      proc = spawn(pythonExec, args, {
+        cwd: engineDir,
+        env: {
+          ...process.env,
+          ENGINE_PORT: String(port),
+          PYTHONUNBUFFERED: '1'
+        },
+        stdio: ['ignore', 'pipe', 'pipe'],
+        windowsHide: true,
+        detached: process.platform !== 'win32'
+      });
+    } catch (spawnErr) {
+      setEngineState({
+        status: 'failed',
+        error: `Failed to spawn Python sidecar (${pythonExec}): ${spawnErr.message}`
+      });
+      return { ...engineState };
+    }
+
+    sidecarProc = proc;
+    let stderrLog = '';
+
+    proc.stdout?.on('data', (chunk) => {
+      stderrLog = (stderrLog + chunk.toString()).slice(-2048);
+    });
+
+    proc.stderr?.on('data', (chunk) => {
+      stderrLog = (stderrLog + chunk.toString()).slice(-2048);
+    });
+
+    proc.on('error', (err) => {
+      if (gen === engineGeneration) {
+        earlyExitError = `Sidecar process error (${pythonExec}): ${err.message}`;
+      }
+    });
+
+    proc.on('exit', (code, signal) => {
+      if (sidecarProc === proc) {
+        sidecarProc = null;
+      }
+      if (gen === engineGeneration && engineState.status === 'starting') {
+        const detail = stderrLog.trim();
+        earlyExitError = `Sidecar exited prematurely (code=${code}, signal=${signal})${detail ? `: ${detail}` : ''}`;
+      }
+    });
+  }
+
+  const timeoutMs = Number(process.env.INTELLEGO_HEALTH_TIMEOUT_MS) || 15000;
+  const pollIntervalMs = 250;
+  const deadline = Date.now() + timeoutMs;
+
+  while (Date.now() < deadline) {
+    if (gen !== engineGeneration) return { ...engineState };
+
+    if (earlyExitError) {
+      setEngineState({
+        status: 'failed',
+        error: earlyExitError
+      });
+      return { ...engineState };
+    }
+
+    const ok = await probeHealth(`${baseUrl}/health`);
+    if (gen !== engineGeneration) return { ...engineState };
+
+    if (ok) {
+      setEngineState({
+        status: 'ready',
+        error: null
+      });
+      return { ...engineState };
+    }
+
+    await delay(pollIntervalMs);
+  }
+
+  if (gen === engineGeneration) {
+    setEngineState({
+      status: 'failed',
+      error: earlyExitError || `Timed out waiting for sidecar health check at ${baseUrl}/health after ${timeoutMs}ms`
+    });
+  }
+  return { ...engineState };
+}
+
+async function restartEngine() {
+  engineGeneration++;
+  killSidecarSync();
+  await delay(150);
+  return await startEngine();
+}
 
 function createWindow() {
   const win = new BrowserWindow({
@@ -16,6 +282,12 @@ function createWindow() {
     }
   });
 
+  win.webContents.on('did-finish-load', () => {
+    if (!win.isDestroyed() && engineState.status !== 'starting') {
+      win.webContents.send('engine:status', { ...engineState });
+    }
+  });
+
   const isDev = !app.isPackaged && process.env.NODE_ENV !== 'production';
 
   if (isDev) {
@@ -40,7 +312,14 @@ ipcMain.handle('dialog:openDirectory', async () => {
   return filePaths[0];
 });
 
+ipcMain.handle('engine:getConfig', () => ({ ...engineState }));
+
+ipcMain.handle('engine:restart', async () => {
+  return await restartEngine();
+});
+
 app.whenReady().then(() => {
+  startEngine();
   createWindow();
 
   app.on('activate', () => {
@@ -50,6 +329,20 @@ app.whenReady().then(() => {
   });
 });
 
+app.on('before-quit', () => {
+  engineGeneration++;
+  killSidecarSync();
+});
+
+app.on('will-quit', () => {
+  engineGeneration++;
+  killSidecarSync();
+});
+
+process.on('exit', () => {
+  killSidecarSync();
+});
+
 app.on('window-all-closed', () => {
   if (process.platform !== 'darwin') {
     app.quit();
```

### `app/electron/preload.cjs`

```diff
diff --git a/app/electron/preload.cjs b/app/electron/preload.cjs
index 2c9cb53..88057a8 100644
--- a/app/electron/preload.cjs
+++ b/app/electron/preload.cjs
@@ -1,8 +1,16 @@
 const { contextBridge, ipcRenderer } = require('electron');
 
-// Bridge exposing native OS capabilities (dialogs, platform)
+// Bridge exposing native OS capabilities (dialogs, platform, sidecar config/status)
 // Renderer never executes Python directly per Section 3 platform hard rules
 contextBridge.exposeInMainWorld('electronAPI', {
   platform: process.platform,
-  openDirectoryDialog: () => ipcRenderer.invoke('dialog:openDirectory')
+  openDirectoryDialog: () => ipcRenderer.invoke('dialog:openDirectory'),
+  getEngineConfig: () => ipcRenderer.invoke('engine:getConfig'),
+  restartEngine: () => ipcRenderer.invoke('engine:restart'),
+  onEngineStatus: (cb) => {
+    if (typeof cb !== 'function') return () => {};
+    const listener = (_event, status) => cb(status);
+    ipcRenderer.on('engine:status', listener);
+    return () => ipcRenderer.removeListener('engine:status', listener);
+  }
 });
```

### `app/src/services/agentRuntime.js`

```diff
diff --git a/app/src/services/agentRuntime.js b/app/src/services/agentRuntime.js
index 8f05731..381dd56 100644
--- a/app/src/services/agentRuntime.js
+++ b/app/src/services/agentRuntime.js
@@ -1,7 +1,7 @@
 /**
  * Agent Runtime Integration Service (Phase 3)
  *
- * Connects to Intellego's FastAPI sidecar on loopback (127.0.0.1:8000).
+ * Connects to Intellego's FastAPI sidecar on loopback (127.0.0.1).
  * Conforms strictly to GEMINI.md Section 3 (Platform Hard Rules) & Section 4 (Core Contracts).
  *
  * Ensures only structured ApiResponse error shapes reach the renderer — never raw stack traces.
@@ -13,6 +13,66 @@ export const ENGINE_BASE_URL = `http://${ENGINE_HOST}:${ENGINE_PORT}`;
 export const WS_STREAM_URL = `ws://${ENGINE_HOST}:${ENGINE_PORT}/chat/stream`;
 export const HTTP_STREAM_URL = `http://${ENGINE_HOST}:${ENGINE_PORT}/chat/stream`;
 
+const PREVIEW_TAG = '__INTELLEGO_PREVIEW_JSON__:';
+
+let cachedRuntimeInfo = createRuntimeInfo(ENGINE_HOST, ENGINE_PORT, 'fallback', null);
+
+function createRuntimeInfo(host, port, status = 'fallback', error = null) {
+  const safeHost = host === '127.0.0.1' ? '127.0.0.1' : ENGINE_HOST;
+  const safePort = Number.isInteger(Number(port)) && Number(port) > 0 && Number(port) <= 65535
+    ? Number(port)
+    : ENGINE_PORT;
+  const baseUrl = `http://${safeHost}:${safePort}`;
+  const wsBaseUrl = `ws://${safeHost}:${safePort}`;
+  return {
+    status,
+    host: safeHost,
+    port: safePort,
+    baseUrl,
+    wsBaseUrl,
+    wsStreamUrl: `${wsBaseUrl}/chat/stream`,
+    httpStreamUrl: `${baseUrl}/chat/stream`,
+    error
+  };
+}
+
+/**
+ * Resolves live loopback engine configuration from Electron preload when running
+ * inside the desktop shell, falling back to 127.0.0.1:8000 in browser/Node tests.
+ */
+export async function getEngineRuntimeInfo() {
+  const getConfig = typeof window !== 'undefined' ? window.electronAPI?.getEngineConfig : null;
+  if (typeof getConfig !== 'function') {
+    cachedRuntimeInfo = createRuntimeInfo(ENGINE_HOST, ENGINE_PORT, 'fallback', null);
+    return { ...cachedRuntimeInfo };
+  }
+
+  try {
+    const cfg = await getConfig();
+    if (cfg && typeof cfg === 'object') {
+      cachedRuntimeInfo = createRuntimeInfo(
+        cfg.host || ENGINE_HOST,
+        cfg.port || ENGINE_PORT,
+        cfg.status || 'starting',
+        cfg.error || null
+      );
+    }
+  } catch {
+    // Keep last known runtime info if IPC temporarily fails
+  }
+  return { ...cachedRuntimeInfo };
+}
+
+export async function getEngineBaseUrl() {
+  const info = await getEngineRuntimeInfo();
+  return info.baseUrl;
+}
+
+export async function getWsStreamUrl() {
+  const info = await getEngineRuntimeInfo();
+  return info.wsStreamUrl;
+}
+
 /**
  * Normalizes any error into the strict ApiResponse error shape defined in SPEC.md Section 8:
  * {
@@ -22,7 +82,7 @@ export const HTTP_STREAM_URL = `http://${ENGINE_HOST}:${ENGINE_PORT}/chat/stream
  * }
  */
 export function normalizeApiResponseError(err, fallbackMessage = 'Agent Runtime error') {
-  if (err && typeof err === 'object' && err.error && err.error.code) {
+  if (err && typeof err === 'object' && err.error && typeof err.error === 'object' && err.error.code) {
     return {
       success: false,
       message: err.message || fallbackMessage,
@@ -33,16 +93,27 @@ export function normalizeApiResponseError(err, fallbackMessage = 'Agent Runtime
     };
   }
 
-  const message = err?.message || String(err || fallbackMessage);
+  if (err && typeof err === 'object' && typeof err.error === 'string') {
+    return {
+      success: false,
+      message: err.message || fallbackMessage,
+      error: {
+        code: String(err.code || 'AGENT_RUNTIME_ERROR'),
+        detail: err.error
+      }
+    };
+  }
+
+  const message = err?.message || (typeof err === 'string' ? err : err?.detail) || String(err || fallbackMessage);
   let code = 'AGENT_RUNTIME_ERROR';
   let detail = message;
 
   if (message.includes('Failed to fetch') || message.includes('NetworkError') || message.includes('ECONNREFUSED')) {
     code = 'ENGINE_UNREACHABLE';
-    detail = `FastAPI engine sidecar is not responding on ${ENGINE_HOST}:${ENGINE_PORT}. Ensure the sidecar process is running on loopback.`;
+    detail = `FastAPI engine sidecar is not responding on ${cachedRuntimeInfo.host}:${cachedRuntimeInfo.port}. Ensure the sidecar process is running on loopback.`;
   } else if (message.includes('WebSocket')) {
     code = 'WS_CONNECTION_ERROR';
-    detail = `WebSocket stream could not connect to ${WS_STREAM_URL}. The endpoint may be offline or rejecting connections.`;
+    detail = `WebSocket stream could not connect to ${cachedRuntimeInfo.wsStreamUrl}. The endpoint may be offline or rejecting connections.`;
   }
 
   return {
@@ -59,11 +130,12 @@ export function normalizeApiResponseError(err, fallbackMessage = 'Agent Runtime
  * Checks health of the local FastAPI sidecar.
  */
 export async function checkEngineHealth(timeoutMs = 1500) {
+  const baseUrl = await getEngineBaseUrl();
   const controller = new AbortController();
   const timer = setTimeout(() => controller.abort(), timeoutMs);
 
   try {
-    const res = await fetch(`${ENGINE_BASE_URL}/health`, {
+    const res = await fetch(`${baseUrl}/health`, {
       signal: controller.signal
     });
     clearTimeout(timer);
@@ -78,52 +150,61 @@ export async function checkEngineHealth(timeoutMs = 1500) {
     }
     const data = await res.json();
     return { online: true, data };
-  } catch (e) {
+  } catch {
     clearTimeout(timer);
     return {
       online: false,
       error: {
         code: 'SIDE_CAR_OFFLINE',
-        detail: `Could not reach ${ENGINE_BASE_URL}/health. Engine sidecar is not running.`
+        detail: `Could not reach ${baseUrl}/health. Engine sidecar is not running.`
       }
     };
   }
 }
 
-function processStreamChunk(chunk, currentFullText) {
-  let combined = currentFullText + chunk;
-  const previewTag = '__INTELLEGO_PREVIEW_JSON__:';
-  const tagIndex = combined.indexOf(previewTag);
-  if (tagIndex !== -1) {
-    const jsonStr = combined.slice(tagIndex + previewTag.length).trim();
-    try {
-      const previews = JSON.parse(jsonStr);
-      if (Array.isArray(previews) && previews.length > 0) {
-        localStorage.setItem('intellego_active_preview', JSON.stringify(previews[0]));
-        localStorage.setItem('intellego_pending_previews', JSON.stringify(previews));
-      }
-    } catch {}
-    combined = combined.slice(0, tagIndex).trimEnd();
-  }
-  return combined;
+function storePreviews(previews) {
+  if (!Array.isArray(previews) || previews.length === 0) return;
+  try {
+    if (typeof localStorage !== 'undefined') {
+      localStorage.setItem('intellego_active_preview', JSON.stringify(previews[0]));
+      localStorage.setItem('intellego_pending_previews', JSON.stringify(previews));
+    }
+  } catch {}
 }
 
-function cleanPreviewJsonFromText(text) {
+function extractAndStorePreviews(text, onPreviews) {
   if (!text) return '';
-  const previewTag = '__INTELLEGO_PREVIEW_JSON__:';
-  const tagIndex = text.indexOf(previewTag);
-  if (tagIndex !== -1) {
-    const jsonStr = text.slice(tagIndex + previewTag.length).trim();
-    try {
-      const previews = JSON.parse(jsonStr);
-      if (Array.isArray(previews) && previews.length > 0) {
-        localStorage.setItem('intellego_active_preview', JSON.stringify(previews[0]));
-        localStorage.setItem('intellego_pending_previews', JSON.stringify(previews));
-      }
-    } catch {}
-    return text.slice(0, tagIndex).trimEnd();
+  const tagIndex = text.indexOf(PREVIEW_TAG);
+  if (tagIndex === -1) return text;
+
+  const jsonStr = text.slice(tagIndex + PREVIEW_TAG.length).trim();
+  try {
+    const previews = JSON.parse(jsonStr);
+    if (Array.isArray(previews) && previews.length > 0) {
+      storePreviews(previews);
+      onPreviews?.(previews);
+    }
+  } catch {}
+  return text.slice(0, tagIndex).trimEnd();
+}
+
+function processStreamChunk(chunk, currentFullText, onPreviews) {
+  const combined = currentFullText + chunk;
+  const tagIndex = combined.indexOf(PREVIEW_TAG);
+  if (tagIndex === -1) return combined;
+
+  const jsonStr = combined.slice(tagIndex + PREVIEW_TAG.length).trim();
+  try {
+    const previews = JSON.parse(jsonStr);
+    if (Array.isArray(previews) && previews.length > 0) {
+      storePreviews(previews);
+      onPreviews?.(previews);
+    }
+    return combined.slice(0, tagIndex).trimEnd();
+  } catch {
+    // JSON may still be streaming across chunks; wait until complete
+    return combined.slice(0, tagIndex).trimEnd();
   }
-  return text;
 }
 
 /**
@@ -131,20 +212,25 @@ function cleanPreviewJsonFromText(text) {
  *
  * Protocol handling:
  * 1. Attempts WebSocket connection to `WS /chat/stream` per SPEC.md Section 8.
- * 2. If WS is unavailable or rejects (e.g. engine implements POST /chat/stream instead of WS),
- *    gracefully falls back to chunked HTTP POST streaming to preserve runtime integration.
+ *    Supports typed JSON frames (`stage`, `token`, `previews`, `error`) and plain text fallback.
+ * 2. If WS is unavailable or rejects before handshake, falls back to chunked HTTP POST streaming.
  * 3. Enforces structured ApiResponse error normalization on all error branches.
  */
 export async function streamChatMessage({
   message,
   sessionId,
   onThinking,
+  onStage,
   onToken,
+  onPreviews,
   onComplete,
   onError
 }) {
   onThinking?.();
 
+  const [wsUrl, baseUrl] = await Promise.all([getWsStreamUrl(), getEngineBaseUrl()]);
+  const httpStreamUrl = `${baseUrl}/chat/stream`;
+
   // Try WebSocket connection first per SPEC.md Section 8
   const tryWebSocket = () => {
     return new Promise((resolve, reject) => {
@@ -162,7 +248,7 @@ export async function streamChatMessage({
       }, 2500);
 
       try {
-        ws = new WebSocket(WS_STREAM_URL);
+        ws = new WebSocket(wsUrl);
       } catch (err) {
         clearTimeout(connectionTimer);
         return reject(err);
@@ -179,43 +265,63 @@ export async function streamChatMessage({
       };
 
       ws.onmessage = (event) => {
-        try {
-          const raw = event.data;
-          // Check if payload is JSON-structured
-          if (typeof raw === 'string' && raw.trim().startsWith('{') && !raw.includes('__INTELLEGO_PREVIEW_JSON__')) {
+        const raw = event.data;
+        if (typeof raw === 'string' && raw.trim().startsWith('{') && !raw.includes(PREVIEW_TAG)) {
+          try {
             const parsed = JSON.parse(raw);
-            if (parsed.error) {
-              hasError = true;
-              onError?.(normalizeApiResponseError(parsed, 'Agent Runtime error from WebSocket'));
-              try { ws?.close(); } catch {}
-              return;
-            }
-            if (parsed.token) {
-              fullText = processStreamChunk(parsed.token, fullText);
-              onToken?.(parsed.token, fullText);
-              return;
+            if (parsed && typeof parsed === 'object') {
+              if (parsed.type === 'error' || parsed.error) {
+                hasError = true;
+                onError?.(normalizeApiResponseError(parsed, 'Agent Runtime error from WebSocket'));
+                try { ws?.close(); } catch {}
+                return;
+              }
+              if (parsed.type === 'stage') {
+                onStage?.(parsed);
+                return;
+              }
+              if (parsed.type === 'previews') {
+                const list = Array.isArray(parsed.previews) ? parsed.previews : [];
+                storePreviews(list);
+                onPreviews?.(list);
+                return;
+              }
+              if (parsed.type === 'token' || typeof parsed.token === 'string') {
+                const tok = typeof parsed.token === 'string' ? parsed.token : '';
+                if (tok.length > 0) {
+                  fullText = processStreamChunk(tok, fullText, onPreviews);
+                  onToken?.(tok, fullText);
+                }
+                return;
+              }
+              if (typeof parsed.type === 'string') {
+                return;
+              }
             }
+          } catch {
+            // Non-JSON string starting with '{' falls through to plain text handling
           }
-          fullText = processStreamChunk(raw, fullText);
-          onToken?.(raw, fullText);
-        } catch {
-          fullText = processStreamChunk(event.data, fullText);
-          onToken?.(event.data, fullText);
         }
+
+        const chunkStr = typeof raw === 'string' ? raw : String(raw ?? '');
+        fullText = processStreamChunk(chunkStr, fullText, onPreviews);
+        onToken?.(chunkStr, fullText);
       };
 
-      ws.onerror = (e) => {
+      ws.onerror = () => {
         clearTimeout(connectionTimer);
+        if (hasError) return;
         reject(new Error('WebSocket stream connection failed'));
       };
 
       ws.onclose = (event) => {
         clearTimeout(connectionTimer);
         if (hasError) {
+          resolve(null);
           return;
         }
         if (connected) {
-          const cleanedText = cleanPreviewJsonFromText(fullText);
+          const cleanedText = extractAndStorePreviews(fullText, onPreviews);
           onComplete?.(cleanedText);
           resolve(cleanedText);
         } else {
@@ -225,11 +331,11 @@ export async function streamChatMessage({
     });
   };
 
-  // Fallback to HTTP POST stream if WebSocket is not registered on the sidecar
+  // Fallback to HTTP POST stream if WebSocket is unavailable
   const tryHttpStream = async () => {
     let response;
     try {
-      response = await fetch(HTTP_STREAM_URL, {
+      response = await fetch(httpStreamUrl, {
         method: 'POST',
         headers: {
           'Content-Type': 'application/json',
@@ -273,17 +379,19 @@ export async function streamChatMessage({
 
     const reader = response.body.getReader();
     const decoder = new TextDecoder('utf-8');
-    let fullText = '';
+    let rawFullText = '';
 
     try {
       while (true) {
         const { done, value } = await reader.read();
         if (done) break;
         const chunk = decoder.decode(value, { stream: true });
-        fullText = processStreamChunk(chunk, fullText);
-        onToken?.(chunk, fullText);
+        rawFullText += chunk;
+        const displayFullText = extractAndStorePreviews(rawFullText);
+        const cleanChunk = chunk.includes(PREVIEW_TAG) ? chunk.slice(0, chunk.indexOf(PREVIEW_TAG)) : chunk;
+        onToken?.(cleanChunk, displayFullText);
       }
-      const cleanedText = cleanPreviewJsonFromText(fullText);
+      const cleanedText = extractAndStorePreviews(rawFullText, onPreviews);
       onComplete?.(cleanedText);
       return cleanedText;
     } catch (streamErr) {
@@ -294,8 +402,7 @@ export async function streamChatMessage({
   // Execute WS first, fall back to HTTP stream
   try {
     await tryWebSocket();
-  } catch (wsErr) {
-    // Attempt HTTP stream as fallback because engine/main.py currently mounts POST /chat/stream
+  } catch {
     try {
       await tryHttpStream();
     } catch (httpErr) {
```

### `app/src/services/workspaceService.js`

```diff
diff --git a/app/src/services/workspaceService.js b/app/src/services/workspaceService.js
index 8126add..d819034 100644
--- a/app/src/services/workspaceService.js
+++ b/app/src/services/workspaceService.js
@@ -9,7 +9,20 @@
  * - Section 6: Maintains immutable ApiResponse envelope: { success, message, data, error }.
  */
 
-import { ENGINE_BASE_URL, normalizeApiResponseError } from './agentRuntime.js';
+import {
+  getEngineBaseUrl,
+  getWsStreamUrl,
+  getEngineRuntimeInfo,
+  normalizeApiResponseError
+} from './agentRuntime.js';
+
+export { getEngineBaseUrl, getWsStreamUrl, getEngineRuntimeInfo };
+
+let lastOpenedSessionId = null;
+
+export function getActiveEngineSessionId() {
+  return lastOpenedSessionId;
+}
 
 /**
  * Triggers native Electron folder picker to select a directory path.
@@ -48,8 +61,10 @@ export async function openWorkspace(path, onPhaseChange) {
   try {
     if (onPhaseChange) onPhaseChange('OPENING', 'Opening workspace directory and initializing SQLite store...');
 
+    const baseUrl = await getEngineBaseUrl();
+
     // 1. POST /workspace/open
-    const openRes = await fetch(`${ENGINE_BASE_URL}/workspace/open`, {
+    const openRes = await fetch(`${baseUrl}/workspace/open`, {
       method: 'POST',
       headers: { 'Content-Type': 'application/json' },
       body: JSON.stringify({ path })
@@ -70,10 +85,14 @@ export async function openWorkspace(path, onPhaseChange) {
       return err;
     }
 
+    if (openData?.data?.sessionId) {
+      lastOpenedSessionId = openData.data.sessionId;
+    }
+
     // 2. Auto-trigger Repository Intelligence Engine indexing (Section 4 contract)
     if (onPhaseChange) onPhaseChange('INDEXING', 'Indexing repository symbols with Tree-sitter...');
 
-    const indexRes = await fetch(`${ENGINE_BASE_URL}/workspace/index`, {
+    const indexRes = await fetch(`${baseUrl}/workspace/index`, {
       method: 'POST'
     });
 
@@ -118,7 +137,8 @@ export async function openWorkspace(path, onPhaseChange) {
  */
 export async function getWorkspaceStatus() {
   try {
-    const res = await fetch(`${ENGINE_BASE_URL}/workspace/status`);
+    const baseUrl = await getEngineBaseUrl();
+    const res = await fetch(`${baseUrl}/workspace/status`);
     const data = await res.json().catch(() => null);
     if (!res.ok || !data?.success) {
       return {
@@ -141,7 +161,8 @@ export async function getWorkspaceStatus() {
  */
 export async function closeWorkspace() {
   try {
-    const res = await fetch(`${ENGINE_BASE_URL}/workspace/close`, {
+    const baseUrl = await getEngineBaseUrl();
+    const res = await fetch(`${baseUrl}/workspace/close`, {
       method: 'POST'
     });
     const data = await res.json().catch(() => null);
@@ -155,6 +176,7 @@ export async function closeWorkspace() {
         }
       };
     }
+    lastOpenedSessionId = null;
     return data;
   } catch (err) {
     return normalizeApiResponseError(err, 'Failed to close workspace');
@@ -166,7 +188,8 @@ export async function closeWorkspace() {
  */
 export async function getGitStatus() {
   try {
-    const res = await fetch(`${ENGINE_BASE_URL}/git/status`);
+    const baseUrl = await getEngineBaseUrl();
+    const res = await fetch(`${baseUrl}/git/status`);
     const data = await res.json().catch(() => null);
     if (!res.ok || !data?.success) {
       return {
@@ -200,7 +223,8 @@ export async function commitGit(message) {
   }
 
   try {
-    const res = await fetch(`${ENGINE_BASE_URL}/git/commit`, {
+    const baseUrl = await getEngineBaseUrl();
+    const res = await fetch(`${baseUrl}/git/commit`, {
       method: 'POST',
       headers: { 'Content-Type': 'application/json' },
       body: JSON.stringify({ message: message.trim() })
@@ -229,7 +253,8 @@ export async function commitGit(message) {
  */
 export async function getEngineConfig() {
   try {
-    const res = await fetch(`${ENGINE_BASE_URL}/config`);
+    const baseUrl = await getEngineBaseUrl();
+    const res = await fetch(`${baseUrl}/config`);
     const data = await res.json().catch(() => null);
     if (!res.ok || !data?.success) {
       return {
@@ -247,18 +272,47 @@ export async function getEngineConfig() {
   }
 }
 
+/**
+ * Retrieves persisted session message history from FastAPI sidecar (GET /session/history).
+ */
+export async function getSessionHistory(sessionId) {
+  try {
+    const baseUrl = await getEngineBaseUrl();
+    const params = new URLSearchParams();
+    if (sessionId) params.append('sessionId', sessionId);
+    const queryString = params.toString() ? `?${params.toString()}` : '';
+
+    const res = await fetch(`${baseUrl}/session/history${queryString}`);
+    const data = await res.json().catch(() => null);
+    if (!res.ok || !data?.success) {
+      return {
+        success: false,
+        message: data?.message || 'Failed to retrieve session history',
+        error: {
+          code: data?.error?.code || `HTTP_${res.status}`,
+          detail: data?.error?.detail || 'Could not fetch session history'
+        }
+      };
+    }
+    return data;
+  } catch (err) {
+    return normalizeApiResponseError(err, 'Session history retrieval failed');
+  }
+}
+
 /**
  * Retrieves persisted symbols for active workspace (GET /workspace/symbols).
  * Supports optional filtering by kind ('class' | 'function' | 'variable' | 'import' | 'export') or query.
  */
 export async function getWorkspaceSymbols({ kind, query } = {}) {
   try {
+    const baseUrl = await getEngineBaseUrl();
     const params = new URLSearchParams();
     if (kind) params.append('kind', kind);
     if (query) params.append('query', query);
     const queryString = params.toString() ? `?${params.toString()}` : '';
 
-    const res = await fetch(`${ENGINE_BASE_URL}/workspace/symbols${queryString}`);
+    const res = await fetch(`${baseUrl}/workspace/symbols${queryString}`);
     const data = await res.json().catch(() => null);
     if (!res.ok || !data?.success) {
       return {
@@ -365,8 +419,10 @@ export function addProjectChat(projectId, chat) {
     const pIndex = list.findIndex((p) => p.id === projectId);
     if (pIndex >= 0) {
       const chats = list[pIndex].chats || [];
+      const chatId = chat.id || `chat-${Date.now()}`;
       const newChat = {
-        id: chat.id || `chat-${Date.now()}`,
+        id: chatId,
+        sessionId: chat.sessionId || chatId,
         title: chat.title || 'New Chat',
         dateStr: chat.dateStr || new Date().toLocaleDateString('en-US', { month: 'short', day: 'numeric' }),
         pinned: false,
```

### `app/src/services/toolRuntime.js`

```diff
diff --git a/app/src/services/toolRuntime.js b/app/src/services/toolRuntime.js
index 49c0c40..483460a 100644
--- a/app/src/services/toolRuntime.js
+++ b/app/src/services/toolRuntime.js
@@ -8,7 +8,7 @@
  * and explicit user acceptance.
  */
 
-import { ENGINE_BASE_URL, normalizeApiResponseError } from './agentRuntime.js';
+import { getEngineBaseUrl, normalizeApiResponseError } from './agentRuntime.js';
 
 /**
  * Requests an edit preview from the Tool Runtime (POST /edit/preview).
@@ -16,7 +16,8 @@ import { ENGINE_BASE_URL, normalizeApiResponseError } from './agentRuntime.js';
  */
 export async function requestEditPreview({ filePath, proposedContent, operation = 'replace' }) {
   try {
-    const res = await fetch(`${ENGINE_BASE_URL}/edit/preview`, {
+    const baseUrl = await getEngineBaseUrl();
+    const res = await fetch(`${baseUrl}/edit/preview`, {
       method: 'POST',
       headers: {
         'Content-Type': 'application/json'
@@ -72,7 +73,8 @@ export async function applyEdit(previewId) {
   }
 
   try {
-    const res = await fetch(`${ENGINE_BASE_URL}/edit/apply`, {
+    const baseUrl = await getEngineBaseUrl();
+    const res = await fetch(`${baseUrl}/edit/apply`, {
       method: 'POST',
       headers: {
         'Content-Type': 'application/json'
@@ -105,7 +107,8 @@ export async function applyEdit(previewId) {
  */
 export async function triggerWorkspaceIndex() {
   try {
-    const res = await fetch(`${ENGINE_BASE_URL}/workspace/index`, {
+    const baseUrl = await getEngineBaseUrl();
+    const res = await fetch(`${baseUrl}/workspace/index`, {
       method: 'POST'
     });
     const data = await res.json().catch(() => null);
@@ -130,12 +133,13 @@ export async function triggerWorkspaceIndex() {
  */
 export async function getWorkspaceSymbols({ kind, query } = {}) {
   try {
+    const baseUrl = await getEngineBaseUrl();
     const params = new URLSearchParams();
     if (kind) params.append('kind', kind);
     if (query) params.append('query', query);
     const queryString = params.toString() ? `?${params.toString()}` : '';
 
-    const res = await fetch(`${ENGINE_BASE_URL}/workspace/symbols${queryString}`);
+    const res = await fetch(`${baseUrl}/workspace/symbols${queryString}`);
     const data = await res.json().catch(() => null);
     if (!res.ok || !data?.success) {
       return {
```

### `app/src/App.jsx`

```diff
diff --git a/app/src/App.jsx b/app/src/App.jsx
index 201feca..1103d7d 100644
--- a/app/src/App.jsx
+++ b/app/src/App.jsx
@@ -20,7 +20,9 @@ import {
   updateProjectChat,
   deleteProjectChat,
   moveChatToProject,
-  generateChatTitle
+  generateChatTitle,
+  getSessionHistory,
+  getActiveEngineSessionId
 } from './services/workspaceService';
 
 class ErrorBoundary extends React.Component {
@@ -89,16 +91,29 @@ export default function App() {
   const [isCreateModalOpen, setIsCreateModalOpen] = useState(false);
   const [toast, setToast] = useState({ visible: false, message: '' });
   const [pendingPrompt, setPendingPrompt] = useState(null);
+  const [engineSessionId, setEngineSessionId] = useState(null);
+  const [engineStatus, setEngineStatus] = useState(() => ({
+    status: typeof window !== 'undefined' && window.electronAPI?.getEngineConfig ? 'starting' : 'ready',
+    host: '127.0.0.1',
+    port: 8000,
+    error: null
+  }));
+  const [isRetryingEngine, setIsRetryingEngine] = useState(false);
   const toastTimeoutRef = useRef(null);
+  const syncedForReadyRef = useRef(false);
+  const activeChatRef = useRef(null);
 
-  // Sync with engine or restore saved workspace on startup
-  useEffect(() => {
-    const list = getSavedWorkspaces();
-    setAllProjects(list);
-
-    getWorkspaceStatus().then(async (res) => {
+  const syncWorkspaceWithEngine = async () => {
+    try {
+      const res = await getWorkspaceStatus();
       if (res.success && res.data?.id) {
-        setActiveWorkspace(res.data);
+        setActiveWorkspace((prev) => ({
+          ...prev,
+          ...res.data
+        }));
+        if (res.data?.sessionId) {
+          setEngineSessionId(res.data.sessionId);
+        }
       } else {
         const saved = getSavedActiveWorkspace();
         if (saved?.rootPath) {
@@ -110,15 +125,109 @@ export default function App() {
                 ...saved,
                 ...openRes.data
               });
+              if (openRes.data.sessionId) {
+                setEngineSessionId(openRes.data.sessionId);
+              }
             }
           } catch (e) {
             console.warn('Auto-reconnect workspace on startup failed:', e);
           }
         }
       }
-    });
+    } catch (e) {
+      console.warn('Workspace status sync failed:', e);
+    }
+  };
+
+  // Wait for Electron sidecar readiness before querying /workspace/status
+  useEffect(() => {
+    const list = getSavedWorkspaces();
+    setAllProjects(list);
+
+    const api = typeof window !== 'undefined' ? window.electronAPI : null;
+    if (!api?.getEngineConfig) {
+      syncedForReadyRef.current = true;
+      syncWorkspaceWithEngine();
+      return undefined;
+    }
+
+    let active = true;
+    const handleEngineStatus = (statusObj) => {
+      if (!active || !statusObj) return;
+      setEngineStatus({
+        status: statusObj.status || 'starting',
+        host: statusObj.host || '127.0.0.1',
+        port: statusObj.port || 8000,
+        error: statusObj.error || null
+      });
+      if (statusObj.status === 'ready') {
+        if (!syncedForReadyRef.current) {
+          syncedForReadyRef.current = true;
+          syncWorkspaceWithEngine();
+        }
+      } else {
+        syncedForReadyRef.current = false;
+      }
+    };
+
+    const unsubscribe = typeof api.onEngineStatus === 'function'
+      ? api.onEngineStatus(handleEngineStatus)
+      : null;
+
+    api.getEngineConfig().then((cfg) => {
+      if (active && cfg) {
+        handleEngineStatus(cfg);
+      }
+    }).catch(() => {});
+
+    return () => {
+      active = false;
+      if (typeof unsubscribe === 'function') unsubscribe();
+    };
   }, []);
 
+  // Keep workspace-level engineSessionId in sync when no chat is explicitly selected
+  useEffect(() => {
+    if (!selectedChat) {
+      const wsSessionId = activeWorkspace?.sessionId || getActiveEngineSessionId();
+      if (wsSessionId) {
+        setEngineSessionId(wsSessionId);
+      }
+    }
+  }, [activeWorkspace?.rootPath, activeWorkspace?.sessionId, selectedChat]);
+
+  const handleRetryEngine = async () => {
+    const api = typeof window !== 'undefined' ? window.electronAPI : null;
+    if (!api?.restartEngine || isRetryingEngine) return;
+    setIsRetryingEngine(true);
+    syncedForReadyRef.current = false;
+    setEngineStatus((prev) => ({ ...prev, status: 'starting', error: null }));
+    try {
+      const nextState = await api.restartEngine();
+      if (nextState) {
+        setEngineStatus({
+          status: nextState.status || 'failed',
+          host: nextState.host || '127.0.0.1',
+          port: nextState.port || 8000,
+          error: nextState.error || null
+        });
+        if (nextState.status === 'ready' && !syncedForReadyRef.current) {
+          syncedForReadyRef.current = true;
+          syncWorkspaceWithEngine();
+          showToast('Engine connected');
+        }
+      }
+    } catch (err) {
+      setEngineStatus((prev) => ({
+        ...prev,
+        status: 'failed',
+        error: err?.message || 'Failed to restart engine sidecar'
+      }));
+    } finally {
+      setIsRetryingEngine(false);
+    }
+  };
+
   const showToast = (message) => {
     if (toastTimeoutRef.current) {
       clearTimeout(toastTimeoutRef.current);
@@ -136,9 +245,13 @@ export default function App() {
     setToast((prev) => ({ ...prev, visible: false }));
   };
 
-  // Open an existing chat session from recents list
-  const handleOpenChat = (chat) => {
+  // Open an existing chat session from recents list and hydrate from GET /session/history when available
+  const handleOpenChat = async (chat) => {
+    const targetSessionId = chat.sessionId || chat.id || activeWorkspace?.sessionId || getActiveEngineSessionId() || null;
+    activeChatRef.current = chat.id;
     setSelectedChat(chat);
+    setEngineSessionId(targetSessionId);
+
     if (chat.messages && chat.messages.length > 0) {
       const normalized = chat.messages.map((m) => ({
         ...m,
@@ -157,6 +270,26 @@ export default function App() {
       ]);
     }
     setCurrentView('chat');
+
+    if (targetSessionId) {
+      try {
+        const historyRes = await getSessionHistory(targetSessionId);
+        if (
+          activeChatRef.current === chat.id &&
+          historyRes?.success &&
+          Array.isArray(historyRes.data?.messages) &&
+          historyRes.data.messages.length > 0
+        ) {
+          const normalizedHistory = historyRes.data.messages.map((m) => ({
+            ...m,
+            role: m.role || (m.sender === 'user' ? 'user' : 'assistant'),
+            content: m.content ?? m.text ?? '',
+            status: 'done'
+          }));
+          setMessages(normalizedHistory);
+        }
+      } catch {}
+    }
   };
 
   // Create a new chat session with prompt typed in ProjectDetailView
@@ -173,14 +306,19 @@ export default function App() {
       timestamp: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
     };
 
+    const chatId = `chat-${Date.now()}`;
     const newChatObj = {
-      id: `chat-${Date.now()}`,
+      id: chatId,
+      sessionId: chatId,
       title: aiTitle,
       dateStr: new Date().toLocaleDateString('en-US', { month: 'short', day: 'numeric' }),
       pinned: false,
       messages: [userMessage]
     };
 
+    activeChatRef.current = chatId;
+    setEngineSessionId(chatId);
+
     const currentProj = selectedProject || activeWorkspace;
     if (currentProj) {
       const { newChat } = addProjectChat(currentProj.id, newChatObj);
@@ -259,11 +397,13 @@ export default function App() {
   const handleCreateProjectFromModal = async ({ name, description, rootPath }) => {
     let symbolCount = 0;
     let state = 'READY';
+    let sessionId = null;
 
     if (rootPath) {
       const res = await openWorkspace(rootPath);
       if (res.success) {
         symbolCount = res.data?.symbolCount || 0;
+        sessionId = res.data?.sessionId || null;
       }
     }
 
@@ -274,12 +414,18 @@ export default function App() {
       rootPath: rootPath || undefined,
       state,
       symbolCount,
+      sessionId: sessionId || undefined,
       dateStr: new Date().toLocaleDateString('en-US', { month: 'short', day: 'numeric' }),
       chats: []
     };
 
     saveWorkspaceToList(newProject);
     setAllProjects(getSavedWorkspaces());
+    setSelectedChat(null);
+    activeChatRef.current = null;
+    if (sessionId) {
+      setEngineSessionId(sessionId);
+    }
     setSelectedProject(newProject);
     setActiveWorkspace(newProject);
     setCurrentView('project-detail');
@@ -348,13 +494,57 @@ export default function App() {
               onOpenSettings={() => setIsSettingsOpen(true)}
             />
 
+            {engineStatus.status === 'failed' && (
+              <div
+                className="error-card"
+                role="alert"
+                style={{ margin: '12px 20px 0', flexShrink: 0 }}
+              >
+                <div className="error-card-header" style={{ justifyContent: 'space-between' }}>
+                  <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
+                    <svg
+                      width="16"
+                      height="16"
+                      viewBox="0 0 24 24"
+                      fill="none"
+                      stroke="currentColor"
+                      strokeWidth="2"
+                      strokeLinecap="round"
+                      strokeLinejoin="round"
+                      aria-hidden="true"
+                    >
+                      <circle cx="12" cy="12" r="10" />
+                      <line x1="12" y1="8" x2="12" y2="12" />
+                      <line x1="12" y1="16" x2="12.01" y2="16" />
+                    </svg>
+                    <span>Engine failed to start</span>
+                  </div>
+                  <button
+                    type="button"
+                    className="action-btn primary"
+                    onClick={handleRetryEngine}
+                    disabled={isRetryingEngine}
+                  >
+                    {isRetryingEngine ? 'Retrying...' : 'Retry'}
+                  </button>
+                </div>
+                <div className="error-detail-text">
+                  {engineStatus.error || 'FastAPI sidecar failed to respond on 127.0.0.1.'}
+                </div>
+              </div>
+            )}
+
             {currentView === 'workspace' ? (
               <WorkspacePanel
                 activeWorkspace={activeWorkspace}
                 setActiveWorkspace={setActiveWorkspace}
                 setCurrentView={setCurrentView}
                 onSelectProject={(proj) => {
+                  setSelectedChat(null);
+                  activeChatRef.current = null;
                   setSelectedProject(proj);
+                  const nextSession = proj?.sessionId || getActiveEngineSessionId();
+                  if (nextSession) setEngineSessionId(nextSession);
                   setCurrentView('project-detail');
                 }}
                 onToast={showToast}
@@ -390,6 +580,7 @@ export default function App() {
                 setMessages={setMessages}
                 onToast={showToast}
                 activeWorkspace={activeWorkspace}
+                sessionId={engineSessionId}
                 pendingPrompt={pendingPrompt}
                 onClearPendingPrompt={() => setPendingPrompt(null)}
               />
```

### `app/src/components/ChatArea.jsx`

```diff
diff --git a/app/src/components/ChatArea.jsx b/app/src/components/ChatArea.jsx
index 0c4725a..15c7df5 100644
--- a/app/src/components/ChatArea.jsx
+++ b/app/src/components/ChatArea.jsx
@@ -8,6 +8,7 @@ export default function ChatArea({
   setMessages,
   onToast,
   activeWorkspace,
+  sessionId,
   pendingPrompt: externalPendingPrompt,
   onClearPendingPrompt: externalOnClearPendingPrompt
 }) {
@@ -147,6 +148,7 @@ export default function ChatArea({
           messages={messages}
           setMessages={setMessages}
           onToast={onToast}
+          sessionId={sessionId}
           pendingPrompt={activePendingPrompt}
           onClearPendingPrompt={handleClearPendingPrompt}
         />
```

### `app/src/components/ChatMode.jsx`

```diff
diff --git a/app/src/components/ChatMode.jsx b/app/src/components/ChatMode.jsx
index 86803fd..8417717 100644
--- a/app/src/components/ChatMode.jsx
+++ b/app/src/components/ChatMode.jsx
@@ -79,9 +79,10 @@ The Context Engine queries this graph directly before passing minimal context sl
   }
 ];
 
-export default function ChatMode({ messages, setMessages, onToast, pendingPrompt, onClearPendingPrompt }) {
+export default function ChatMode({ messages, setMessages, onToast, pendingPrompt, onClearPendingPrompt, sessionId }) {
   const [inputText, setInputText] = useState('');
   const [isStreaming, setIsStreaming] = useState(false);
+  const [stageLabel, setStageLabel] = useState(null);
   const textareaRef = useRef(null);
   const messagesEndRef = useRef(null);
 
@@ -117,8 +118,10 @@ export default function ChatMode({ messages, setMessages, onToast, pendingPrompt
   const executeAgentStream = async (promptText) => {
     if (!promptText || isStreaming) return;
     setIsStreaming(true);
+    setStageLabel(null);
 
     const asstMsgId = `asst-${Date.now()}`;
+    let generatedPreviewsCount = 0;
 
     // Place placeholder assistant message in thinking state
     setMessages((prev) => [
@@ -134,7 +137,7 @@ export default function ChatMode({ messages, setMessages, onToast, pendingPrompt
 
     await streamChatMessage({
       message: promptText,
-      sessionId: null, // Let engine associate with active session
+      sessionId: sessionId || null,
       onThinking: () => {
         setMessages((prev) =>
           prev.map((msg) =>
@@ -142,6 +145,15 @@ export default function ChatMode({ messages, setMessages, onToast, pendingPrompt
           )
         );
       },
+      onStage: (frame) => {
+        const label = frame?.detail || frame?.stage;
+        if (label) setStageLabel(String(label));
+      },
+      onPreviews: (previews) => {
+        if (Array.isArray(previews)) {
+          generatedPreviewsCount = previews.length;
+        }
+      },
       onToken: (token, fullText) => {
         setMessages((prev) =>
           prev.map((msg) =>
@@ -159,8 +171,15 @@ export default function ChatMode({ messages, setMessages, onToast, pendingPrompt
               : msg
           )
         );
+        setStageLabel(null);
         setIsStreaming(false);
-        if (onToast) onToast('Response complete');
+        if (onToast) {
+          onToast(
+            generatedPreviewsCount > 0
+              ? `Response complete · ${generatedPreviewsCount} diff preview(s) ready`
+              : 'Response complete'
+          );
+        }
       },
       onError: (structuredError) => {
         // Enforce Section 4: Only structured ApiResponse error reaches the DOM
@@ -178,6 +197,7 @@ export default function ChatMode({ messages, setMessages, onToast, pendingPrompt
               : msg
           )
         );
+        setStageLabel(null);
         setIsStreaming(false);
         if (onToast) onToast(`Agent error: ${structuredError.error?.code || 'Failed'}`);
       }
@@ -286,6 +306,12 @@ export default function ChatMode({ messages, setMessages, onToast, pendingPrompt
                 <span className="chip-label">Precise (Tree-sitter AST)</span>
               </div>
 
+              {isStreaming && stageLabel && (
+                <div className="quality-chip" aria-live="polite" title="LangGraph Agent Stage">
+                  <span className="chip-label">{stageLabel}</span>
+                </div>
+              )}
+
               {/* Non-functional attach icon button */}
               <button
                 type="button"
```

### `app/src/components/SettingsModal.jsx`

```diff
diff --git a/app/src/components/SettingsModal.jsx b/app/src/components/SettingsModal.jsx
index 57220a5..3fb7fcf 100644
--- a/app/src/components/SettingsModal.jsx
+++ b/app/src/components/SettingsModal.jsx
@@ -1,22 +1,29 @@
 import React, { useState, useEffect } from 'react';
-import { getEngineConfig } from '../services/workspaceService';
+import { getEngineConfig, getEngineRuntimeInfo } from '../services/workspaceService';
+
+const DEFAULT_MODEL_NAME = 'nvidia/nemotron-3.5-lightning-30b-a3b';
 
 export default function SettingsModal({ isOpen, onClose }) {
   const [config, setConfig] = useState(null);
+  const [runtimeInfo, setRuntimeInfo] = useState({ host: '127.0.0.1', port: 8000 });
   const [isLoading, setIsLoading] = useState(false);
 
   useEffect(() => {
     if (isOpen) {
       setIsLoading(true);
-      getEngineConfig().then((res) => {
+      Promise.all([getEngineConfig(), getEngineRuntimeInfo()]).then(([res, rt]) => {
         setIsLoading(false);
+        if (rt) {
+          setRuntimeInfo(rt);
+        }
         if (res.success) {
           setConfig(res.data);
         } else {
           setConfig({
-            modelName: 'nvidia/nemotron-4-340b-instruct',
+            modelName: DEFAULT_MODEL_NAME,
             apiBase: 'https://integrate.api.nvidia.com/v1',
             hasApiKey: false,
+            specVersion: 'spec-v1.0.0',
             offline: true
           });
         }
@@ -26,6 +33,10 @@ export default function SettingsModal({ isOpen, onClose }) {
 
   if (!isOpen) return null;
 
+  const resolvedHost = config?.host || runtimeInfo?.host || '127.0.0.1';
+  const resolvedPort = config?.port || runtimeInfo?.port || 8000;
+  const specVersion = config?.specVersion || 'spec-v1.0.0';
+
   return (
     <div className="modal-backdrop" onClick={onClose} role="dialog" aria-modal="true">
       <div className="modal-container" onClick={(e) => e.stopPropagation()}>
@@ -73,7 +84,7 @@ export default function SettingsModal({ isOpen, onClose }) {
             <div className="config-row">
               <span className="config-label">LLM Provider (Fixed V1)</span>
               <span className="config-value highlight">
-                {config?.modelName || 'nvidia/nemotron-4-340b-instruct'} (Sole Provider)
+                {config?.modelName || DEFAULT_MODEL_NAME} (Sole Provider)
               </span>
             </div>
 
@@ -86,7 +97,9 @@ export default function SettingsModal({ isOpen, onClose }) {
 
             <div className="config-row">
               <span className="config-label">Sidecar Network Binding</span>
-              <span className="config-value code-font">127.0.0.1:8000 (Loopback-Only)</span>
+              <span className="config-value code-font">
+                {resolvedHost}:{resolvedPort} (Loopback-Only)
+              </span>
             </div>
 
             <div className="config-row">
@@ -120,7 +133,7 @@ export default function SettingsModal({ isOpen, onClose }) {
         </div>
 
         <div className="modal-footer">
-          <span className="footer-spec-version">Specification: spec-v1.0.0</span>
+          <span className="footer-spec-version">Specification: {specVersion}</span>
           <button type="button" className="action-btn primary" onClick={onClose}>
             Done
           </button>
```

### `app/src/components/doc-surface/DiffViewer.jsx`

```diff
diff --git a/app/src/components/doc-surface/DiffViewer.jsx b/app/src/components/doc-surface/DiffViewer.jsx
index a56ea05..8c94504 100644
--- a/app/src/components/doc-surface/DiffViewer.jsx
+++ b/app/src/components/doc-surface/DiffViewer.jsx
@@ -24,18 +24,27 @@ export const INITIAL_PREVIEW = {
      pattern = re.compile(r'<proposed_change\\s+file=["\\']([^"\\']+)["\\']>(.*?)</proposed_change>', re.DOTALL)`
 };
 
-export default function DiffViewer({ onToast }) {
+function readStoredPreviews() {
+  try {
+    const q = localStorage.getItem('intellego_pending_previews');
+    if (q) {
+      const parsed = JSON.parse(q);
+      if (Array.isArray(parsed) && parsed.length > 0) return parsed;
+    }
+    const single = localStorage.getItem('intellego_active_preview');
+    if (single) {
+      const parsedSingle = JSON.parse(single);
+      if (parsedSingle && typeof parsedSingle === 'object') return [parsedSingle];
+    }
+  } catch {}
+  return null;
+}
+
+export default function DiffViewer({ onToast, activeWorkspace }) {
   const [pendingQueue, setPendingQueue] = useState(() => {
-    try {
-      const q = localStorage.getItem('intellego_pending_previews');
-      if (q) {
-        const parsed = JSON.parse(q);
-        if (Array.isArray(parsed) && parsed.length > 0) return parsed;
-      }
-      const single = localStorage.getItem('intellego_active_preview');
-      if (single) return [JSON.parse(single)];
-    } catch {}
-    return [INITIAL_PREVIEW];
+    const stored = readStoredPreviews();
+    if (stored) return stored;
+    return activeWorkspace?.rootPath ? [] : [INITIAL_PREVIEW];
   });
 
   const [activeIndex, setActiveIndex] = useState(0);
@@ -45,23 +54,18 @@ export default function DiffViewer({ onToast }) {
   const activePreview = pendingQueue[activeIndex] || null;
 
   useEffect(() => {
-    try {
-      const q = localStorage.getItem('intellego_pending_previews');
-      if (q) {
-        const parsed = JSON.parse(q);
-        if (Array.isArray(parsed) && parsed.length > 0) {
-          setPendingQueue(parsed);
-          setActiveIndex(0);
-          return;
-        }
-      }
-      const single = localStorage.getItem('intellego_active_preview');
-      if (single) {
-        setPendingQueue([JSON.parse(single)]);
-        setActiveIndex(0);
-      }
-    } catch {}
-  }, []);
+    const stored = readStoredPreviews();
+    if (stored) {
+      setPendingQueue(stored);
+      setActiveIndex(0);
+    } else if (activeWorkspace?.rootPath) {
+      setPendingQueue([]);
+      setActiveIndex(0);
+    } else {
+      setPendingQueue([INITIAL_PREVIEW]);
+      setActiveIndex(0);
+    }
+  }, [activeWorkspace?.rootPath]);
 
   const removeCurrentFromQueue = () => {
     const updated = pendingQueue.filter((_, idx) => idx !== activeIndex);
```

### `app/test_services.js`

```diff
diff --git a/app/test_services.js b/app/test_services.js
index 255b112..81686bd 100644
--- a/app/test_services.js
+++ b/app/test_services.js
@@ -20,10 +20,21 @@ import {
   addProjectChat,
   updateProjectChat,
   deleteProjectChat,
-  moveChatToProject
+  moveChatToProject,
+  getSessionHistory,
+  getWorkspaceStatus
 } from './src/services/workspaceService.js';
 
 import {
+  ENGINE_HOST,
+  ENGINE_PORT,
+  ENGINE_BASE_URL,
+  WS_STREAM_URL,
+  HTTP_STREAM_URL,
+  getEngineRuntimeInfo,
+  getEngineBaseUrl,
+  getWsStreamUrl,
+  streamChatMessage,
   normalizeApiResponseError
 } from './src/services/agentRuntime.js';
 
@@ -204,3 +215,229 @@ test('Pinned sorting priority for workspaces and chats', () => {
   assert.strictEqual(sortedChats[0].id, 'c2');
   assert.strictEqual(sortedChats[1].id, 'c1');
 });
+
+test('Dynamic engine URL resolution uses electronAPI port and falls back to 127.0.0.1:8000', async () => {
+  const prevWindow = globalThis.window;
+  const prevFetch = globalThis.fetch;
+
+  try {
+    // 1. Default fallback when electronAPI is unavailable
+    delete globalThis.window;
+    assert.strictEqual(ENGINE_HOST, '127.0.0.1');
+    assert.strictEqual(ENGINE_PORT, 8000);
+    assert.strictEqual(ENGINE_BASE_URL, 'http://127.0.0.1:8000');
+    assert.strictEqual(WS_STREAM_URL, 'ws://127.0.0.1:8000/chat/stream');
+    assert.strictEqual(HTTP_STREAM_URL, 'http://127.0.0.1:8000/chat/stream');
+
+    assert.strictEqual(await getEngineBaseUrl(), 'http://127.0.0.1:8000');
+    assert.strictEqual(await getWsStreamUrl(), 'ws://127.0.0.1:8000/chat/stream');
+
+    // 2. Dynamic Electron sidecar port resolution + loopback clamping
+    globalThis.window = {
+      electronAPI: {
+        getEngineConfig: async () => ({
+          status: 'ready',
+          host: '0.0.0.0', // Must clamp strictly to 127.0.0.1
+          port: 45123
+        })
+      }
+    };
+
+    const info = await getEngineRuntimeInfo();
+    assert.strictEqual(info.host, '127.0.0.1');
+    assert.strictEqual(info.port, 45123);
+    assert.strictEqual(await getEngineBaseUrl(), 'http://127.0.0.1:45123');
+    assert.strictEqual(await getWsStreamUrl(), 'ws://127.0.0.1:45123/chat/stream');
+
+    // 3. Verify workspaceService & toolRuntime fetch against dynamic port
+    const requestedUrls = [];
+    globalThis.fetch = async (url) => {
+      requestedUrls.push(url);
+      return {
+        ok: true,
+        status: 200,
+        json: async () => ({
+          success: true,
+          message: 'ok',
+          data: { messages: [{ id: 'm1', role: 'user', content: 'hi' }] }
+        })
+      };
+    };
+
+    await getWorkspaceStatus();
+    const hist = await getSessionHistory('sess-123');
+    await applyEdit('prev-dynamic-1');
+
+    assert.strictEqual(requestedUrls[0], 'http://127.0.0.1:45123/workspace/status');
+    assert.strictEqual(requestedUrls[1], 'http://127.0.0.1:45123/session/history?sessionId=sess-123');
+    assert.strictEqual(requestedUrls[2], 'http://127.0.0.1:45123/edit/apply');
+    assert.strictEqual(hist.success, true);
+    assert.strictEqual(hist.data.messages.length, 1);
+  } finally {
+    if (prevWindow === undefined) delete globalThis.window;
+    else globalThis.window = prevWindow;
+    if (prevFetch === undefined) delete globalThis.fetch;
+    else globalThis.fetch = prevFetch;
+  }
+});
+
+test('streamChatMessage handles typed WS frames, forwards sessionId, and prevents JSON leaks', async () => {
+  const prevWindow = globalThis.window;
+  const prevWebSocket = globalThis.WebSocket;
+  global.localStorage.clear();
+
+  let capturedUrl = null;
+  let capturedSentPayload = null;
+
+  class MockWebSocket {
+    constructor(url) {
+      capturedUrl = url;
+      queueMicrotask(() => {
+        this.onopen?.();
+        this.onmessage?.({
+          data: JSON.stringify({ type: 'stage', stage: 'planner', detail: 'Planning edits' })
+        });
+        this.onmessage?.({
+          data: JSON.stringify({ type: 'token', token: 'Hello ' })
+        });
+        this.onmessage?.({
+          data: JSON.stringify({ token: 'world!' })
+        });
+        this.onmessage?.({
+          data: JSON.stringify({
+            type: 'previews',
+            previews: [{ id: 'prev-99', filePath: 'app.py', diff: '+print(1)' }]
+          })
+        });
+        this.onclose?.({ code: 1000 });
+      });
+    }
+    send(payload) {
+      capturedSentPayload = JSON.parse(payload);
+    }
+    close() {}
+  }
+
+  try {
+    globalThis.window = {
+      electronAPI: {
+        getEngineConfig: async () => ({ status: 'ready', host: '127.0.0.1', port: 45124 })
+      }
+    };
+    globalThis.WebSocket = MockWebSocket;
+
+    const stages = [];
+    const tokens = [];
+    let previewsSeen = null;
+    let completedText = null;
+    let errorSeen = null;
+    let thinkingCalled = false;
+
+    await streamChatMessage({
+      message: 'Explain AST',
+      sessionId: 'sess-xyz',
+      onThinking: () => { thinkingCalled = true; },
+      onStage: (s) => stages.push(s),
+      onToken: (tok, full) => tokens.push({ tok, full }),
+      onPreviews: (p) => { previewsSeen = p; },
+      onComplete: (text) => { completedText = text; },
+      onError: (err) => { errorSeen = err; }
+    });
+
+    assert.strictEqual(thinkingCalled, true);
+    assert.strictEqual(capturedUrl, 'ws://127.0.0.1:45124/chat/stream');
+    assert.deepStrictEqual(capturedSentPayload, { message: 'Explain AST', sessionId: 'sess-xyz' });
+    assert.strictEqual(stages.length, 1);
+    assert.strictEqual(stages[0].stage, 'planner');
+    assert.strictEqual(tokens.length, 2);
+    assert.strictEqual(completedText, 'Hello world!');
+    assert.strictEqual(errorSeen, null);
+    assert.strictEqual(previewsSeen?.length, 1);
+    assert.strictEqual(previewsSeen[0].id, 'prev-99');
+    assert.strictEqual(JSON.parse(global.localStorage.getItem('intellego_active_preview')).id, 'prev-99');
+    assert.strictEqual(JSON.parse(global.localStorage.getItem('intellego_pending_previews')).length, 1);
+  } finally {
+    if (prevWindow === undefined) delete globalThis.window;
+    else globalThis.window = prevWindow;
+    if (prevWebSocket === undefined) delete globalThis.WebSocket;
+    else globalThis.WebSocket = prevWebSocket;
+  }
+});
+
+test('streamChatMessage handles typed WS error frames and plain text fallback cleanly', async () => {
+  const prevWindow = globalThis.window;
+  const prevWebSocket = globalThis.WebSocket;
+  const prevFetch = globalThis.fetch;
+
+  try {
+    delete globalThis.window;
+    let fetchCalled = false;
+    globalThis.fetch = async () => {
+      fetchCalled = true;
+      throw new Error('HTTP fallback should not run after WS error frame');
+    };
+
+    // 1. Typed WS error frame
+    globalThis.WebSocket = class ErrorMockWebSocket {
+      constructor() {
+        queueMicrotask(() => {
+          this.onopen?.();
+          this.onmessage?.({
+            data: JSON.stringify({
+              type: 'error',
+              error: { code: 'NO_ACTIVE_WORKSPACE', detail: 'Open a workspace first' }
+            })
+          });
+        });
+      }
+      send() {}
+      close() {
+        this.onclose?.({ code: 1000 });
+      }
+    };
+
+    let receivedErr = null;
+    let completed = false;
+    await streamChatMessage({
+      message: 'hi',
+      sessionId: 'sess-err',
+      onComplete: () => { completed = true; },
+      onError: (e) => { receivedErr = e; }
+    });
+
+    assert.strictEqual(fetchCalled, false);
+    assert.strictEqual(completed, false);
+    assert.strictEqual(receivedErr?.success, false);
+    assert.strictEqual(receivedErr?.error?.code, 'NO_ACTIVE_WORKSPACE');
+    assert.strictEqual(receivedErr?.error?.detail, 'Open a workspace first');
+
+    // 2. Non-JSON plain text fallback
+    globalThis.WebSocket = class PlainTextWebSocket {
+      constructor() {
+        queueMicrotask(() => {
+          this.onopen?.();
+          this.onmessage?.({ data: 'Plain ' });
+          this.onmessage?.({ data: 'text chunk' });
+          this.onclose?.({ code: 1000 });
+        });
+      }
+      send() {}
+      close() {}
+    };
+
+    let plainDone = null;
+    await streamChatMessage({
+      message: 'hello',
+      sessionId: 'sess-plain',
+      onComplete: (txt) => { plainDone = txt; }
+    });
+    assert.strictEqual(plainDone, 'Plain text chunk');
+  } finally {
+    if (prevWindow === undefined) delete globalThis.window;
+    else globalThis.window = prevWindow;
+    if (prevWebSocket === undefined) delete globalThis.WebSocket;
+    else globalThis.WebSocket = prevWebSocket;
+    if (prevFetch === undefined) delete globalThis.fetch;
+    else globalThis.fetch = prevFetch;
+  }
+});
```

### `README.md`

```diff
diff --git a/README.md b/README.md
index a24aa9a..ff07191 100644
--- a/README.md
+++ b/README.md
@@ -6,26 +6,21 @@
 <img src="https://img.shields.io/badge/Shell-Electron-47848F?style=for-the-badge">
 <img src="https://img.shields.io/badge/Renderer-React%20%2B%20Vite-61DAFB?style=for-the-badge&labelColor=20232A">
 <img src="https://img.shields.io/badge/Engine-FastAPI-009688?style=for-the-badge">
+<img src="https://img.shields.io/badge/Parser-Tree--sitter-4B8BBE?style=for-the-badge">
+<img src="https://img.shields.io/badge/Agents-LangGraph-1C3C3C?style=for-the-badge">
 <img src="https://img.shields.io/badge/Storage-SQLite-003B57?style=for-the-badge">
 <img src="https://img.shields.io/badge/LLM-NVIDIA%20Nemotron-76B900?style=for-the-badge">
 </div>
 
-> **Quick Start (Windows):** Run `setup.bat`. The script checks your environment, builds your virtual environment, and installs every dependency. Your setup finishes in one step.
-
 ---
 
 # <img src="https://raw.githubusercontent.com/tabler/tabler-icons/main/icons/outline/info-circle.svg" width="22" height="22" align="center"/> **Overview**
 
 **Intellego** is a native desktop AI software-engineering platform for developers who need real, unsandboxed access to their own codebase — not a terminal-only assistant, not a browser-sandboxed web app.
 
-It uses:
-
-* **Repository Intelligence Engine** — parses the repo once via Tree-sitter and maintains a continuously-updated symbol/dependency graph instead of re-reading files on every request
-* **Context Engine** — pulls only the minimal, relevant slice of that graph, memory, and git history for each task, keeping token usage low
-* **LangGraph Agent Runtime** — a Planner → Coder → Reviewer chain that reasons over the assembled context and proposes changes
-* **NVIDIA Nemotron (Build API)** — the LLM provider behind every agent's reasoning step
+It pairs an Electron + React desktop UI with a supervised local FastAPI sidecar that builds a persistent **Semantic Knowledge Graph** via Tree-sitter, retrieves minimal task context through a dedicated **Context Engine**, orchestrates reasoning through a **LangGraph (`Planner → Coder → Reviewer`)** workflow powered by **NVIDIA Nemotron**, and gates every file or git mutation behind an explicit diff preview and approval step.
 
-> Local-first by design: everything except the actual model call runs on the developer's own machine.
+> Local-first by design: everything except the NVIDIA Nemotron API call runs on `127.0.0.1` on the developer's own machine.
 
 ---
 
@@ -34,19 +29,20 @@ It uses:
 ```
 Repository (on disk)
             ↓
-Electron Renderer (React) ←──HTTP/WS──→ FastAPI Sidecar Engine
-            ↓                                    ↓
-┌─────────────────────────────┐   ┌───────────────────────────────┐
-│  Desktop UI                 │   │  1. Repository Intelligence   │
-│  - File Explorer            │   │     Engine (Tree-sitter)      │
-│  - Chat Panel               │   │  2. Context Engine            │
-│  - Diff Viewer              │   │  3. Agent Runtime (LangGraph) │
-│  - Command Palette          │   │  4. Tool Runtime (permission) │
-└─────────────────────────────┘   └───────────────┬───────────────┘
-                                                  ↓
-                                    SQLite (graph, sessions, memory)
-                                                  ↓
-                                    NVIDIA Nemotron (only external call)
+Electron Main (Sidecar Supervisor) ──spawns/healthcheck──→ FastAPI Sidecar (127.0.0.1:<port>)
+            │ IPC (preload contextBridge)                         ↓
+            ▼                                      ┌───────────────────────────────┐
+Electron Renderer (React + Vite) ◄──HTTP/WS──►     │  1. Repository Intelligence   │
+┌─────────────────────────────┐                    │     (Tree-sitter + watchdog)  │
+│  System A (App Shell)       │                    │  2. Context Engine (LKG/cap)  │
+│  - Workspace Projects Grid  │                    │  3. Agent Runtime (LangGraph) │
+│  - Streaming Chat Panel     │                    │  4. Tool Runtime (jailed/TTL) │
+│  - Git & Settings Panels    │                    └───────────────┬───────────────┘
+│  System B (.doc-surface)    │                                    ↓
+│  - Diff-Before-Apply Viewer │                    SQLite (WAL, symbols, edges,
+│  - Knowledge Graph Explorer │                    file_hashes, memory, spec-v1)
+└─────────────────────────────┘                                    ↓
+                                                   NVIDIA Nemotron (sole V1 LLM)
 ```
 
 ---
@@ -54,22 +50,22 @@ Electron Renderer (React) ←──HTTP/WS──→ FastAPI Sidecar Engine
 # <img src="https://raw.githubusercontent.com/tabler/tabler-icons/main/icons/outline/sparkles.svg" width="22" height="22" align="center"/> **Features**
 
 ### <img src="https://raw.githubusercontent.com/tabler/tabler-icons/main/icons/outline/message-circle.svg" width="18" height="18" align="center"/> AI Chat
-Ask architecture and "where is X" questions grounded in the actual dependency graph, with streamed, markdown-rendered answers and clickable file references.
+Ask architecture and implementation questions grounded in the Semantic Knowledge Graph over `WS /chat/stream`, with live LangGraph stage indicators, markdown rendering, and persistent SQLite session history.
 
 ### <img src="https://raw.githubusercontent.com/tabler/tabler-icons/main/icons/outline/topology-star.svg" width="18" height="18" align="center"/> Semantic Knowledge Graph
-The repository is parsed once and kept as a live graph of files, symbols, and dependencies — updated incrementally on file changes, never rebuilt from scratch.
+Tree-sitter parses Python, JavaScript, TypeScript, and TSX files into AST symbols and `dependsOn` edges persisted in SQLite (`WAL` mode), updated incrementally via SHA-256 hashes and a debounced `watchdog` observer.
 
 ### <img src="https://raw.githubusercontent.com/tabler/tabler-icons/main/icons/outline/filter.svg" width="18" height="18" align="center"/> Context Engine
-Assembles only the context a task actually needs from the graph, project memory, and git history, instead of dumping whole files into every prompt.
+Retrieves matched symbols, 1-hop dependency neighbors, persisted `project_memory`, and recent `git log` commits under a strict token ceiling, serving last-known-good context while `RE-INDEXING`.
 
 ### <img src="https://raw.githubusercontent.com/tabler/tabler-icons/main/icons/outline/git-branch.svg" width="18" height="18" align="center"/> Agent Runtime
-A Planner → Coder → Reviewer chain orchestrated with LangGraph, reasoning over the assembled context before proposing any change.
+A real LangGraph `StateGraph` (`Planner → Coder → Reviewer`) calls NVIDIA Nemotron with exponential backoff and a bounded revision loop before emitting reviewer-approved responses and `<proposed_change>` blocks.
 
 ### <img src="https://raw.githubusercontent.com/tabler/tabler-icons/main/icons/outline/diff.svg" width="18" height="18" align="center"/> Diff-Before-Apply Editing
-Every file edit is shown as a reviewable diff first. Nothing writes to disk without explicit approval — enforced at the Tool Runtime, not just the UI.
+Every proposed edit generates a 1-hour-TTL unified diff preview (`POST /edit/preview`) rendered in the isolated System B `DiffViewer`. No file writes to disk without an explicit `POST /edit/apply` approval.
 
 ### <img src="https://raw.githubusercontent.com/tabler/tabler-icons/main/icons/outline/device-desktop.svg" width="18" height="18" align="center"/> Native Desktop Shell
-Full, unsandboxed filesystem access via Electron — live file-watching, a real file explorer, and OS-native install/update, not a browser tab.
+Electron main spawns and health-checks the Python sidecar on `127.0.0.1`, passes the negotiated port to React via `contextBridge` IPC, surfaces startup failures with recovery retry, and terminates the process tree on quit.
 
 ---
 
@@ -77,59 +73,69 @@ Full, unsandboxed filesystem access via Electron — live file-watching, a real
 
 | Layer | Technology |
 |-------|------------|
-| Desktop Shell | Electron |
-| Renderer UI | React + Vite |
-| Backend Engine | Python + FastAPI |
-| Code Parsing | Tree-sitter |
-| Agent Orchestration | LangGraph |
-| Persistence | SQLite |
-| LLM Provider | NVIDIA Nemotron (Build API) |
+| Desktop Shell | Electron 33 (`main.cjs` sidecar supervisor + `preload.cjs` IPC) |
+| Renderer UI | React 18 + Vite 5 (System A App Shell + System B `.doc-surface`) |
+| Backend Engine | Python 3.14 + FastAPI + Uvicorn (`127.0.0.1` loopback-only) |
+| Code Parsing | Tree-sitter 0.26 (`python`, `javascript`, `typescript`, `tsx`) + `watchdog` |
+| Agent Orchestration | LangGraph `StateGraph` (`Planner → Coder → Reviewer`) |
+| Persistence | SQLite (`WAL` mode, `spec-v1.0.0` schema, `file_hashes`, `project_memory`) |
+| LLM Provider | NVIDIA Nemotron (`nvidia/nemotron-3.5-lightning-30b-a3b`, Build API) |
 
 ---
 
 # <img src="https://raw.githubusercontent.com/tabler/tabler-icons/main/icons/outline/terminal-2.svg" width="22" height="22" align="center"/> **Setup**
 
-1. **Clone the repo:**
+1. **Clone the repository:**
 
 ```bash
 git clone https://github.com/ItzPnav/intellego.git
 cd intellego
 ```
 
-2. **Install renderer/shell dependencies:**
+2. **Install renderer and Electron dependencies:**
 
 ```bash
 cd app && npm install
 ```
 
-3. **Install engine dependencies:**
+3. **Create the Python virtual environment and install engine dependencies:**
 
 ```bash
-cd ../engine && pip install -r requirements.txt --break-system-packages
+cd ../engine
+python -m venv .venv
+.venv/Scripts/python -m pip install -r requirements.txt
 ```
 
-4. **Configure environment:**
+4. **Configure environment variables at the project root:**
 
 ```bash
 cp .env.example .env
-# Fill in NEMOTRON_API_KEY inside .env
+# Fill in NEMOTRON_API_KEY inside .env (never commit .env)
+```
+
+5. **Run the desktop application (automatically spawns the FastAPI sidecar):**
+
+```bash
+npm --prefix app run dev
 ```
 
-5. **Run the app:**
+6. **Run the full verification suites (backend, frontend, production build, and Electron E2E):**
 
 ```bash
-npm run dev
-# spawns the FastAPI sidecar and launches the Electron shell
+engine/.venv/Scripts/python engine/test_suite.py -v
+npm --prefix app test
+npm --prefix app run build
+npm --prefix app run e2e
 ```
 
 ---
 
 # <img src="https://raw.githubusercontent.com/tabler/tabler-icons/main/icons/outline/shield-check.svg" width="22" height="22" align="center"/> **Production Tips**
 
-* Keep `NEMOTRON_API_KEY` in `.env` only — never commit it or hardcode it in source.
-* Bind the FastAPI sidecar strictly to `127.0.0.1` — it should never be reachable off-loopback.
-* Cap incremental re-index frequency on very large repos to avoid thrashing the file-watcher.
-* Back up each workspace's SQLite database before running a spec-version migration.
+* Keep `NEMOTRON_API_KEY` inside `.env` only — `.gitignore` excludes `.env`, `.venv/`, `.intellego/`, and `__pycache__/`.
+* Keep the FastAPI sidecar bound strictly to `127.0.0.1`; Electron negotiates free loopback ports automatically and cleans up child trees on quit.
+* Keep SQLite `WAL` mode and `busy_timeout=5000` active so debounced `watchdog` incremental updates and read queries never collide.
+* Run `npm --prefix app run build` before launching packaged/production Electron (`NODE_ENV=production`) or running `npm --prefix app run e2e`.
 
 ---
 
@@ -138,26 +144,35 @@ npm run dev
 ### Workspace
 
 ```
-POST /workspace/open      — Open or create a Workspace for a given path
-POST /workspace/close     — Close the active Workspace
-GET  /workspace/status    — Current Workspace state
-POST /workspace/index     — Force a full re-index
+GET  /health              — Engine health probe and active spec version
+POST /workspace/open      — Open or create a Workspace and start incremental watcher
+POST /workspace/close     — Close Workspace, stop watcher, and clear pending previews
+GET  /workspace/status    — Current Workspace state (UNOPENED/OPENING/INDEXING/READY/RE-INDEXING/ERROR/CLOSED)
+POST /workspace/index     — Run incremental Tree-sitter index (or force full rescan)
+GET  /workspace/symbols   — Query persisted SQLite SymbolNodes by kind or text
 ```
 
 ### Chat & Sessions
 
 ```
-WS   /chat/stream         — Bidirectional streamed chat
-GET  /session/history     — Message history for the active Session
+WS   /chat/stream         — Bidirectional streamed LangGraph chat (stage, token, previews, error frames)
+POST /chat/stream         — HTTP chunked streaming fallback
+GET  /session/history     — Retrieve persisted message history for a Session
+POST /session/clear       — Clear messages for the active or specified Session
+GET  /memory              — List persisted Project Memory entries for the active Workspace
+POST /memory              — Upsert a Project Memory convention or decision
+GET  /config              — Read effective engine configuration (masked API key state)
+POST /config              — Update runtime model/API configuration
 ```
 
 ### Editing & Git
 
 ```
-POST /edit/preview        — Request a diff preview for a proposed change
-POST /edit/apply          — Apply a previously previewed edit
-GET  /git/status          — Current git status for the Workspace
-POST /git/commit          — Commit approved changes
+POST /edit/preview        — Generate a 1-hour-TTL unified diff preview without writing to disk
+POST /edit/apply          — Apply a previously previewed edit by valid previewId
+POST /tool/search         — Workspace-scoped read-only code search
+GET  /git/status          — Current git working-tree status for the Workspace
+POST /git/commit          — Stage and commit approved changes
 ```
 
 ---
@@ -165,22 +180,28 @@ POST /git/commit          — Commit approved changes
 # <img src="https://raw.githubusercontent.com/tabler/tabler-icons/main/icons/outline/map.svg" width="22" height="22" align="center"/> **Roadmap**
 
 * [ ] Full multi-agent runtime (Architect, Tester, Debugger, Security Auditor, Documenter)
-* [ ] Skills system (`/architect`, `/reviewer`, `/security`, ...)
+* [ ] Skills system (`/architect`, `/reviewer`, `/security`, `/tester`, `/explain`, `/commit`)
 * [ ] Testing automation and security analysis
 * [ ] Dedicated multi-file refactoring engine
 * [ ] Plugin SDK
 * [ ] Empty-repo project generation
+* [ ] Advanced documentation (API specs, sequence/Mermaid diagrams, migration guides)
+* [ ] Cross-platform installer packaging (`electron-builder`) and auto-update delivery
 * [ ] Cloud sync and shared team memory
 * [ ] Multi-provider LLM support (OpenAI, Anthropic, Google, Ollama, local)
+* [ ] Enterprise multi-seat governance and SSO
+* [ ] IDE companion extensions (VS Code, JetBrains, Neovim)
+* [ ] CI/CD agent integrations (GitHub Actions, Jira, Slack, Linear)
+* [ ] Repository analytics dashboards and live multi-user collaboration
 
 ---
 
 # <img src="https://raw.githubusercontent.com/tabler/tabler-icons/main/icons/outline/lock.svg" width="22" height="22" align="center"/> **Security Notes**
 
-* API keys live in `.env` only and are never committed.
-* The FastAPI sidecar is bound to `127.0.0.1` — no other process or network peer can reach it.
-* Every filesystem write or git-mutating action requires a prior `edit/preview` and explicit user approval; there is no silent-apply path.
-* Tool calls targeting a path outside the active Workspace root are rejected outright.
+* API keys live in `.env` only, are ignored by Git, and are never hardcoded, logged, or exposed via `/config` or the Settings modal.
+* The FastAPI sidecar is bound exclusively to `127.0.0.1` — no external host or network peer can connect to it.
+* Every filesystem write requires a prior `POST /edit/preview` and explicit user approval via `POST /edit/apply`; expired or unknown preview IDs are rejected.
+* Tool calls validate `realpath` and `commonpath` against the active Workspace root, rejecting path traversal or root-escape attempts outright.
 
 ---
 
@@ -189,10 +210,14 @@ POST /git/commit          — Commit approved changes
 ```
 intellego/
 │
-├── app/                # Electron main process + React/Vite renderer
-├── engine/              # FastAPI backend: RIE, Context Engine, Agent & Tool Runtime
-├── docs/                # PROJECT.md, FEATURES.md, SPEC.md, IMPLEMENTATION.md, PRD.md
-├── .env.example         # NEMOTRON_API_KEY and other config template
+├── app/                   # Electron main/preload + React/Vite renderer + e2e_verify.mjs
+├── engine/                # FastAPI sidecar: database, Tree-sitter RIE, Context Engine, LangGraph, Tool Runtime
+├── docs/                  # PROJECT.md, FEATURES.md, SPEC.md, IMPLEMENTATION.md, PRD.md, LLM_COUNCIL_VERDICT.md, V1_EDIT_AND_DIFF_LEDGER.md
+├── Final Year Project Memory/  # Obsidian project memory vault (Content/)
+├── .env.example           # Non-secret environment variable template
+├── FUTURE_FEATURES.md     # Append-only V2/V3 roadmap
+├── PROGRESS.md            # Append-only V1 completion checklist
+├── HOW_TO_RUN.md          # Quickstart and verification commands
 └── README.md
 ```
 
@@ -212,15 +237,14 @@ MIT License — use freely.
 
 # <img src="https://raw.githubusercontent.com/tabler/tabler-icons/main/icons/outline/heart.svg" width="22" height="22" align="center"/> **Credits**
 
-* **Electron** — native desktop shell and filesystem access
-* **Tree-sitter** — multi-language AST parsing
-* **LangGraph** — multi-agent orchestration
-* **SQLite** — embedded, local, per-workspace persistence
-* **NVIDIA Nemotron (Build API)** — LLM provider
+* **Electron** — native desktop shell, sidecar supervision, and OS dialogs
+* **Tree-sitter** — multi-language AST parsing (`python`, `javascript`, `typescript`, `tsx`)
+* **LangGraph** — stateful `Planner → Coder → Reviewer` orchestration
+* **SQLite** — embedded WAL-mode per-workspace persistence
+* **NVIDIA Nemotron (Build API)** — sole V1 LLM provider
 
 ---
 
 # Made with passion by **Kattu**
 
 > *Understand the repo once, act on it forever — no more re-reading the same codebase on every question.*
-# Intellego
```

### `HOW_TO_RUN.md`

```diff
diff --git a/HOW_TO_RUN.md b/HOW_TO_RUN.md
index f2c4105..44f3b57 100644
--- a/HOW_TO_RUN.md
+++ b/HOW_TO_RUN.md
@@ -1,74 +1,71 @@
 # How to Run Intellego
 
-Intellego consists of two main components that need to be run concurrently in separate terminal windows:
-1. **Engine** (Python/FastAPI Backend)
-2. **App** (Electron/React Frontend)
+Intellego ships as a unified **Electron + React/Vite** desktop application that automatically spawns, health-checks, and tears down its **FastAPI** backend sidecar on loopback (`127.0.0.1`).
 
 ## Prerequisites
-- **Node.js** (v18 or higher recommended)
-- **Python** (v3.9 or higher recommended)
-- **Git** (for repository indexing features)
+- **Node.js** (v18 or higher; verified on v22.22.0)
+- **Python** (v3.11 or higher; verified on Python 3.14.3 with `engine/.venv`)
+- **Git** (for repository indexing and Git commit workflows)
 
 ---
 
-## Step 1: Start the Backend Engine
+## Option 1: One-Command Desktop Launch (Recommended)
 
-The backend must be running before you start the frontend. It binds securely to `127.0.0.1:8000`.
-
-1. Open a new terminal and navigate to the project directory.
-2. Navigate to the `engine` directory:
-   ```bash
+1. **Install backend dependencies** (first time only):
+   ```powershell
    cd engine
-   ```
-3. Create and activate a Python virtual environment (if you haven't already):
-   ```bash
    python -m venv .venv
-   
-   # Activate on Windows:
-   .venv\Scripts\activate
-   
-   # Activate on macOS/Linux:
-   source .venv/bin/activate
+   .\.venv\Scripts\python.exe -m pip install -r requirements.txt
    ```
-4. Install the required dependencies:
-   ```bash
-   pip install -r requirements.txt
+
+2. **Configure environment** (first time only):
+   - Copy `.env.example` to `.env` in the repository root.
+   - Add your `NEMOTRON_API_KEY` inside `.env` (leave empty or set `INTELLEGO_MOCK_LLM=1` to test offline mock mode).
+
+3. **Install frontend dependencies** (first time only):
+   ```powershell
+   cd ..\app
+   npm install
    ```
-   *(Note: If `requirements.txt` is missing, run `pip install fastapi uvicorn httpx websockets`)*
-5. Configure your environment variables:
-   - Copy `.env.example` to a new file named `.env`
-   - Open `.env` and add your `NEMOTRON_API_KEY`
-6. Start the FastAPI server:
-   ```bash
-   uvicorn main:app --host 127.0.0.1 --port 8000
+
+4. **Launch Intellego (Electron + Auto-Spawned FastAPI Sidecar):**
+   ```powershell
+   npm --prefix app run dev
    ```
-   *(Leave this terminal window running)*
+   Electron automatically launches the Vite renderer, spawns `uvicorn main:app --host 127.0.0.1 --port <negotiated_port>` from `engine/.venv`, verifies `GET /health`, passes the loopback port via `preload.cjs` IPC, and terminates the sidecar cleanly on quit.
 
 ---
 
-## Step 2: Start the Frontend App
+## Option 2: Manual Two-Terminal Mode (Browser / Vite Debugging)
 
-Once the backend is running, you can launch the desktop application.
+If you want to run the backend manually on port `8000` while debugging in Vite:
 
-1. Open a **second** terminal window and navigate to the project directory.
-2. Navigate to the `app` directory:
-   ```bash
-   cd app
-   ```
-3. Install the Node dependencies:
-   ```bash
-   npm install
+1. **Terminal 1 — FastAPI Sidecar:**
+   ```powershell
+   cd engine
+   .\.venv\Scripts\python.exe -m uvicorn main:app --host 127.0.0.1 --port 8000
    ```
-4. Start the Electron desktop app:
-   ```bash
-   npm run dev
+2. **Terminal 2 — Vite Dev Server:**
+   ```powershell
+   cd app
+   npm run dev:vite
    ```
-   *(Depending on your package.json, this might also be `npm start`)*
+   *(If launching Electron while an external backend is already running on `8000`, set `INTELLEGO_SKIP_SPAWN=1`.)*
 
 ---
 
-## Troubleshooting
+## Running Automated Verification Suites
+
+```powershell
+# 1. Backend unit & integration tests (27 tests)
+.\engine\.venv\Scripts\python.exe .\engine\test_suite.py -v
+
+# 2. Frontend service unit tests (9 tests)
+npm --prefix app test
+
+# 3. Production Vite bundle build
+npm --prefix app run build
 
-- **404 / API Key Errors**: Ensure your `.env` file is properly created in the `engine/` directory and contains a valid NVIDIA Nemotron API key.
-- **Port Conflicts**: Ensure nothing else on your machine is running on port `8000` (Backend) or the Vite development port (usually `5173`).
-- **Connection Refused**: Double-check that your backend is actively running and bound to `127.0.0.1`. The frontend requires the backend to function.
+# 4. Full Playwright + Electron End-to-End (E2E) verification
+npm --prefix app run e2e
+```
```

### `Final Year Project Memory/Content/README.md`

```diff
diff --git a/Final Year Project Memory/Content/README.md b/Final Year Project Memory/Content/README.md
index bf471a6..c102714 100644
--- a/Final Year Project Memory/Content/README.md	
+++ b/Final Year Project Memory/Content/README.md	
@@ -30,7 +30,7 @@ No tool or agent may write to disk or mutate git state silently. Every change is
 ## 3. How to Help (Developer/Agent Guidelines)
 *   **Step-by-Step Implementation:** Adhere to the dependency-driven roadmap outlined in the documentation.
 *   **Edit Safety:** Ensure all file modification proposals go through the `edit/preview` → `edit/apply` endpoints.
-*   **Code Quality & Verification:** Write unit tests for all new functionalities using `pytest` (backend) and `vitest` (frontend).
+*   **Code Quality & Verification:** Run backend tests (`engine/.venv/Scripts/python.exe engine/test_suite.py -v`), frontend tests (`npm --prefix app test`), production build (`npm --prefix app run build`), and Electron E2E verification (`npm --prefix app run e2e`).
 
 ---
```

### `Final Year Project Memory/Content/STATUS.md`

```diff
diff --git a/Final Year Project Memory/Content/STATUS.md b/Final Year Project Memory/Content/STATUS.md
index a00bb47..6574fb6 100644
--- a/Final Year Project Memory/Content/STATUS.md	
+++ b/Final Year Project Memory/Content/STATUS.md	
@@ -1,54 +1,55 @@
 # Project Status — Intellego
 
 ## Current Snapshot
-*   **Active Phase:** V1 Implementation Complete — All 5 Phases Delivered and Verified.
-*   **State:** V1 Ready for Final Review.
+*   **Active Phase:** V1 Implementation 100% Spec-Compliant & E2E Verified.
+*   **State:** Ready for Final Year Project Review / Defense.
 *   **Key Environment Versions:**
-    *   Node.js: `v22.21.0`
+    *   Node.js: `v22.22.0`
     *   NPM: `10.8.2`
     *   Python: `3.14.3`
-    *   pip: `26.1.2`
-    *   Electron: `29.4.6`
-    *   Vite: `5.4.21`
+    *   Electron: `33.2.1`
+    *   Vite: `5.4.11`
+    *   Tree-sitter: `0.26.1` (`python`, `javascript`, `typescript`, `tsx`)
+    *   LangGraph: `1.2.22`
+    *   Watchdog: `7.1.0`
+    *   Playwright: `1.65.1`
 
 ---
 
-## Current Status Summary (All Phases Delivered)
-*   **Phase 1 (App Shell Scaffold & System A Tokens):** Complete. Implemented verbatim System A CSS custom properties, responsive Electron shell with React 18, sidebar navigation, top header, input wrapper, and mobile drawer.
-*   **Phase 2 (Chat Surface & Message Rendering):** Complete. Mode switching from welcome to chat, custom `MarkdownRenderer` with code blocks, user/assistant message bubbles, thinking dots-loader, streaming cursor, auto-growing bottom bar, and toast notifications.
-*   **Phase 3 (Agent Runtime Integration):** Complete. Live client connected to loopback `127.0.0.1:8000`, chunked streaming response parser, strict `ApiResponse` error normalization preventing raw exceptions, and inline retry handling.
-*   **Phase 4 (System B Document Surfaces — Diff Viewer & Graph Explorer):** Complete. Pure `.doc-surface` isolation with `--ink`, `--paper`, `--accent: #d4432c`, Courier New typography, 900 italic uppercase Georgia headers, zero border-radius, hard `6px 6px 0 var(--ink)` offset shadows; unified diff preview with multi-file queue management and explicit preview-id-gated acceptance (`POST /edit/apply`); live Semantic Knowledge Graph Explorer querying `GET /workspace/symbols` with interactive kind filtering and search.
-*   **Phase 5 (Workspace Open/Index, Git Status/Commit, Settings & Guardrail Verification):** Complete.
-    *   Native Electron directory picker via `dialog:openDirectory` IPC without direct Python execution.
-    *   `POST /workspace/open` connected with automatic `POST /workspace/index` triggering per Section 4 Repository Intelligence Engine contract.
-    *   `WorkspacePanel.jsx` with full state machine (`UNOPENED` → `OPENING` → `INDEXING` → `READY` → `ERROR`) and live symbol stats.
-    *   `GitPanel.jsx` querying `GET /git/status` and committing via `POST /git/commit`, with user button click acting as the required approval gate.
-    *   `SettingsModal.jsx` displaying read-only platform invariants and verifying that `NEMOTRON_API_KEY` is securely sourced from `.env` and never editable from the UI.
-    *   Sidebar navigation fully wired across all views: Workspace, Chat, Diff / Git, Graph, and Settings.
-    *   Automated test suites: 16 engine unit tests (`engine/test_suite.py`) and 6 frontend test suites (`app/test_services.js`), both 100% passing. Production Vite build passing (0 errors).
+## Current Status Summary (100% V1 Spec Coverage)
+*   **Electron Sidecar Supervisor (`app/electron/main.cjs`, `preload.cjs`):** Spawns `engine/.venv` Python `uvicorn` on `127.0.0.1` with dynamic loopback port negotiation, polls `/health`, renders a System A `"Engine failed to start"` banner with Retry recovery on failure, passes config/status via `contextBridge`, and terminates child process trees cleanly on quit (`taskkill /PID /T /F` on Windows).
+*   **Repository Intelligence Engine (`engine/scanner.py`, `engine/database.py`):** Uses real **Tree-sitter** CST/AST parsing across Python, JavaScript, TypeScript, and TSX; extracts classes, functions/methods/arrows, top-level variables, imports, exports, and real call/import `dependsOn` edges; persists SHA-256 `file_hashes` for incremental delta indexing; runs a debounced `watchdog` observer toggling `RE-INDEXING` with synchronous `.stop()` cleanup on `/workspace/close`.
+*   **Persistence & Versioning (`engine/database.py`):** Configured with `WAL` mode, `PRAGMA foreign_keys = ON`, `busy_timeout = 5000`, `schema_version` (`spec-v1.0.0`), `file_hashes`, and `project_memory`.
+*   **Context Engine (`engine/context_engine.py`):** Pure retrieval boundary pulling matched symbols, 1-hop `depends_on` neighbors, `project_memory`, and recent `git log` under a token budget, with immediate last-known-good fallback while `RE-INDEXING`.
+*   **LangGraph Agent Runtime (`engine/agent.py`):** Real LangGraph `StateGraph` (`Planner → Coder → Reviewer`, max 1 revision loop) supporting live NVIDIA Nemotron (`nvidia/nemotron-3.5-lightning-30b-a3b`) with exponential backoff + `chat_template_kwargs` fallback, as well as deterministic mock mode; emits typed WebSocket frames (`stage`, `token`, `previews`, `error`) strictly after Reviewer validation.
+*   **Tool Runtime & Safety Gates (`engine/tool_runtime.py`):** Enforces `realpath` + `commonpath` workspace containment, 1-hour-TTL unified diffs (`POST /edit/preview` → `POST /edit/apply`), and workspace-jailed read-only `search_workspace` / `read_file_slice` (`POST /tool/search`). Deleted `engine/demo_cli.py`.
+*   **Verification & Ledger:**
+    *   Backend suite (`engine/test_suite.py`): `27/27` passing.
+    *   Frontend unit suite (`app/test_services.js`): `9/9` passing.
+    *   Frontend production Vite build (`app/dist/`): clean (52 modules).
+    *   Playwright + Electron 33.2.1 E2E (`app/e2e_verify.mjs`): failure-path + full desktop workflow + zero orphan PIDs passing.
+    *   Live NVIDIA Nemotron smoke check: `Planner → Coder → Reviewer` approved and returned live answer.
+    *   Audit & Diff Ledger: `docs/LLM_COUNCIL_VERDICT.md` and `docs/V1_EDIT_AND_DIFF_LEDGER.md`.
 
 ---
 
 ## Hard Rules & Guardrails Audit (GEMINI.md §3 & §6)
-1. **Local-First, Loopback-Only (§3.1):** Engine bound strictly to `127.0.0.1:8000`. No external network exposure.
-2. **Renderer-Engine Decoupling (§3.2):** Renderer communicates strictly across HTTP JSON and WebSocket boundaries; never imports or executes Python directly.
-3. **Fixed V1 Stack (§3.3):** Electron + React/Vite + FastAPI + Tree-sitter + LangGraph + SQLite + NVIDIA Nemotron. No secondary stack layers introduced.
-4. **Secrets Isolation (§3.4):** `NEMOTRON_API_KEY` exists exclusively in `.env` sourced from `.env.example`. Never hardcoded, never logged, never editable from UI.
-5. **Gated Filesystem & Git Writes (§3.5):** All filesystem writes gated by `edit/preview` → `edit/apply` with unexpired preview IDs. Git commits require explicit user submit click.
-6. **Workspace Scope (§3.6):** All tool calls and index operations strictly scoped to the active workspace `rootPath`.
-7. **No Second LLM Provider (§6):** NVIDIA Nemotron Build API is the sole provider across all services and configuration screens.
-8. **No CLI Entry Point (§6):** Pure native desktop application interface.
-9. **Immutable ApiResponse Envelope (§6):** All endpoints strictly adhere to `{ success, message, data?, error? }`.
+1. **Local-First, Loopback-Only (§3.1):** Engine binds strictly to `127.0.0.1` on negotiated loopback port.
+2. **Renderer-Engine Decoupling (§3.2):** Renderer communicates solely via `contextBridge` IPC and `127.0.0.1` HTTP/WS.
+3. **Fixed V1 Stack (§3.3):** Electron + React/Vite + FastAPI + Tree-sitter + LangGraph + SQLite + NVIDIA Nemotron.
+4. **Secrets Isolation (§3.4):** `.env` untracked from Git index and listed in `.gitignore`; `.env.example` holds placeholder template only; UI Settings strictly read-only.
+5. **Gated Filesystem & Git Writes (§3.5):** Zero silent writes; all edits require valid unexpired `previewId` via `POST /edit/apply`, and Git commits require explicit user submission.
+6. **Workspace Scope (§3.6):** All path validation enforces `realpath` + `commonpath` containment inside active `rootPath`.
+7. **No Second LLM Provider (§6):** NVIDIA Nemotron Build API remains sole provider.
+8. **No CLI Entry Point (§6):** Legacy `engine/demo_cli.py` deleted.
+9. **Immutable ApiResponse Envelope (§6):** All endpoints preserve `{ success, message, data?, error? }` plus additive `specVersion: "spec-v1.0.0"`.
 
 ---
 
 ## Next Actions
-1.  **Final User Review:** Present completed V1 system architecture and verification to user.
-2.  **ACP Approval:** Wait for user instruction before running custom command `/acp`.
+1. Present final completion report, E2E results, and diff ledger to the user for Final Year Project defense.
 
 ---
 
 ## Blockers
 *   None.
-
-
```

### `Final Year Project Memory/Content/progress.md`

```diff
diff --git a/Final Year Project Memory/Content/progress.md b/Final Year Project Memory/Content/progress.md
index 2f0a4fa..dce6f31 100644
--- a/Final Year Project Memory/Content/progress.md	
+++ b/Final Year Project Memory/Content/progress.md	
@@ -136,3 +136,18 @@
         *   **Active Chat Deletion Safety:** Updated `handleDeleteChat` in `App.jsx` to reset `selectedChat` and active messages if the currently viewed chat is deleted.
         *   **Test Suite Expansion:** Expanded `engine/test_suite.py` to 16 tests (covering directory path rejection, TTL expiration, symbol filtering, clean git commits, and close cleanup; 16/16 passing) and `app/test_services.js` to 6 tests (covering preview ID validation, queue transitions, and pinned sorting; 6/6 passing).
 
+
+
+## 2026-11-16
+*   **LLM Council Planning Session (`docs/LLM_COUNCIL_VERDICT.md`):**
+    *   Ran full 5-advisor council (*Contrarian*, *First Principles Thinker*, *Expansionist*, *Outsider*, *Executor*), 5 anonymized peer reviews, and Chairman synthesis to resolve the remaining ~28% V1 gaps from the 72% MVP baseline without introducing regressions.
+*   **Security & Environment Hygiene:**
+    *   Removed `.env`, `engine/.intellego/`, and `engine/__pycache__/` from Git tracking (`git rm -r --cached`, preserving local `.env` on disk) and hardened `.gitignore` and `.env.example`.
+    *   Installed and verified `tree-sitter==0.26.1` (`python`, `javascript`, `typescript`), `langgraph==1.2.22`, `watchdog==7.1.0`, and `pytest==9.2.0` on Python 3.14.3; updated `engine/requirements.txt` and deleted `engine/demo_cli.py` (`GEMINI.md §6`).
+*   **Multi-Agent Swarm Execution (6 Proof-Gated Slices):**
+    *   **Slice 1 (Persistence & Guardrails):** Added SQLite `WAL` mode, `busy_timeout=5000`, `schema_version` (`spec-v1.0.0`), `file_hashes`, and `project_memory` tables in `engine/database.py`; added `specVersion: "spec-v1.0.0"` to `ApiResponse` envelopes and removed silent `.` auto-open fallback in `engine/main.py`.
+    *   **Slice 2 (Tree-sitter RIE & Incremental Watcher):** Rewrote `engine/scanner.py` with Tree-sitter CST/AST parsing across `.py`, `.js`, `.jsx`, `.ts`, `.tsx`, call/import `dependsOn` linking, SHA-256 incremental delta scanning, and debounced `WorkspaceWatcher` (`watchdog`) with synchronous `.stop()` teardown on `/workspace/close` and lifespan shutdown.
+    *   **Slice 3 (Context Engine & Jailed Search):** Built `engine/context_engine.py` assembling keyword-matched symbols, 1-hop dependency neighbors, `project_memory`, and recent `git log` under a token ceiling with in-memory `last_known_good` fallback during `RE-INDEXING`; added workspace-jailed `search_workspace` and `read_file_slice` in `engine/tool_runtime.py` and `POST /tool/search`, `POST /session/clear`, `GET/POST /memory` in `engine/main.py`.
+    *   **Slice 4 (LangGraph Multi-Agent Runtime & Typed WS Framing):** Replaced single-prompt streaming in `engine/agent.py` with a LangGraph `StateGraph` (`Planner → Coder → Reviewer`, max 1 revision, containment/secret review, exponential backoff, parity mock mode); emitted typed WebSocket frames (`stage`, `token`, `previews`, `error`) handled cleanly in `app/src/services/agentRuntime.js` and wired `sessionId` + `/session/history` hydration in `App.jsx` and `ChatMode.jsx`.
+    *   **Slice 5 (Electron Sidecar Supervisor & Dynamic Port IPC):** Added sidecar spawning, loopback port probing, `/health` polling, `"Engine failed to start"` recovery UI, and Windows `taskkill /PID /T /F` teardown in `app/electron/main.cjs` + `preload.cjs`; switched frontend services and `SettingsModal.jsx` to dynamic IPC URL resolution; cleaned `DiffViewer.jsx` initial state when an active workspace is open.
+    *   **Slice 6 (Full Verification & Ledger):** Expanded `engine/test_suite.py` (27/27 pass) and `app/test_services.js` (9/9 pass), built `app/dist/` cleanly, executed real Playwright + Electron 33.2.1 E2E suite (`app/e2e_verify.mjs`) covering sidecar failure/recovery, workspace open/index, System B GraphExplorer, WS 3-stage LangGraph chat, System B DiffViewer gated apply, GitPanel commit verified in `git log`, and zero orphan `uvicorn` PIDs; verified live NVIDIA Nemotron API smoke test; created root `FUTURE_FEATURES.md`, `PROGRESS.md`, updated `README.md` & `HOW_TO_RUN.md`, recorded all edits/diffs in `docs/V1_EDIT_AND_DIFF_LEDGER.md`, and refreshed `graphify-out/`.
```

### `Final Year Project Memory/Content/decisions.md`

```diff
diff --git a/Final Year Project Memory/Content/decisions.md b/Final Year Project Memory/Content/decisions.md
index 59a7a64..2cc2a7f 100644
--- a/Final Year Project Memory/Content/decisions.md	
+++ b/Final Year Project Memory/Content/decisions.md	
@@ -41,3 +41,36 @@ This document acts as a persistent record of decisions made during the architect
 *   **Rationale:** Resolves missing preview endpoint for frontend Tool Runtime client; prevents SQLite `IntegrityError` UNIQUE and FOREIGN KEY constraint failures during multi-import and method AST rescans.
 *   **Date:** 2026-09-17
 *   **Revisit Date:** Permanent contract.
+
+
+---
+
+## 6. Read-Only Search Tool & No Unapproved Shell Execution
+*   **Decision:** Implement workspace-jailed read-only `search_workspace` (`POST /tool/search`) and `read_file_slice` in `engine/tool_runtime.py` while deferring arbitrary mutating Terminal execution until a dedicated command-approval endpoint exists.
+*   **Rationale:** `SPEC.md §8` defines zero command-approval endpoints; shipping arbitrary shell execution without a human approval gate would violate `GEMINI.md §3.5` ("no silent writes or git mutations without preview and approval").
+*   **Date:** 2026-11-16
+*   **Revisit Date:** V2 (when an explicit Terminal command approval protocol is added to `SPEC.md`).
+
+---
+
+## 7. SQLite WAL Mode, SHA-256 Incremental Indexing & Synchronous Watcher Teardown
+*   **Decision:** Configure SQLite with `PRAGMA journal_mode=WAL`, `PRAGMA busy_timeout=5000`, `file_hashes` delta persistence, and debounced `watchdog` observer stopped synchronously on `/workspace/close` and app shutdown.
+*   **Rationale:** Prevents `database is locked` errors, self-triggering `.intellego/` re-index loops, and leaked Windows `ReadDirectoryChangesW` directory handles.
+*   **Date:** 2026-11-16
+*   **Revisit Date:** Permanent V1 reliability invariant.
+
+---
+
+## 8. Typed WebSocket Framing & Post-Reviewer Streaming
+*   **Decision:** Emit typed WebSocket JSON frames (`stage`, `token`, `previews`, `error`) from `WS /chat/stream` and stream final response tokens only after LangGraph's `Reviewer` node approves the draft (with `max_revisions=1`).
+*   **Rationale:** Prevents unreviewed `Coder` drafts (or raw JSON frames) from leaking into the Chat Panel while still giving real-time `Planner → Coder → Reviewer` stage visibility.
+*   **Date:** 2026-11-16
+*   **Revisit Date:** Re-evaluate in V2 when richer multi-agent intermediate traces are added to the UI.
+
+---
+
+## 9. Dynamic Loopback Port IPC with Vite-Dev Fallback & Windows Tree-Kill
+*   **Decision:** Electron `main.cjs` resolves a free loopback port on `127.0.0.1`, spawns `uvicorn` from `engine/.venv` with `cwd=engine`, exposes URL/status via `preload.cjs` IPC (`getEngineConfig`, `onEngineStatus`), falls back to `127.0.0.1:8000` outside Electron, and uses `taskkill /PID <pid> /T /F` on Windows quit.
+*   **Rationale:** Prevents static port collisions, `ModuleNotFoundError` from bare Python imports in `engine/main.py`, and orphaned Windows Python processes locking `.intellego/workspace.db`.
+*   **Date:** 2026-11-16
+*   **Revisit Date:** Permanent V1 desktop supervision contract.
```

### `engine/demo_cli.py`

```diff
diff --git a/engine/demo_cli.py b/engine/demo_cli.py
deleted file mode 100644
index 3578dde..0000000
--- a/engine/demo_cli.py
+++ /dev/null
@@ -1,182 +0,0 @@
-import os
-import sys
-import time
-import subprocess
-import httpx
-import json
-
-API_URL = "http://127.0.0.1:8000"
-
-def start_backend():
-    """Start uvicorn sidecar backend if it's not already running."""
-    try:
-        # Check if already running
-        with httpx.Client(timeout=1.0) as client:
-            resp = client.get(f"{API_URL}/health")
-            if resp.status_code == 200:
-                print("Connected to running Intellego Backend Engine.")
-                return None
-    except Exception:
-        pass
-
-    print("Starting Intellego Backend Engine uvicorn sidecar...")
-    # Spawn uvicorn process
-    python_exe = os.path.join(".venv", "Scripts", "python.exe")
-    if not os.path.exists(python_exe):
-        python_exe = "python" # fallback
-        
-    process = subprocess.Popen(
-        [python_exe, "-m", "uvicorn", "main:app", "--port", "8000", "--host", "127.0.0.1", "--log-level", "warning"],
-        stdout=subprocess.DEVNULL,
-        stderr=subprocess.DEVNULL
-    )
-    
-    # Wait for startup
-    retries = 10
-    for i in range(retries):
-        time.sleep(0.5)
-        try:
-            with httpx.Client(timeout=0.5) as client:
-                if client.get(f"{API_URL}/health").status_code == 200:
-                    print("Backend Engine successfully started and connected.")
-                    return process
-        except Exception:
-            pass
-            
-    print("Error: Could not start backend engine sidecar.")
-    if process:
-        process.terminate()
-    sys.exit(1)
-
-def print_diff(diff_text: str):
-    """Print diff with red/green colors in console."""
-    for line in diff_text.splitlines():
-        if line.startswith("+") and not line.startswith("+++"):
-            print(f"\033[92m{line}\033[0m") # Green
-        elif line.startswith("-") and not line.startswith("---"):
-            print(f"\033[91m{line}\033[0m") # Red
-        elif line.startswith("@@"):
-            print(f"\033[36m{line}\033[0m") # Cyan
-        else:
-            print(line)
-
-def run_cli():
-    backend_process = start_backend()
-    
-    try:
-        client = httpx.Client(timeout=60.0)
-        
-        # 1. Open Workspace
-        default_path = os.path.abspath(os.path.join(os.getcwd(), ".."))
-        print(f"\nDefault path: {default_path}")
-        ws_path = input("Enter workspace folder path to open [Press Enter for default]: ").strip()
-        if not ws_path:
-            ws_path = default_path
-            
-        print(f"Opening workspace: {ws_path}...")
-        resp = client.post(f"{API_URL}/workspace/open", json={"path": ws_path})
-        res_json = resp.json()
-        
-        if not res_json.get("success"):
-            print(f"Error opening workspace: {res_json.get('error', {}).get('detail', 'Unknown error')}")
-            return
-            
-        data = res_json["data"]
-        session_id = data["sessionId"]
-        print(f"Workspace opened. Session ID: {session_id}")
-        
-        # 2. Index Workspace
-        print("Indexing workspace files (Building Semantic Knowledge Graph)...")
-        resp = client.post(f"{API_URL}/workspace/index")
-        idx_json = resp.json()
-        if idx_json.get("success"):
-            print(f"Indexing completed! Registered {idx_json['data'].get('symbolCount', 0)} symbols.")
-        else:
-            print(f"Warning: Indexing failed. {idx_json.get('error', {}).get('detail')}")
-
-        # 3. Chat Loop
-        print("\n=== Intellego AI Engineer CLI Terminal ===")
-        print("Type '/exit' to quit, '/git' to check git status, or '/acp' to auto-commit and push.")
-        print("Ask any question or command (e.g. 'create helper.py to greet users')\n")
-        
-        while True:
-            try:
-                user_msg = input("\033[1mYou > \033[0m").strip()
-                if not user_msg:
-                    continue
-                if user_msg.lower() == "/exit":
-                    break
-                    
-                if user_msg.lower() == "/git":
-                    # Check git status
-                    git_resp = client.get(f"{API_URL}/git/status").json()
-                    if git_resp.get("success"):
-                        changes = git_resp["data"].get("changes", [])
-                        if not changes:
-                            print("Git status: No changes detected (clean working tree).")
-                        else:
-                            print("Git Changes:")
-                            for c in changes:
-                                print(f"  [{c['state']}] {c['file']}")
-                    else:
-                        print("Failed to get git status.")
-                    continue
-                    
-                # Standard Chat call
-                print("\033[1mAssistant > \033[0m", end="", flush=True)
-                
-                # Streaming call
-                previews = []
-                assistant_response = ""
-                
-                with client.stream("POST", f"{API_URL}/chat/stream", json={"message": user_msg, "sessionId": session_id}) as r:
-                    for chunk in r.iter_text():
-                        if "__INTELLEGO_PREVIEW_JSON__:" in chunk:
-                            parts = chunk.split("__INTELLEGO_PREVIEW_JSON__:")
-                            # Print text before delimiter
-                            print(parts[0], end="", flush=True)
-                            assistant_response += parts[0]
-                            # Parse JSON previews
-                            try:
-                                previews = json.loads(parts[1])
-                            except Exception as e:
-                                print(f"\n[Error parsing preview JSON: {e}]")
-                        else:
-                            print(chunk, end="", flush=True)
-                            assistant_response += chunk
-                print("\n")
-                
-                # Process Previews if generated
-                if previews:
-                    for preview in previews:
-                        print("=" * 60)
-                        print(f"PROPOSED EDIT PREVIEW: {preview['filePath']} ({preview['operation']})")
-                        print("=" * 60)
-                        print_diff(preview["diff"])
-                        print("=" * 60)
-                        
-                        ans = input(f"Apply these changes to {preview['filePath']}? (y/n): ").strip().lower()
-                        if ans == "y":
-                            app_resp = client.post(f"{API_URL}/edit/apply", json={"previewId": preview["id"]})
-                            app_json = app_resp.json()
-                            if app_json.get("success"):
-                                print(f"\033[92mSuccess: {app_json.get('message')}\033[0m\n")
-                            else:
-                                print(f"\033[91mError: {app_json.get('error', {}).get('detail', 'Failed to apply')}\033[0m\n")
-                        else:
-                            print("Changes discarded.\n")
-                            
-            except KeyboardInterrupt:
-                print("\nType '/exit' to close session.")
-                
-    finally:
-        if backend_process:
-            print("Stopping backend engine server...")
-            backend_process.terminate()
-            backend_process.wait()
-            print("Backend server stopped.")
-
-if __name__ == "__main__":
-    # OS colors support on Windows
-    os.system("")
-    run_cli()
```

