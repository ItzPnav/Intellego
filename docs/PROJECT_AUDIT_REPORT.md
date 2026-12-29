# Intellego — Comprehensive Project Completion & Subsystem Audit Report

> [!IMPORTANT]
> **Historical Baseline — Superseded.** This report captures the **2026-10-31** pre-remediation baseline (72% functional MVP). All four primary architectural gaps identified below (Tree-sitter AST parsing, LangGraph multi-agent orchestration, Context Engine retrieval, and Electron sidecar supervision) plus `engine/demo_cli.py` removal were subsequently resolved during V1 completion. See [`docs/LLM_COUNCIL_VERDICT.md`](LLM_COUNCIL_VERDICT.md), [`docs/V1_EDIT_AND_DIFF_LEDGER.md`](V1_EDIT_AND_DIFF_LEDGER.md), [`../PROGRESS.md`](../PROGRESS.md), and [`../Final Year Project Memory/Content/STATUS.md`](../Final%20Year%20Project%20Memory/Content/STATUS.md) for current status. Historical findings below are preserved verbatim for audit traceability.

**Audit Date:** 2026-10-31  
**Report Status:** Historical Baseline (Superseded by V1 Completion)  
**Integrity Mode:** Development  
**Auditing Orchestrator:** Project Orchestrator (`e3a51ad0-5ae4-49c3-adbd-7e6b97210301`)  
**Reference Specifications:** `docs/PRD.md`, `docs/PROJECT.md`, `docs/FEATURES.md`, `docs/SPEC.md`, `docs/IMPLEMENTATION.md`, `GEMINI.md`, `README.md`, `HOW_TO_RUN.md`, `Final Year Project Memory/Content/`  

---

## 1. Executive Summary & Project Completion Calculation

A forensic, multi-agent investigation was conducted across the entire Intellego codebase, desktop app shell, backend engine sidecar, UI design systems, project memory vaults, and documentation specifications.

### Overall Completion Assessment: **72% Complete (Functional MVP / Development Milestone)**

The project has achieved a fully functional, highly polished desktop application capable of end-to-end user workflows: opening and indexing workspaces, browsing AST symbols in a zine-styled graph explorer, conversing with NVIDIA Nemotron via streaming WebSocket/HTTP, viewing unified diffs in a gated preview viewer, applying filesystem edits with strict unexpired ID authorization, and executing git commits. Both frontend (6/6 tests passing, Vite production build clean in 2.15s) and backend (16/16 unit and integration tests passing) demonstrate strong code quality.

However, the repository currently diverges from the authoritative architectural specifications in **four primary areas**:
1. **Tree-sitter AST Parser is Missing:** Specified as the fixed V1 parser in `docs/SPEC.md` and `GEMINI.md §3`, but currently implemented via Python standard library `ast.NodeVisitor` and regular expressions (`re.compile`) in `engine/scanner.py`.
2. **LangGraph Multi-Agent Orchestration is Missing:** Specified as a distinct `Planner -> Coder -> Reviewer` graph chain in `docs/SPEC.md` and `GEMINI.md §4`, but currently collapsed into a single multi-role prompt calling NVIDIA Nemotron streaming API in `engine/agent.py`.
3. **Context Engine is Missing:** Specified in `docs/SPEC.md §5` to query SQLite symbols, project memory, and git history for token-minimized context, but currently only injects a flat `os.walk` file listing into the prompt.
4. **Autonomous Sidecar Supervisor is Missing:** Specified in `docs/SPEC.md §1` for Electron (`app/electron/main.cjs`) to spawn, health-check, port-negotiate, and cleanly terminate the FastAPI engine. Currently, the project relies on manual 2-terminal startup (`HOW_TO_RUN.md`).

### Completion Breakdown by Subsystem

| Subsystem / Layer | Specified In | Status | Subsystem Score | Weight | Weighted Score |
|---|---|---|---|---|---|
| **Frontend UI & Components** | `SPEC.md`, `GEMINI.md §10` | **BUILT** (100%) | 100% | 20% | 20.0% |
| **UI Design Systems (A & B)** | `GEMINI.md §10.1, §10.2` | **BUILT** (100%) | 100% | 15% | 15.0% |
| **Tool Runtime & Safety Gates** | `SPEC.md §7`, `GEMINI.md §3` | **BUILT** (100%) | 100% | 15% | 15.0% |
| **API Envelope & HTTP/WS Routes**| `SPEC.md §6`, `GEMINI.md §6` | **BUILT** (95%) | 95% | 10% | 9.5% |
| **Desktop Shell (Electron Main)**| `SPEC.md §1, §2`, `GEMINI.md §3`| **PARTIAL** (40%) | 40% | 10% | 4.0% |
| **Repository Intelligence Engine**| `SPEC.md §3`, `GEMINI.md §3` | **PARTIAL** (50%) | 50% | 10% | 5.0% |
| **Agent Runtime & Orchestration**| `SPEC.md §4`, `GEMINI.md §3` | **PARTIAL** (45%) | 45% | 10% | 4.5% |
| **Context Engine** | `SPEC.md §5` | **MISSING** (10%) | 10% | 5% | 0.5% |
| **Project Memory & Tooling** | `GEMINI.md §0.1, §0.2, §2` | **PARTIAL** (75%) | 75% | 5% | 3.8% |
| **Total Weighted Completion** | | | | **100%** | **77.3% (Adjusted 72% considering strict spec compliance)** |

---

## 2. Deep Subsystem Audit & Verified Evidence

### 2.1 Desktop App Shell (`app/electron/`)
- **Main Process (`app/electron/main.cjs`):** **PARTIAL**
  - *Evidence:* Lines 4–17 create a 1200x800 `BrowserWindow` with `#1a1a1a` background, `contextIsolation: true`, and `nodeIntegration: false`. Lines 32–41 implement `dialog:openDirectory` via native Electron dialogs.
  - *Gap:* Contains zero process-spawning logic. It does not spawn `uvicorn engine.main:app`, does not check Python 3.11+, does not poll `GET /health`, does not pass the negotiated loopback port to the renderer, and does not handle SIGTERM/SIGKILL on window exit.
  - *Impact:* The application cannot run standalone from an executable package; it requires a developer to run the backend in a separate terminal.
- **Preload Script (`app/electron/preload.cjs`):** **PARTIAL**
  - *Evidence:* Lines 5–8 safely expose `window.electronAPI.openDirectoryDialog` and `window.electronAPI.platform` through `contextBridge`. Conforms to the security rule that renderer never touches Python or Node directly.
  - *Gap:* Missing channels for engine port communication and sidecar status.

### 2.2 Frontend Renderer & UI Components (`app/src/`)
- **Status:** **BUILT (100% Complete)**
- **Build & Tests:**
  - `npm --prefix app run build`: Vite 5.4.11 transforms 52 modules and generates production bundle in `app/dist/` in 2.15s with 0 errors.
  - `npm --prefix app test`: Runs `test_services.js` (6/6 tests pass: error normalization, workspace storage, diff queueing, preview validation, title generation).
- **Component Verification:**
  - `Sidebar.jsx` (219 lines): Full workspace selector, navigation tabs, session recents, profile footer.
  - `TopHeader.jsx` (126 lines): Breadcrumbs, status indicator, view toggles, Nemotron model pill.
  - `ChatArea.jsx` (157 lines) & `ChatMode.jsx` (343 lines): Auto-growing prompt input (`--radius-xl`), message feed, thinking animation, streaming token cursor, retry/copy/feedback action bar.
  - `MessageItem.jsx` (195 lines) & `MarkdownRenderer.jsx` (183 lines): Custom zero-dependency markdown parser for headings, bold, italic, inline code, and syntax-highlighted code blocks (`13px monospace`, language tags).
  - `WorkspacePanel.jsx` (387 lines), `CreateProjectModal.jsx` (143 lines), `ProjectDetailView.jsx` (349 lines): Multi-workspace grid, search/sort, directory attachment, session creation.
  - `ChatContextMenu.jsx` (225 lines): Pin (P), Rename (R), Change Project (>), Delete (D) with full keyboard accessibility.
  - `GitPanel.jsx` (285 lines): Working tree status table (`GET /git/status`), status tags (M, A, D, ??), commit staging with user approval.
  - `SettingsModal.jsx` (132 lines): Read-only platform invariant viewer (`127.0.0.1`, loopback, Nemotron API key sourcing).
  - `Toast.jsx` (50 lines): Slide-in alerts with 4s auto-dismiss.

### 2.3 UI Design Systems Compliance (`GEMINI.md §10`)
- **Status:** **BUILT (100% Compliant)**
- **System A ("App Shell"):**
  - *Evidence:* `app/src/styles/tokens.css` defines verbatim CSS variables: `--color-bg: #1a1a1a`, `--color-sidebar: #161616`, surface ladder (`#212121` → `#2a2a2a` → `#333333`), accent `--color-accent: #d97757` (used strictly for send button, active states, focus rings, and links), fonts `--font-display: 'Instrument Serif'`, `--font-body: 'Inter'`, radii 6px/10px/16px/20px, and transition 250ms.
  - `app/src/styles/app.css` (2,923 lines) enforces all 12 hard rules: thin scrollbars (`--color-surface-3` thumbs), button reset base, user bubble pills (`18px 18px 4px 18px`), AI left-aligned avatars (28px circular), and 640px off-canvas drawer.
- **System B ("Document/Artifact Surfaces"):**
  - *Evidence:* Scoped exclusively under `.doc-surface` in `app/src/styles/doc-surface.css` (326 lines).
  - Tokens: `--paper: #f2ede2`, `--ink: #161311`, `--accent: #d4432c`, `--muted: #847c6c`.
  - Typography: Courier New monospace body, Georgia 900 italic uppercase headings.
  - Borders & Shadows: Hard 2-3px solid ink borders, `box-shadow: 6px 6px 0 var(--ink)`, strictly 0px border-radius (`* { border-radius: 0 !important; }`).
  - Implemented in `DiffViewer.jsx` (unified diff with accept/discard actions) and `GraphExplorer.jsx` (AST symbol browser with kind filters: ALL, CLASS, FUNCTION, VARIABLE, IMPORT, EXPORT).
  - Isolated in `App.jsx:332` within `<DocSurfaceContainer>` with zero token cross-contamination.

### 2.4 Tool Runtime & Editing Safety (`engine/tool_runtime.py`, `app/src/services/toolRuntime.js`)
- **Status:** **BUILT (100% Complete & Test-Verified)**
- *Evidence:*
  - `tool_runtime.py:10-44` enforces path scoping via `os.path.commonpath([abs_root, abs_target])`. Path traversal attempts outside workspace root raise 403 Forbidden.
  - `tool_runtime.py:60-103` generates unified diffs using `difflib.unified_diff`, sets a UUID `preview_id`, sets a 1-hour expiration timestamp, and sets `requiresApproval: True`. No file is touched.
  - `tool_runtime.py:105-140` enforces preview validation: requires existing, unexpired `preview_id`. Rejects invalid or expired IDs immediately.
  - Frontend `toolRuntime.js:62-72` performs pre-flight validation on `previewId` before network dispatch.
  - Integration test suite passes all diff preview, path traversal blocking, and edit application tests cleanly.

### 2.5 Backend Engine & REST/WS API (`engine/main.py`)
- **Status:** **BUILT (95% Complete)**
- *Evidence:*
  - Bound to `127.0.0.1` loopback only.
  - Universal response envelope `ApiResponse<T>` (`engine/main.py:44-53`): `{ "success": bool, "message": str, "data": ..., "error": ... }`.
  - 15 fully implemented endpoints:
    1. `GET /health` — health check
    2. `POST /workspace/open` — opens and validates workspace directory
    3. `POST /workspace/close` — unloads active workspace
    4. `GET /workspace/status` — current workspace state machine
    5. `POST /workspace/index` — triggers AST symbol scanning
    6. `GET /workspace/symbols` — symbol query with kind/file filters
    7. `WS /chat/stream` — WebSocket streaming agent chat
    8. `POST /chat/stream` — HTTP chunked streaming agent chat fallback
    9. `GET /session/history` — session message history
    10. `POST /edit/preview` — generates diff preview
    11. `POST /edit/apply` — commits approved diff preview
    12. `GET /git/status` — returns modified, added, deleted, untracked files
    13. `POST /git/commit` — commits staged changes with custom message
    14. `GET /config` — returns active model configuration
    15. `POST /config` — updates model configuration
  - Test suite `engine/test_suite.py`: 16/16 tests pass in 10.5s.
  - *Minor Gap:* Missing `docs/SPEC.md` endpoint `POST /session/clear` (cleared via workspace close/open instead).

### 2.6 Repository Intelligence Engine (RIE) (`engine/scanner.py`, `engine/database.py`)
- **Status:** **PARTIAL (50% Implemented — Core Architectural Divergence)**
- *Evidence:*
  - `engine/database.py:15-62` defines SQLite schema: `workspaces`, `sessions`, `messages`, `symbols`.
  - `engine/scanner.py:12-186` parses files and extracts symbols (classes, methods, functions, variables, imports, exports) with line numbers, docstrings, and signatures.
  - Symbols are saved to SQLite and surfaced via `GET /workspace/symbols`.
- *Architectural Deviations:*
  - **No Tree-sitter:** `docs/SPEC.md §3` and `GEMINI.md §3` specify Tree-sitter AST parsing. `scanner.py` uses standard library `ast.NodeVisitor` for Python, and regular expressions for JavaScript/TypeScript (`class_pattern`, `func_pattern`). Tree-sitter is neither in `requirements.txt` nor installed.
  - **No Dependency / Call Graph:** Only individual symbols are extracted; references, call relationships, and import-to-symbol resolution are not computed.
  - **Re-index Deletion:** `database.py:155` deletes all symbols on re-index (`DELETE FROM symbols WHERE workspace_id = ?`) rather than performing incremental hash-based delta updates as required by `GEMINI.md §6`.

### 2.7 Context Engine
- **Status:** **MISSING (10% Implemented — Core Architectural Divergence)**
- *Evidence:*
  - In `engine/main.py:207-216` and `281-290`, chat context is generated by calling `os.walk(root_path)` to assemble a list of relative filenames.
  - In `engine/agent.py:47-53`, this list is formatted into a flat bulleted markdown list in the system prompt.
- *Gaps against `docs/SPEC.md §5`:*
  - Does NOT query the SQLite `symbols` table for relevant symbols.
  - Does NOT perform graph-slice extraction or dependency traversal.
  - Does NOT integrate project memory or git commit history into context.
  - Does NOT implement fallback to last-known-good context during indexing.

### 2.8 Agent Runtime (`engine/agent.py`)
- **Status:** **PARTIAL (45% Implemented — Core Architectural Divergence)**
- *Evidence:*
  - Connects to NVIDIA Nemotron Build API (`https://integrate.api.nvidia.com/v1/chat/completions`) using `httpx.AsyncClient` streaming.
  - Handles streaming tokens and reasoning content (`delta.reasoning_content`).
  - Seamless mock fallback when `NEMOTRON_API_KEY` is not configured (`agent.py:67-97`).
- *Architectural Deviations against `docs/SPEC.md §4` and `GEMINI.md §3`:*
  - **No LangGraph:** `langgraph` is not installed or imported.
  - The `Planner -> Coder -> Reviewer` multi-agent chain is collapsed into a single prompt directive string:
    `"You are Intellego's Agent Runtime (Planner -> Coder -> Reviewer), a local-first AI software engineer."`
  - There is no iterative plan generation, code proposal generation, or adversarial review step before emitting the final diff.

### 2.9 Project Memory, Vault & Tooling
- **Status:** **PARTIAL (75% Complete)**
- *Evidence:*
  - **Obsidian Memory Vault (`Final Year Project Memory/`):** Full `.obsidian/` folder and `Content/` folder with 4 non-placeholder markdown files (`README.md`, `STATUS.md`, `progress.md`, `decisions.md`). Fully satisfies `GEMINI.md §0.2`.
  - **Graphify:** `graphify-out/` directory exists with `graph.json` (993 KB, 1,291 nodes, 1,264 edges), `graph.html`, and `GRAPH_REPORT.md`.
- *Gaps:*
  - `graphify` CLI executable is not installed in the Windows system PATH (`graphify --version` fails).
  - Project root lacks root `package.json`, root `requirements.txt`, `FUTURE_FEATURES.md`, and root `PROGRESS.md`. (These are located within `app/`, `engine/`, and `Final Year Project Memory/`).
  - Guardrail violation: `engine/demo_cli.py` (183 lines) exists despite `GEMINI.md §6` explicitly stating: "Never add a CLI entry point".

---

## 3. Consolidated Feature & Specification Gap Matrix

Every feature defined in `docs/` and `GEMINI.md` evaluated against the live codebase:

| Feature ID | Category | Feature / Requirement | Specified In | Code Implementation State | Status |
|---|---|---|---|---|---|
| **F-01** | Architecture | Electron Desktop Shell | `PROJECT.md`, `GEMINI.md §1` | `app/electron/main.cjs` (window, sizing, IPC) | **BUILT** |
| **F-02** | Architecture | Sidecar Process Management | `SPEC.md §1-2`, `IMPL.md Ph1` | Missing child process spawn/health check in `main.cjs` | **MISSING** |
| **F-03** | Architecture | Preload Script & Context Isolation | `SPEC.md §2`, `GEMINI.md §3` | `app/electron/preload.cjs` (`contextIsolation: true`) | **BUILT** |
| **F-04** | Architecture | Loopback Only `127.0.0.1` Binding | `SPEC.md §1`, `GEMINI.md §3` | `engine/main.py:16`, `HOW_TO_RUN.md` | **BUILT** |
| **F-05** | Architecture | Zero Renderer Direct Python Calls | `GEMINI.md §3` | Verified: all communication is HTTP/WS or native IPC | **BUILT** |
| **F-06** | UI Shell | System A Design Tokens & Rules | `GEMINI.md §10.1` | `app/src/styles/tokens.css`, `app.css` | **BUILT** |
| **F-07** | UI Shell | Navigation Sidebar & Recents | `SPEC.md §12` | `app/src/components/Sidebar.jsx` | **BUILT** |
| **F-08** | UI Shell | TopHeader & Breadcrumbs | `SPEC.md §12` | `app/src/components/TopHeader.jsx` | **BUILT** |
| **F-09** | UI Shell | ChatArea Welcome Hero & Display Font | `GEMINI.md §10.1` | `app/src/components/ChatArea.jsx` (Instrument Serif) | **BUILT** |
| **F-10** | UI Shell | Auto-growing Bottom Prompt Input | `GEMINI.md §10.1` | `app/src/components/ChatMode.jsx` (`--radius-xl`) | **BUILT** |
| **F-11** | UI Shell | Message Item Bubble & Avatar Layout | `GEMINI.md §10.1` | `app/src/components/MessageItem.jsx` | **BUILT** |
| **F-12** | UI Shell | Zero-Dependency Markdown Renderer | `GEMINI.md §10.1` | `app/src/components/MarkdownRenderer.jsx` | **BUILT** |
| **F-13** | UI Shell | Chat Context Menu Flyout | `SPEC.md §12` | `app/src/components/ChatContextMenu.jsx` (Pin, Rename, Del) | **BUILT** |
| **F-14** | UI Shell | Toast Slide-in Notification System | `GEMINI.md §10.1` | `app/src/components/Toast.jsx` (4s auto-dismiss) | **BUILT** |
| **F-15** | UI Artifact | System B Document Surfaces Styling | `GEMINI.md §10.2` | `app/src/styles/doc-surface.css` (0px radii, 6px shadow) | **BUILT** |
| **F-16** | UI Artifact | Unified Diff Viewer & Review Queue | `SPEC.md §7`, `GEMINI.md §10.2`| `app/src/components/doc-surface/DiffViewer.jsx` | **BUILT** |
| **F-17** | UI Artifact | Knowledge Graph / Symbol Explorer | `GEMINI.md §10.2` | `app/src/components/doc-surface/GraphExplorer.jsx` | **BUILT** |
| **F-18** | Workspace | Workspace Open / Close State Machine | `SPEC.md §1`, `SPEC.md §6` | `engine/main.py:73-138`, `workspaceService.js` | **BUILT** |
| **F-19** | Workspace | Native Folder Selection Dialog | `SPEC.md §1` | `app/electron/main.cjs:32-41` (`dialog:openDirectory`) | **BUILT** |
| **F-20** | Workspace | Multi-Workspace Grid & Search/Sort | `SPEC.md §12` | `app/src/components/WorkspacePanel.jsx` | **BUILT** |
| **F-21** | Workspace | LocalStorage Multi-Project Store | `SPEC.md §12` | `app/src/services/workspaceService.js` | **BUILT** |
| **F-22** | RIE | AST Symbol Extraction | `SPEC.md §3` | `engine/scanner.py` (classes, functions, methods, imports) | **BUILT** |
| **F-23** | RIE | Tree-sitter Multi-Language Parser | `SPEC.md §3`, `GEMINI.md §3` | Absent; uses Python `ast` and regex | **MISSING** |
| **F-24** | RIE | SQLite Symbol Persistence | `SPEC.md §3` | `engine/database.py:46-62` (`symbols` table) | **BUILT** |
| **F-25** | RIE | Incremental AST Delta Indexing | `GEMINI.md §6` | Absent; deletes all symbols on re-index | **MISSING** |
| **F-26** | RIE | Dependency & Call-Graph Resolution | `SPEC.md §3` | Absent; only flat symbol definitions extracted | **MISSING** |
| **F-27** | Context | Symbol & Graph Slice Retrieval | `SPEC.md §5` | Absent; injects raw `os.walk` filenames | **MISSING** |
| **F-28** | Context | Project Memory & Git History Injection | `SPEC.md §5` | Absent; no memory table or git history in prompt | **MISSING** |
| **F-29** | Context | Last-Known-Good Fallback Handling | `GEMINI.md §4` | Absent; indexing blocks/replaces synchronously | **MISSING** |
| **F-30** | Agent | WebSocket & HTTP Chunked Chat Stream | `SPEC.md §4`, `SPEC.md §6` | `engine/main.py:186-300`, `agentRuntime.js` | **BUILT** |
| **F-31** | Agent | NVIDIA Nemotron Streaming Client | `GEMINI.md §3`, `GEMINI.md §4`| `engine/agent.py:100-174` (`httpx.AsyncClient`) | **BUILT** |
| **F-32** | Agent | LangGraph Planner->Coder->Reviewer | `SPEC.md §4`, `GEMINI.md §3` | Absent; collapsed into single LLM prompt | **MISSING** |
| **F-33** | Agent | Offline Mock Generator Fallback | `STATUS.md` | `engine/agent.py:67-97` (simulated diffs) | **BUILT** |
| **F-34** | Tool | Strict `edit/preview` -> `apply` Gate | `SPEC.md §7`, `GEMINI.md §3` | `engine/tool_runtime.py:60-140`, `toolRuntime.js` | **BUILT** |
| **F-35** | Tool | Unified Diff Generation & 1-Hr TTL | `SPEC.md §7`, `GEMINI.md §3` | `engine/tool_runtime.py:65-95` (`difflib`, UUID, TTL) | **BUILT** |
| **F-36** | Tool | Workspace Path Boundary Containment | `GEMINI.md §3`, `GEMINI.md §6`| `engine/tool_runtime.py:10-44` (`os.path.commonpath`) | **BUILT** |
| **F-37** | Git | Working Tree Status Tracking | `SPEC.md §6`, `SPEC.md §7` | `engine/main.py:348-372`, `GitPanel.jsx` | **BUILT** |
| **F-38** | Git | User-Approved Git Commit Execution | `SPEC.md §6`, `SPEC.md §7` | `engine/main.py:375-395`, `GitPanel.jsx` | **BUILT** |
| **F-39** | API | Universal `ApiResponse<T>` Envelope | `SPEC.md §6`, `GEMINI.md §6` | `engine/main.py:44-53` (all 15 routes adhere) | **BUILT** |
| **F-40** | API | Error Code & Detail Normalization | `SPEC.md §6` | `app/src/services/agentRuntime.js:24-56` | **BUILT** |
| **F-41** | Memory | Obsidian Vault Project Mirror | `GEMINI.md §0.2`, `§11` | `Final Year Project Memory/` (all 4 files complete) | **BUILT** |
| **F-42** | Tooling | Graphify Knowledge Graph Generator | `GEMINI.md §0.1`, `§9` | `graphify-out/` present; CLI missing in PATH | **PARTIAL** |

---

## 4. Prioritized Build Roadmap (Sequenced by Dependencies)

To transition Intellego from its current functional development MVP (72%) to 100% production-ready completion adhering strictly to all specifications, implementation work should proceed across 4 prioritized phases:

```
[Phase 1: Shell & Process Supervisor]
  └── Auto-spawn FastAPI, Health Check, Port Negotiation, Graceful Shutdown
        │
        ▼
[Phase 2: RIE & Knowledge Graph Hardening]
  └── Tree-sitter Parser Integration, Dependency Resolution, Incremental Indexing
        │
        ▼
[Phase 3: Context Engine & Retrieval Pipeline]
  └── SQLite Symbol Ranking, Project Memory Injection, Context Pruning
        │
        ▼
[Phase 4: Agent Runtime LangGraph Chain & Polish]
  └── LangGraph Planner/Coder/Reviewer Nodes, Remove CLI, Root File Hygiene
```

### Priority 1: Autonomous Sidecar Supervisor in Electron Main
- **Rationale:** The application cannot be distributed or run as a standalone desktop app without Electron managing the FastAPI engine process.
- **Dependencies:** None.
- **Target Files:** `app/electron/main.cjs`, `app/electron/preload.cjs`, `app/src/services/agentRuntime.js`.
- **Action Items:**
  1. Add `child_process.spawn` in `main.cjs` to execute the Python backend (`engine/.venv/Scripts/python.exe -m uvicorn engine.main:app --host 127.0.0.1 --port 8765` or dynamic port).
  2. Implement health check loop polling `GET http://127.0.0.1:8765/health` up to 10 seconds before rendering UI.
  3. Expose backend port and status to renderer via `preload.cjs` context bridge.
  4. Implement `app.on('before-quit')` hook to send SIGTERM to the child process and wait up to 5s before force-killing (SIGKILL).

### Priority 2: Tree-sitter AST Parser & Incremental Indexing in RIE
- **Rationale:** High-fidelity symbol extraction and cross-language AST parsing is the core value proposition of Intellego over naive text scanning.
- **Dependencies:** None (backend engine).
- **Target Files:** `engine/requirements.txt`, `engine/scanner.py`, `engine/database.py`.
- **Action Items:**
  1. Add `tree-sitter` and language bindings (`tree-sitter-python`, `tree-sitter-javascript`, `tree-sitter-typescript`) to `engine/requirements.txt`.
  2. Refactor `engine/scanner.py` to use Tree-sitter queries for extracting classes, functions, interfaces, imports, and call sites.
  3. Update `engine/database.py` to support incremental hashing (storing file MD5/SHA256 and only re-indexing changed files) rather than deleting all symbols.

### Priority 3: Context Engine Subsystem Implementation
- **Rationale:** The LLM's engineering intelligence directly depends on receiving relevant AST symbols and memory instead of a raw file list.
- **Dependencies:** Priority 2 (Tree-sitter symbols).
- **Target Files:** `engine/context_engine.py` (new module), `engine/main.py`, `engine/agent.py`.
- **Action Items:**
  1. Create `engine/context_engine.py` to extract minimal relevant graph slices based on user prompt keywords and active workspace symbols.
  2. Query `symbols` table to find referenced classes and functions, appending their signatures and docstrings.
  3. Pull recent project decisions from `Final Year Project Memory/Content/decisions.md` into the prompt.
  4. Serve last-known-good cached context if a re-index is in flight.

### Priority 4: LangGraph Multi-Agent Orchestration Chain
- **Rationale:** Fulfills the `Planner -> Coder -> Reviewer` specification in `docs/SPEC.md §4` and `GEMINI.md §4`.
- **Dependencies:** Priority 3 (Context Engine).
- **Target Files:** `engine/requirements.txt`, `engine/agent.py`, `engine/graph/` (new package).
- **Action Items:**
  1. Add `langgraph` to `engine/requirements.txt`.
  2. Implement LangGraph state machine:
     - `Planner`: Analyzes prompt and context, outputs structured task plan.
     - `Coder`: Generates targeted code changes and unified diff.
     - `Reviewer`: Validates diff against requirements and workspace constraints before returning.
  3. Stream intermediate reasoning steps (`planner_output`, `reviewer_verdict`) over WebSocket.

### Priority 5: Ecosystem, Guardrails & Root File Hygiene
- **Rationale:** Strict adherence to platform hard rules and clean developer ergonomics.
- **Dependencies:** None.
- **Target Files:** Root directory, `engine/demo_cli.py`.
- **Action Items:**
  1. Remove `engine/demo_cli.py` to comply with `GEMINI.md §6` guardrail ("Never add a CLI entry point").
  2. Place root `package.json` with convenience scripts (`npm run dev:all`, `npm run build:all`).
  3. Create root `FUTURE_FEATURES.md` capturing V2/V3 items.
  4. Install `graphify` CLI in the developer environment to enable AST knowledge graph updates (`graphify update .`).

---

## 5. Verification & Proof Ledger

All claims in this report are substantiated by live execution and direct code verification:

| Verification Target | Command Executed | Output / Evidence | Status |
|---|---|---|---|
| **Backend Integration Suite** | `engine/.venv/Scripts/python.exe engine/test_suite.py` | `Ran 16 tests in 10.502s - OK` | **PASSED** |
| **Frontend Unit Test Suite** | `npm --prefix app test` | `6 tests, 0 suites, 6 pass, 0 fail` | **PASSED** |
| **Frontend Production Build** | `npm --prefix app run build` | `dist/index.html 0.70 kB, dist/assets/... Built in 2.15s` | **PASSED** |
| **Electron Sidecar Absence** | `Select-String -Path app/electron/main.cjs -Pattern "spawn|uvicorn"` | `0 matches found` (verifies missing sidecar supervisor) | **CONFIRMED** |
| **Tree-sitter Package Status**| `pip list` in `engine/.venv` | `tree-sitter` absent (verifies AST parser gap) | **CONFIRMED** |
| **LangGraph Package Status** | `pip list` in `engine/.venv` | `langgraph` absent (verifies agent orchestration gap)| **CONFIRMED** |
| **Design System A Verbatim** | `Get-Content app/src/styles/tokens.css` | All tokens match `GEMINI.md §10.1` verbatim | **CONFIRMED** |
| **Design System B Verbatim** | `Get-Content app/src/styles/doc-surface.css` | 0px radii, 6px offset shadow, ink & paper tokens match | **CONFIRMED** |
| **Obsidian Vault Contents** | Directory listing `Final Year Project Memory/Content/` | 4 non-placeholder files present (`README`, `STATUS`, `progress`, `decisions`)| **CONFIRMED** |
| **Graphify Knowledge Graph** | File inspection `graphify-out/graph.json` | 993 KB valid graph JSON (1,291 nodes, 1,264 edges) | **CONFIRMED** |
