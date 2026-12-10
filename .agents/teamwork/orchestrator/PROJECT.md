# Project: Intellego

## Architecture
Intellego is a native desktop AI software-engineering platform consisting of:
1. **Desktop Shell (`app/electron/`):** Electron main process and preload script providing native windowing, file dialogs, and sidecar process management.
2. **Frontend Renderer (`app/src/`):** React 18 + Vite 5 single-page application enforcing two decoupled styling systems: System A ("App Shell", `.app-shell`, dark theme) and System B ("Document Surfaces", `.doc-surface`, zine aesthetic for diffs and graphs).
3. **Backend Engine (`engine/`):** Local Python FastAPI sidecar bound strictly to `127.0.0.1`, exposing 15 REST and WebSocket endpoints wrapped in a universal `ApiResponse<T>` envelope.
4. **Repository Intelligence Engine (`engine/scanner.py`, `engine/database.py`):** AST parsing, symbol extraction, and SQLite Semantic Knowledge Graph.
5. **Context Engine (`engine/`):** Gathers minimal relevant AST graph slices, project memory, and git status to fuel LLM reasoning.
6. **Agent Runtime (`engine/agent.py`):** Multi-agent chain (`Planner -> Coder -> Reviewer`) communicating with NVIDIA Nemotron Build API over streaming HTTP/WS.
7. **Tool Runtime (`engine/tool_runtime.py`):** Enforces workspace path scoping and the preview-before-apply protocol (`POST /edit/preview` -> `POST /edit/apply`) with 1-hour expiration TTL.

---

## Feature Inventory

| # | Feature | Description | Milestone | Source | Status |
|---|---------|-------------|-----------|--------|--------|
| 1 | Electron App Shell Window | Native window creation, styling, and IPC | M1: Desktop Shell | SPEC §1 | BUILT |
| 2 | Sidecar Process Supervisor | Auto-spawns FastAPI, health check, graceful teardown | M1: Desktop Shell | SPEC §1-2 | MISSING |
| 3 | Preload Context Bridge | Secure, context-isolated native API bridge | M1: Desktop Shell | SPEC §2 | BUILT |
| 4 | Loopback Security Gate | Engine binds strictly to 127.0.0.1 | M2: Backend API | SPEC §1 | BUILT |
| 5 | System A App Shell Theme | Dark theme, surface ladder, Instrument Serif, Inter | M3: UI & Design | GEMINI §10.1 | BUILT |
| 6 | System B Document Surfaces | Ink & paper, 0px radii, 6px offset shadows, Courier New | M3: UI & Design | GEMINI §10.2 | BUILT |
| 7 | Workspace Navigation Sidebar| Workspaces list, navigation tabs, session recents | M3: UI & Design | SPEC §12 | BUILT |
| 8 | Chat Area & Streaming Mode | Streaming token processor, message feed, thinking animation | M3: UI & Design | SPEC §12 | BUILT |
| 9 | Custom Markdown Parser | Headings, bold, italic, inline code, code blocks | M3: UI & Design | GEMINI §10.1 | BUILT |
| 10 | Unified Diff Viewer | Interactive diff display with line numbers and review queue | M3: UI & Design | SPEC §7 | BUILT |
| 11 | Symbol / Graph Explorer | AST symbol browser with kind filters and re-index trigger | M3: UI & Design | GEMINI §10.2 | BUILT |
| 12 | Git Working Tree Panel | Status display (M, A, D, ??), commit staging with approval | M3: UI & Design | SPEC §6-7 | BUILT |
| 13 | Multi-Workspace State | Open, close, index workspace state machine | M2: Backend API | SPEC §1, §6 | BUILT |
| 14 | Universal ApiResponse Envelope| { success, message, data, error } across all endpoints | M2: Backend API | SPEC §6 | BUILT |
| 15 | Preview-Before-Apply Safety | Gated filesystem editing; no writes without approved preview | M4: Tool Runtime | SPEC §7 | BUILT |
| 16 | Workspace Path Containment | Rejects path traversal outside workspace root | M4: Tool Runtime | GEMINI §6 | BUILT |
| 17 | Tree-sitter AST Parser | Robust multi-language AST extraction | M5: RIE & Graph | SPEC §3 | MISSING |
| 18 | SQLite Symbol Persistence | Persistent storage of classes, methods, functions, imports | M5: RIE & Graph | SPEC §3 | BUILT |
| 19 | Incremental AST Delta Indexing| Hash-based re-indexing of changed files only | M5: RIE & Graph | GEMINI §6 | MISSING |
| 20 | Context Engine Slice Extraction| Queries SQLite symbols & project memory for minimal prompt context | M6: Context Engine | SPEC §5 | MISSING |
| 21 | LangGraph Agent Runtime | Planner -> Coder -> Reviewer multi-agent orchestration | M7: Agent Runtime | SPEC §4 | MISSING |
| 22 | NVIDIA Nemotron Client | Streaming client connecting to Build API with mock fallback | M7: Agent Runtime | GEMINI §3 | BUILT |
| 23 | Obsidian Memory Vault | `Final Year Project Memory/` with README, STATUS, progress, decisions | M8: Ecosystem | GEMINI §0.2 | BUILT |
| 24 | Graphify Knowledge Graph | `graphify-out/` AST graph and dev aid | M8: Ecosystem | GEMINI §0.1 | PARTIAL |

---

## Milestones

| # | Name | Scope | Dependencies | Status |
|---|------|-------|-------------|--------|
| **M1** | Desktop Shell & Sidecar | Electron main/preload, auto-spawning FastAPI sidecar, health check, teardown | None | **IN_PROGRESS** (Main/Preload built; sidecar supervisor missing) |
| **M2** | Core Backend API & Workspace | FastAPI app, loopback binding, workspace open/close/status, ApiResponse envelope | None | **DONE** (15/15 routes operational) |
| **M3** | UI & Dual Design Systems | React 18 + Vite frontend, 12 components, System A & B styling | M2 | **DONE** (100% complete, tests pass) |
| **M4** | Tool Runtime & Edit Gates | Unified diff generation, preview UUID, 1-hr TTL, path scoping, git commit | M2 | **DONE** (100% complete, tests pass) |
| **M5** | RIE & Semantic Knowledge Graph| Tree-sitter integration, multi-language AST parsing, incremental indexing | M2 | **PARTIAL** (Python AST & regex built; Tree-sitter missing) |
| **M6** | Context Engine | SQLite symbol retrieval, project memory lookup, token pruning | M5 | **PLANNED** (Context Engine currently missing) |
| **M7** | LangGraph Agent Runtime | Multi-agent chain (Planner -> Coder -> Reviewer), streaming reasoning | M6 | **PARTIAL** (Nemotron client built; LangGraph missing) |
| **M8** | Project Memory & Ecosystem | Obsidian vault, Graphify CLI, root configuration and guardrail compliance | None | **PARTIAL** (Vault complete; Graphify CLI & root files pending) |

---

## Interface Contracts

### Electron (`app/electron/preload.cjs`) ↔ Renderer (`app/src/`)
- `window.electronAPI.platform: string`
- `window.electronAPI.openDirectoryDialog(): Promise<{ canceled: boolean, filePaths: string[] }>`
- *Pending Addition:* `window.electronAPI.getEnginePort(): Promise<number>`

### Renderer (`app/src/services/`) ↔ Backend Sidecar (`engine/main.py`)
- **Transport:** HTTP REST and WebSocket on `http://127.0.0.1:8000` (or dynamic port)
- **Envelope:**
  ```typescript
  interface ApiResponse<T> {
    success: boolean;
    message: string;
    data?: T;
    error?: {
      code: string;
      detail: string;
    };
  }
  ```
- **Edit Gating Protocol:**
  - `POST /edit/preview`: `{ path: string, content: string }` → `{ preview_id: string, diff: string, requiresApproval: true, expiresAt: string }`
  - `POST /edit/apply`: `{ preview_id: string }` → `{ applied: true, path: string }`

---

## Code Layout
```
app/
  electron/
    main.cjs             # Electron main process (BrowserWindow, IPC, sidecar supervisor)
    preload.cjs          # Context bridge (secure API exposure)
  src/
    components/          # React components (Sidebar, TopHeader, ChatMode, etc.)
      doc-surface/       # System B views (DiffViewer, GraphExplorer, DocSurfaceContainer)
    services/            # API clients (workspaceService, agentRuntime, toolRuntime)
    styles/              # tokens.css, app.css (System A), doc-surface.css (System B)
    App.jsx              # Main view router and system surface isolation
engine/
  main.py                # FastAPI app, CORS, routes, lifecycle, envelope
  agent.py               # Agent runtime, NVIDIA Nemotron streaming client, mock fallback
  scanner.py             # AST parser and symbol extractor
  database.py            # SQLite schema (workspaces, sessions, messages, symbols)
  tool_runtime.py        # Path validation, unified diff preview, apply execution
  test_suite.py          # 16-test unit and integration test suite
docs/                    # Authoritative specification documents
Final Year Project Memory/# Obsidian vault with README, STATUS, progress, decisions
graphify-out/            # Generated AST knowledge graph
```
