# Intellego Backend Subsystem Audit Report

**Audit Date:** 2026-10-31  
**Auditor:** Teamwork Explorer (`teamwork_explorer_survey_2`)  
**Target Directory:** `engine/` & Backend Configurations  
**Reference Specifications:** `docs/SPEC.md`, `docs/IMPLEMENTATION.md`, `docs/PRD.md`, `GEMINI.md`  

---

## 1. Executive Summary

A comprehensive, read-only architectural and code-level audit was conducted on Intellego's backend engine (`engine/`) and its related configurations. 

### Key Findings
1. **Core API & Communication Flow is Operational:** The FastAPI backend is functional and actively running under Python 3.14 (`.venv`). It implements the unified `ApiResponse<T>` envelope (`main.py:44-53`) and provides 15 endpoints covering workspace management, AST/symbol queries, HTTP & WebSocket chat streaming, edit diff preview/apply, and git status/commit. The test suite (`test_suite.py`) executes **16 integration tests with 100% pass rate** (`Ran 16 tests in 10.502s - OK`).
2. **Major Architectural Divergence #1 — Tree-sitter is Missing:** SPEC.md (§1, §4, §9) and GEMINI.md (§3.3, §4, §7) explicitly require Tree-sitter for multi-language AST parsing and symbol extraction. The actual implementation in `scanner.py` uses Python's standard `ast` library for Python files, raw regular expressions (`re.compile`) for JS/TS/JSX/TSX, and a generic single-node fallback for other files. `tree-sitter` is neither in `requirements.txt` nor installed.
3. **Major Architectural Divergence #2 — LangGraph Chain is Missing:** SPEC.md (§1, §6) and GEMINI.md (§3.3, §4) specify a LangGraph-orchestrated `Planner -> Coder -> Reviewer` multi-agent chain. The actual implementation (`agent.py:50-65`) uses a single prompt stating *"You are Intellego's Agent Runtime (Planner -> Coder -> Reviewer)..."* sent directly to the NVIDIA Nemotron Build API via HTTP streaming. There is no LangGraph state graph, multi-node orchestration, or separate agent execution.
4. **Context Engine is Not Implemented:** SPEC.md (§5) and IMPLEMENTATION.md (Phase 4) specify a Context Engine retrieving minimal relevant slices from the Semantic Knowledge Graph, Project Memory, and git history. The actual implementation in `main.py:207-216, 281-290` simply executes an `os.walk` to list all file names in the workspace and feeds the file path list as plain text into the system prompt. It never queries the SQLite `symbols` table for AST relationships or context assembly.
5. **Tool Runtime Diff-Before-Apply Discipline is Strictly Maintained:** GEMINI.md (§3.5, §6) and SPEC.md (§7, §8, §10) requirements for preview-before-apply (`POST /edit/preview` -> `POST /edit/apply`), unified diff generation, 1-hour expiration TTL, path traversal blocking outside workspace root, and mandatory approval are fully implemented and verified in `tool_runtime.py`.
6. **Sidecar Process Lifecycle is Unmanaged by Electron:** SPEC.md (§1) and IMPLEMENTATION.md (Phase 1) require Electron's main process to spawn, monitor, and negotiate ports with the FastAPI sidecar on startup. Currently, `app/electron/main.cjs` has no sidecar spawning code; the user must manually launch uvicorn in a separate terminal per `HOW_TO_RUN.md`.
7. **Guardrail Violation — CLI Entry Point Exists:** GEMINI.md (§6) declares: *"Never add a CLI entry point — this project deliberately moved away from a terminal-based interaction model"*. However, `engine/demo_cli.py` (183 lines) implements an interactive terminal CLI for running queries, diffs, and git commits.

---

## 2. Subsystem Implementation Status Matrix

| Subsystem | Specified in Docs | Current Implementation | Status | Key Evidence |
|---|---|---|---|---|
| **FastAPI Server & Core API** | FastAPI, loopback `127.0.0.1`, `ApiResponse<T>` envelope | FastAPI app, CORS middleware, `get_envelope` wrapper, 15 REST/WS endpoints | **BUILT** (Partial on loopback hard-binding) | `main.py:15-58` |
| **Electron Sidecar Lifecycle** | Electron spawns/monitors sidecar, port negotiation via IPC | None in Electron `main.cjs`; manual uvicorn startup | **MISSING** | `app/electron/main.cjs`, `HOW_TO_RUN.md:43` |
| **Repository Intelligence Engine (RIE)** | Tree-sitter AST parser, multi-language symbols & dependency graph, incremental file-watcher | Python `ast` module (Python), regex (JS/TS), naive name matching; no file watcher | **PARTIAL** (No Tree-sitter, no incremental watcher) | `scanner.py:12-272` |
| **Context Engine** | Minimal graph slices, Project Memory retrieval, git history assembly, degraded fallback | `os.walk` file list injected into system prompt; no graph or memory queries | **MISSING** | `main.py:207-216, 281-290` |
| **Agent Runtime** | LangGraph orchestration, Planner -> Coder -> Reviewer chain | Single-stage prompt sent directly to NVIDIA Nemotron Build API | **PARTIAL** (No LangGraph, single prompt) | `agent.py:41-174` |
| **NVIDIA Nemotron Client** | Build API (`integrate.api.nvidia.com`), streaming, backoff/retry | `httpx.AsyncClient` streaming, token parser, mock demo mode, single 400 retry | **BUILT** | `agent.py:100-174` |
| **Tool Runtime (Filesystem/Edit)** | `edit/preview` -> `edit/apply`, unified diff, 1h TTL, path scoping | `difflib.unified_diff`, in-memory preview cache, strict path traversal validation | **BUILT** | `tool_runtime.py:10-145` |
| **Tool Runtime (Git)** | Git status, commit, diff, branch operations | `git status --porcelain` and `git commit` via `subprocess.run` in `main.py` | **BUILT** (Limited to status/commit) | `main.py:405-458` |
| **Tool Runtime (Terminal & Search)** | Terminal execution tool, ripgrep / search tool | Neither tool implemented in `tool_runtime.py` | **MISSING** | `tool_runtime.py` |
| **Database & Persistence** | SQLite per-workspace, schema migrations, versioning, memory | SQLite DB at `.intellego/workspace.db`; tables: `workspaces`, `sessions`, `messages`, `symbols` | **PARTIAL** (No memory table, no migrations) | `database.py:15-62` |
| **Environment & Config** | `NEMOTRON_API_KEY` in `.env`, settings loader, dynamic config | Root `.env` / `.env.example`, `GET/POST /config` endpoints, dynamic overrides | **BUILT** | `main.py:474-504`, `agent.py:5-11` |

---

## 3. Deep-Dive Subsystem Evaluations

### 3.1 FastAPI Server Setup & Core API Envelope
- **Status:** **BUILT** (with minor hardening gaps)
- **Files:** `engine/main.py:1-58`
- **Specification Compliance:**
  - `ApiResponse<T>` Envelope (SPEC.md §8):
    ```json
    { "success": true, "message": "...", "data": { ... }, "error": { "code": "...", "detail": "..." } }
    ```
    Fully implemented via `get_envelope()` helper at `main.py:44-53`. All 15 endpoints return this exact envelope shape.
  - CORS Middleware: Configured at `main.py:18-24` allowing `allow_origins=["*"]`, credentials, all methods, and headers for development.
  - Endpoints Implemented:
    1. `GET /health` (`main.py:55`) — health check, returns engine alive status.
    2. `POST /workspace/open` (`main.py:59`) — validates directory, inits SQLite DB at `<root>/.intellego/workspace.db`, sets workspace state to READY.
    3. `GET /workspace/status` (`main.py:114`) — returns state machine status (`UNOPENED`, `READY`, `INDEXING`, etc.).
    4. `POST /workspace/index` (`main.py:131`) — triggers full workspace scan, writes symbols to DB.
    5. `POST /workspace/close` (`main.py:506`) — clears pending previews, sets state to `CLOSED`.
    6. `GET /workspace/symbols` (`main.py:460`) — queries symbols by `kind` and `query` filter.
    7. `WS /chat/stream` (`main.py:184`) — bidirectional WebSocket chat streaming.
    8. `POST /chat/stream` (`main.py:255`) — HTTP chunked streaming fallback.
    9. `GET /session/history` (`main.py:323`) — retrieves persisted chat messages for a session.
    10. `POST /edit/preview` (`main.py:355`) — generates diff preview with UUID without writing.
    11. `POST /edit/apply` (`main.py:377`) — validates preview ID, applies changes to disk.
    12. `GET /git/status` (`main.py:396`) — porcelain git status parser.
    13. `POST /git/commit` (`main.py:430`) — stages all changes (`git add .`) and commits.
    14. `GET /config` (`main.py:474`) — returns current model, API base, and key presence.
    15. `POST /config` (`main.py:489`) — hot updates model, API base, and API key.
- **Deficiencies & Gaps:**
  - Loopback Binding: `uvicorn` is configured in docs and CLI to bind to `127.0.0.1:8000`, but `main.py` lacks a programmatic entrypoint (`if __name__ == "__main__": uvicorn.run(...)`) with hard-coded host restriction.
  - Server Lifecycle: No lifespan event handler (`@asynccontextmanager`) for clean database connection pooling or shutdown cleanup.

---

### 3.2 Repository Intelligence Engine (RIE)
- **Status:** **PARTIAL**
- **Files:** `engine/scanner.py:1-273`, `engine/database.py:147-202`, `engine/main.py:131-164`
- **Detailed Findings:**
  - **Absence of Tree-sitter:**
    SPEC.md §1 & §4, and GEMINI.md §3.3 state that Tree-sitter is the fixed AST parser for V1. However:
    - Python parsing uses `ast.NodeVisitor` in `scanner.py:12-89`. It captures class definitions (`visit_ClassDef`), function definitions (`visit_FunctionDef`, `visit_AsyncFunctionDef`), variables (`visit_Assign`, `visit_AnnAssign`), and imports (`visit_Import`, `visit_ImportFrom`).
    - JS/TS parsing uses regular expressions in `scanner.py:117-186`. It searches for `\bclass\s+([A-Za-z0-9_$]+)`, `\bfunction\s+([A-Za-z0-9_$]+)\s*\(`, arrow functions `\b(?:const|let|var)\s+([A-Za-z0-9_$]+)\s*=\s*(?:\([^)]*\)|[A-Za-z0-9_$]+)\s*=>`, and imports `\bimport\s+[^;]+?\s+from\s+[\'"]([^\'"]+)[\'"]`.
    - Other file formats are handled as generic file export nodes (`scan_generic_file:188-196`).
  - **Symbol Identification & Format:**
    Symbols adhere to the `SymbolNode` interface from SPEC.md §9 (`id`, `filePath`, `kind`, `name`, `dependsOn`).
  - **Dependency Resolution:**
    In `scanner.py:252-271`, dependency resolution is purely string matching on imported symbol base names (`imported_name in defined_symbols`). It does not track call-graph edges, inheritance hierarchies, or cross-file module resolution.
  - **Incremental Re-indexing & File Watcher:**
    `watchdog` or OS file-event hooks are completely absent.
    In `database.py:155`, every save operation performs:
    `cursor.execute("DELETE FROM symbols WHERE workspace_id = ?", (workspace_id,))`
    This wipes the entire table and repopulates it from scratch on every index call. This directly violates GEMINI.md Section 6 (*"Never rebuild the Semantic Knowledge Graph from scratch on a routine file change — incremental re-indexing only"*).

---

### 3.3 Context Engine
- **Status:** **MISSING** (Ad-hoc file listing stub only)
- **Files:** `engine/main.py:207-216, 281-290`, `engine/agent.py:47-53`
- **Detailed Findings:**
  - SPEC.md §5 and IMPLEMENTATION.md Phase 4 define the Context Engine as a distinct retrieval-and-ranking boundary that queries the Semantic Knowledge Graph, Project Memory, and git history to supply minimal necessary context.
  - In `main.py`:
    ```python
    workspace_files = []
    if root_path and os.path.exists(root_path):
        for root, dirs, files in os.walk(root_path):
            dirs[:] = [d for d in dirs if d not in {".git", "node_modules", ".venv", "venv", ".intellego", "dist"}]
            for f in files:
                full_f = os.path.join(root, f)
                rel_f = os.path.relpath(full_f, root_path).replace("\\", "/")
                if not rel_f.startswith("."):
                    workspace_files.append(rel_f)
    ```
    This simple file path list is passed directly to `agent.call_nemotron_stream(messages, workspace_files)`.
  - The SQLite `symbols` table is **never queried** during chat interaction.
  - Relevant symbol slices, type definitions, call chains, and project conventions are never extracted or passed to the model.
  - No fallback mechanism exists to serve "last-known-good context" if the graph is currently re-indexing.

---

### 3.4 Agent Runtime & LLM Integration
- **Status:** **PARTIAL**
- **Files:** `engine/agent.py:1-174`, `engine/main.py:184-321`
- **Detailed Findings:**
  - **LangGraph Absence:**
    `langgraph` is not installed or imported anywhere in the repository.
    The `Planner -> Coder -> Reviewer` multi-agent pipeline is collapsed into a single static prompt at `agent.py:50-63`:
    ```python
    system_prompt = (
        "You are Intellego's Agent Runtime (Planner -> Coder -> Reviewer), a local-first AI software engineer.\n"
        "You have access to the user's workspace files. Below is the list of files in the workspace:\n"
        f"{file_list_str}\n\n"
        "Rules:\n"
        "1. If you need to write or edit a file, you MUST output the complete proposed content inside a `<proposed_change>` block.\n"
        "..."
    )
    ```
  - **NVIDIA Nemotron Build API Client:**
    - Uses `httpx.AsyncClient` with streaming to `https://integrate.api.nvidia.com/v1/chat/completions`.
    - Handles SSE chunks (`data: {...}`) and parses delta content (`agent.py:130-144, 157-171`).
    - Model configured: `nvidia/nemotron-3.5-lightning-30b-a3b` by default (overridable via `NEMOTRON_MODEL`).
    - Correctly handles the known NVIDIA API quirk with `chat_template_kwargs: {"thinking": False}` (retrying on HTTP 400 without kwargs at `agent.py:120-145`).
  - **Streaming Dual-Protocol:**
    - WebSocket endpoint: `WS /chat/stream` (`main.py:184-253`) supports streaming token by token, saving the conversation turns to SQLite.
    - HTTP endpoint: `POST /chat/stream` (`main.py:255-321`) provides chunked transfer streaming.
  - **Edit Proposal Parsing:**
    - Identifies `<proposed_change file="...">` blocks (`agent.py:13-31`).
    - Strips code blocks from the user-facing message, replacing with user-friendly placeholder (`agent.py:33-39`).
    - Automatically creates edit previews and transmits them via `__INTELLEGO_PREVIEW_JSON__` delimiter at the end of the stream.
  - **Mock Demo Mode:**
    - If `NEMOTRON_API_KEY` is not found, `agent.py:67-97` generates realistic mock responses and generates sample preview edits for demo testing.

---

### 3.5 Tool Runtime (Permission Layer & Safe Execution)
- **Status:** **BUILT** (Edit tools & Git) / **MISSING** (Terminal & Search tools)
- **Files:** `engine/tool_runtime.py:1-155`, `engine/main.py:355-458`
- **Detailed Findings:**
  - **Diff-Before-Apply Enforcement:**
    - `POST /edit/preview`: Receives `filePath`, `proposedContent`, `operation`.
    - Validates path using `validate_workspace_path` (`tool_runtime.py:10-44`).
    - Generates unified diff with `difflib.unified_diff` (`tool_runtime.py:46-58`).
    - Stores preview in `pending_previews` with UUID, 1-hour expiration timestamp (`expires_at`), and `requiresApproval: True`.
    - Returns `EditPreview` object. **Zero filesystem modifications occur at this step.**
  - **Gated Apply (`POST /edit/apply`):**
    - Requires valid `previewId`.
    - Rejects expired previews (`tool_runtime.py:113-115`).
    - Rejects already-consumed or nonexistent preview IDs.
    - Writes proposed content or deletes file, then deletes preview from cache.
  - **Workspace Path Boundary Scoping:**
    - Strict path normalization and drive check (`tool_runtime.py:21-39`).
    - Uses `os.path.commonpath([abs_root, abs_target])` to detect and reject `../` traversal.
    - Rejects attempts to edit directory paths (`tool_runtime.py:41-42`).
  - **Git Operations:**
    - `GET /git/status`: Executes `git status --porcelain` via subprocess, parses state codes (`M`, `A`, `??`, etc.).
    - `POST /git/commit`: Staged commit via `git add .` and `git commit -m`. Returns structured errors (`NOT_A_GIT_REPO`, `NOTHING_TO_COMMIT`, `GIT_ADD_FAILED`).
  - **Missing Tools:**
    - SPEC.md §7 lists 4 tools: Filesystem, Terminal, Git, Search.
    - Terminal execution tool: **MISSING**.
    - Search tool (code search / grep): **MISSING**.

---

### 3.6 Database & Persistence Layer
- **Status:** **PARTIAL**
- **Files:** `engine/database.py:1-203`
- **Detailed Findings:**
  - **Active SQLite Tables:**
    1. `workspaces` (`id`, `root_path`, `state`, `last_indexed_at`).
    2. `sessions` (`id`, `workspace_id`, `created_at`, FK -> `workspaces.id` CASCADE).
    3. `messages` (`id`, `session_id`, `role`, `content`, `file_references`, `created_at`, FK -> `sessions.id` CASCADE).
    4. `symbols` (`id`, `workspace_id`, `file_path`, `kind`, `name`, `depends_on`, FK -> `workspaces.id` CASCADE).
  - **Connection Handling:**
    - Dedicated connection with `sqlite3.Row` factory.
    - Foreign keys enforced via `PRAGMA foreign_keys = ON` (`database.py:69`).
  - **Missing Persistence Elements:**
    - **Project Memory Table:** SPEC.md §1 & §5 and IMPLEMENTATION.md Phase 5 require persistent storage of project conventions, decisions, and preferred libraries. There is no schema or table for Project Memory.
    - **Schema Migrations / Versioning:** SPEC.md §11 requires every SQLite schema to declare a spec version (`spec-v1.0.0`) to handle upgrades. Currently, only unversioned `CREATE TABLE IF NOT EXISTS` is used.

---

### 3.7 Environment, Configuration & Dependencies
- **Status:** **PARTIAL**
- **Files:** `engine/requirements.txt`, `.env`, `.env.example`, `engine/main.py:474-504`
- **Detailed Findings:**
  - **Environment Variables:**
    - `agent.py:9` accommodates both `NEMOTRON_API_KEY` and `NVIDIA_API_KEY`.
    - `.env.example` in root specifies `NVIDIA_API_KEY = YOUR_API_KEY`.
    - `engine/.env` does not exist, but `find_dotenv()` discovers root `.env`.
  - **Runtime Config API:**
    - `GET /config` returns current active model and API configuration.
    - `POST /config` allows changing model name, API URL, or API key without restarting the engine.
  - **Dependency Audit:**
    - Current `engine/requirements.txt`:
      ```text
      fastapi>=0.110.0
      uvicorn>=0.28.0
      pydantic>=2.6.0
      httpx>=0.27.0
      python-dotenv>=1.0.1
      openai>=1.12.0
      ```
    - Critical omissions in `requirements.txt`:
      - `websockets` (installed in `.venv` but absent from `requirements.txt`).
      - `tree-sitter` (missing from both).
      - `langgraph` (missing from both).
      - `pytest` (missing from both).
      - `openai` is included in `requirements.txt` but never imported in `engine/` (only in root `env_checker.py`).

---

## 4. Test Suite Execution & Coverage Analysis

The backend contains a test suite in `engine/test_suite.py` using `unittest` and Starlette's `TestClient`.

### Test Execution Results
Running `engine/.venv/Scripts/python.exe engine/test_suite.py` produced:
```text
c:\pnav\projects\4 - 1 Project Batch 16\engine\test_suite.py:7: StarletteDeprecationWarning: Using `httpx` with `starlette.testclient` is deprecated; install `httpx2` instead.
  from starlette.testclient import TestClient
................
----------------------------------------------------------------------
Ran 16 tests in 10.502s

OK
```

### Coverage by Feature Area
1. `test_01_health_check`: Verifies `GET /health` returns `200` and `status: ok`.
2. `test_02_workspace_open_validation`: Verifies rejection of empty paths, nonexistent paths, and non-directory files with structured error codes.
3. `test_03_workspace_open_and_status`: Verifies workspace open lifecycle (`OPENING` -> `READY`) and persistence of workspace state.
4. `test_04_workspace_indexing_and_symbols`: Verifies AST extraction, symbol count, and retrieval via `GET /workspace/symbols`.
5. `test_05_edit_preview_and_apply`: Verifies complete preview-before-apply flow, diff inspection, disk modification only after apply, and rejection of re-applying consumed previews.
6. `test_06_path_traversal_rejection`: Verifies blocking of `../../secret.txt` outside workspace root.
7. `test_07_http_chat_stream`: Verifies chunked transfer streaming over HTTP.
8. `test_08_websocket_chat_stream`: Verifies bidirectional WebSocket message exchange.
9. `test_09_session_history`: Verifies database persistence of user and assistant messages in session history.
10. `test_10_git_status_and_commit`: Verifies git status tracking and commits via subprocess.
11. `test_11_config_endpoints`: Verifies runtime configuration query and update.
12. `test_12_directory_path_preview_rejection`: Verifies that directories cannot be edited.
13. `test_13_preview_expiration`: Verifies that expired previews cannot be applied (`PREVIEW_EXPIRED`).
14. `test_14_symbols_query_and_kind_filter`: Verifies symbol filtering by `kind` and substring query.
15. `test_15_git_commit_clean_tree`: Verifies clean git working tree returns `NOTHING_TO_COMMIT`.
16. `test_16_workspace_close_clears_previews`: Verifies that closing a workspace invalidates all pending edit previews.

---

## 5. Architectural Deviations & Guardrail Violations

| Issue | Specification | Actual State | Severity |
|---|---|---|---|
| **No Tree-sitter** | SPEC.md §1, GEMINI.md §3.3: Fixed stack requirement | Python `ast` + Regex in `scanner.py` | **High** (Architectural deviation) |
| **No LangGraph Multi-Agent** | SPEC.md §6, GEMINI.md §4: Planner -> Coder -> Reviewer chain | Single-stage prompt directly to Nemotron API in `agent.py` | **High** (Architectural deviation) |
| **No Context Engine** | SPEC.md §5, IMPLEMENTATION.md Phase 4: Retrieval of minimal graph/memory slices | Plain `os.walk` file name listing injected into prompt | **High** (Functional omission) |
| **Sidecar Not Spawned by Electron** | SPEC.md §1, IMPLEMENTATION.md Phase 1: Electron spawns & monitors FastAPI child process | Electron `main.cjs` has no sidecar manager; manual terminal run | **Medium** (Integration gap) |
| **Wiping Knowledge Graph on Rescan** | GEMINI.md §6: *"Never rebuild the Semantic Knowledge Graph from scratch on a routine file change"* | `DELETE FROM symbols WHERE workspace_id = ?` wipes entire graph on index | **Medium** (Performance / specification rule) |
| **CLI Script Present** | GEMINI.md §6: *"Never add a CLI entry point — this project deliberately moved away from a terminal-based interaction model"* | `engine/demo_cli.py` is a 183-line CLI client | **Low** (Guardrail violation; harmless if purely dev test) |

---

## 6. Prioritized Build & Remediation Roadmap

To bring the backend engine into 100% compliance with `docs/SPEC.md` and `GEMINI.md`, the following phased tasks are recommended:

### Priority 0: Critical Architecture Alignments (Foundations)
1. **Tree-sitter Integration (`engine/scanner.py`):**
   - Install `tree-sitter` and language grammars (`tree-sitter-python`, `tree-sitter-javascript`, `tree-sitter-typescript`).
   - Replace regex-based parsing in `scan_js_ts_file` with Tree-sitter AST queries.
   - Extract robust symbol definitions, parent classes, call sites, and import/export linkages.
2. **Context Engine Module (`engine/context.py`):**
   - Create a dedicated Context Engine service.
   - Implement symbol-based retrieval: search symbols relevant to user query keywords.
   - Traverse the dependency graph (`depends_on`) up to depth 2 to assemble minimal relevant code slices.
   - Replace raw `os.walk` file dumping in `main.py` with structured context assemblies.
3. **Electron Sidecar Process Manager (`app/electron/main.cjs`):**
   - Implement `child_process.spawn` in Electron main to spawn Python sidecar on startup.
   - Add loopback port auto-negotiation and health-check polling before launching window.
   - Register process cleanup on Electron window close.

### Priority 1: Multi-Agent & Persistence Enhancements
4. **LangGraph Multi-Agent Orchestration (`engine/agent.py`):**
   - Add `langgraph` dependency.
   - Implement stateful graph: `PlannerNode` -> `CoderNode` -> `ReviewerNode`.
   - Planner decomposes prompt into file tasks; Coder generates code proposals; Reviewer verifies syntax and formats unified diffs.
5. **Project Memory & Migrations (`engine/database.py`):**
   - Add `project_memory` table (`key`, `value`, `workspace_id`, `updated_at`).
   - Add `schema_version` table declaring `spec-v1.0.0` per SPEC.md §11.
6. **Incremental File Watcher:**
   - Integrate `watchdog` to monitor active workspace root.
   - Update only modified/added/deleted files in SQLite without wiping the entire table.

### Priority 2: Hardening & Cleanup
7. **Clean Dependencies & Environment:**
   - Update `engine/requirements.txt` to include `websockets`, `tree-sitter`, `langgraph`, and `pytest`.
   - Remove unused `openai` from engine dependencies.
   - Ensure loopback 127.0.0.1 programmatic binding in `main.py`.
8. **Clarify / Guard `demo_cli.py`:**
   - Either remove `demo_cli.py` or move to a developer debug folder (`tools/debug_cli.py`) with a prominent comment that it is not a user-facing entrypoint.
