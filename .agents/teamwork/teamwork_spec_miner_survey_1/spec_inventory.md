# Intellego — Exhaustive Specification & Architecture Inventory

**Document Version:** `spec-v1.0.0`  
**Generated Date:** 2026-10-31  
**Archetype:** `teamwork_spec_miner`  
**Working Directory:** `c:\pnav\projects\4 - 1 Project Batch 16\.agents\teamwork\teamwork_spec_miner_survey_1\`  
**Authoritative Sources:** `docs/PRD.md`, `docs/PROJECT.md`, `docs/FEATURES.md`, `docs/SPEC.md`, `docs/IMPLEMENTATION.md`, `GEMINI.md`, `README.md`, `Final Year Project Memory/Content/*`

---

## 1. Executive Summary & Architectural Overview

**Intellego** is a native desktop AI software-engineering platform built for developers, open-source maintainers, and students who require real, unsandboxed access to their actual codebase on disk. Rather than operating as a terminal-only utility or a browser-sandboxed web application, Intellego pairs an **Electron desktop shell and React/Vite renderer** with a **local Python (FastAPI) engine sidecar** bound strictly to the loopback interface (`127.0.0.1`).

### Core Value Proposition: Knowledge over Re-reading
Traditional AI coding assistants (Copilot, Cursor, Windsurf, Claude Code) follow an expensive and stateless loop:
$$\text{Repository} \longrightarrow \text{Read Files} \longrightarrow \text{Chunk} \longrightarrow \text{Embed} \longrightarrow \text{Retrieve Chunks} \longrightarrow \text{LLM} \longrightarrow \text{Answer}$$
This induces high token consumption, lost architectural relationships, and repeated context reconstruction. Intellego replaces this with:
$$\text{Repository on Disk} \longrightarrow \text{AST Analysis (Tree-sitter)} \longrightarrow \text{Semantic Knowledge Graph (SQLite)} \longrightarrow \text{Context Engine} \longrightarrow \text{Agent Runtime (LangGraph)} \longrightarrow \text{Diff Preview} \longrightarrow \text{Explicit Approval} \longrightarrow \text{Disk Write}$$

### Macro Architecture
```
┌─────────────────────────────────────────────────────────────┐
│                 Desktop UI (Electron Renderer)              │
│  - Workspace Manager / Projects Grid & Detail Views         │
│  - AI Chat Surface (Markdown, Code Blocks, Streaming)       │
│  - Diff-Before-Apply Viewer (System B Ink & Paper Surface)  │
│  - Semantic Knowledge Graph Explorer (Symbol Browser)       │
│  - Git Status & Commit Control Panel                        │
│  - Settings & Platform Invariants Inspector                 │
└──────────────────────────────┬──────────────────────────────┘
                               │ HTTP / WebSocket (127.0.0.1:8000 only)
                               ▼
┌─────────────────────────────────────────────────────────────┐
│                 Backend Engine (FastAPI Sidecar)            │
│  1. Workspace Manager (Lifecycle & State Machine)           │
│  2. Repository Intelligence Engine (Tree-sitter AST Parser) │
│  3. Context Engine (Minimal Context Assembly)               │
│  4. Agent Runtime (LangGraph Planner → Coder → Reviewer)    │
│  5. Tool Runtime (Permission Layer: Filesystem, Git, CLI)   │
│  6. Session & Project Memory Manager                        │
└──────────────────────────────┬──────────────────────────────┘
                               │
               ┌───────────────┴───────────────┐
               ▼                               ▼
┌─────────────────────────────┐ ┌─────────────────────────────┐
│ Embedded Persistence        │ │ External AI Cloud Service   │
│ (Local per-workspace SQLite)│ │ (NVIDIA Nemotron Build API) │
│ - Semantic Knowledge Graph  │ │ * Sole V1 LLM Provider *    │
│ - Symbols, Call Graphs      │ └─────────────────────────────┘
│ - Sessions & Messages       │
│ - Project Memory            │
└─────────────────────────────┘
```

---

## 2. Platform Invariants & Hard Rules (GEMINI.md §3 & §6)

| # | Rule Identifier | Specification Requirement | Rationale / Enforcement |
|---|-----------------|---------------------------|-------------------------|
| 1 | **Loopback-Only Binding** | FastAPI engine sidecar must bind strictly to `127.0.0.1`. Never expose to `0.0.0.0` or external networks. | Prevents remote code execution vulnerabilities; local-first desktop security. |
| 2 | **Renderer-Engine Decoupling** | Electron renderer never executes Python directly or imports engine scripts. All communication crosses loopback HTTP/WS. | Maintains strict process boundary; prevents renderer crashes from crashing backend and vice versa. |
| 3 | **Fixed V1 Stack** | Electron + React/Vite + Python/FastAPI + Tree-sitter + LangGraph + SQLite + NVIDIA Nemotron. No substitutes. | Protects MVP focus; avoids premature multi-provider or multi-database complexity. |
| 4 | **Secrets Isolation** | `NEMOTRON_API_KEY` (and `NVIDIA_API_KEY`) lives exclusively in `.env` sourced from `.env.example`. Never hardcode, log, commit, or expose to UI. | Prevents credential leaks; enforced in `.gitignore` and Settings read-only inspection. |
| 5 | **Preview-Before-Apply** | Every filesystem write or git mutation MUST generate an `EditPreview` with unified diff and require user approval before `edit/apply`. | Zero silent writes. Enforced at Tool Runtime permission layer, not just UI. |
| 6 | **Workspace Boundary Containment** | All tool operations (read, write, delete, git) are strictly scoped to the active Workspace `rootPath`. Outside paths are rejected outright. | Prevents path traversal vulnerabilities and accidental modifications to OS files. |
| 7 | **No CLI Entry Point** | Intellego is strictly a native desktop application. Any legacy PRD CLI references (`vc`) are explicitly superseded. | Platform design moved away from terminal-only models to rich native diffing and navigation. |
| 8 | **Sole V1 LLM Provider** | NVIDIA Nemotron (Build API) is the single provider in V1 behind an abstraction layer. No secondary provider in V1. | Validates provider abstraction before adding OpenAI, Anthropic, or local Ollama in V2/V3. |
| 9 | **Incremental Indexing Default** | Routine file changes trigger incremental re-indexing via file-watcher hooks; never rebuild knowledge graph from scratch routinely. | Maintains low CPU/disk usage and keeps UI responsive on large repos. Full scan is explicit fallback. |
| 10 | **Immutable ApiResponse Envelope** | All endpoints must strictly return `{ success: boolean, message: string, data?: T, error?: { code: string, detail: string } }`. | Frontend services rely on deterministic contract shape for unified error handling. |

---

## 3. Subsystem Breakdown & Contracts

### 3.1 Desktop Shell Subsystem (Electron Main & Preload)
- **Host Process:** Spawns and manages FastAPI sidecar process (`python -m uvicorn main:app --host 127.0.0.1 --port 8000`).
- **Port Negotiation:** Dynamically binds and communicates port to renderer via IPC context bridge.
- **Startup Health-Check:** Bounded ping timeout. If engine fails, surfaces a clear "Engine failed to start" screen.
- **Native OS Dialogs:** Handles `dialog:openDirectory` via Electron `dialog.showOpenDialog({ properties: ['openDirectory'] })`.
- **Security Sandboxing:** Context isolation enabled (`contextIsolation: true`), node integration disabled (`nodeIntegration: false`).

### 3.2 UI Design System Contracts (GEMINI.md §10)

The UI is divided into two mutually exclusive visual systems that must never blend tokens without namespacing wrappers:

#### System A — "App Shell" (`.app-shell`)
Governs primary application UI: Sidebar, Top Header, Chat Area, Bottom Bar, Modals, Toasts.
- **Tokens:**
  - `--color-bg: #1a1a1a`
  - `--color-sidebar: #161616`
  - `--color-surface: #212121`
  - `--color-surface-2: #2a2a2a`
  - `--color-surface-3: #333333`
  - `--color-border: #2a2a2a`
  - `--color-border-light: #333333`
  - `--color-text: #ececec`
  - `--color-text-dim: #8e8e8e`
  - `--color-text-muted: #666666`
  - `--color-accent: #d97757`
  - `--color-accent-glow: rgba(217,119,87,0.15)`
  - `--color-focus: rgba(217,119,87,0.5)`
  - `--font-display: 'Instrument Serif', Georgia, serif`
  - `--font-body: 'Inter', system-ui, sans-serif`
  - `--sidebar-w: 260px`
  - `--radius-sm: 6px` | `--radius-md: 10px` | `--radius-lg: 16px` | `--radius-xl: 20px`
  - `--transition-sidebar: 250ms cubic-bezier(0.16,1,0.3,1)`
- **Key Rules:**
  - Base font 14px, line-height 1.6. Display font reserved strictly for headings/heroes.
  - Surface ladder in order on hover/active: `surface` → `surface-2` → `surface-3`.
  - Accent color (`#d97757`) used only for send button, active states, links in AI text, and focus glows.
  - User message bubbles: right-aligned pills (`border-radius: 18px 18px 4px 18px`, `--color-surface-2`, max-width 75%).
  - AI message: left-aligned, full width, 28px circular avatar with accent icon, no bubble.
  - Code blocks: `--color-surface-2`, `1px solid var(--color-border-light)`, `--radius-md`, 13px monospace, top-right language tag.
  - Thin scrollbars: 4–6px, `--color-surface-3` thumb, transparent track.
  - Mobile breakpoint: 640px off-canvas drawer (`translateX(-100%)`) with `rgba(0,0,0,0.55)` overlay.
  - Toasts: bottom-right, `--color-surface-3` bg, `--radius-md`, 300ms slide-in, 4s auto-dismiss.

#### System B — "Document/Artifact Surfaces" (`.doc-surface`)
Governs physical/printed inspection surfaces: Diff Viewer, Semantic Knowledge Graph Explorer, exported reports.
- **Tokens:**
  - `--ink: #161311`
  - `--paper: #f2ede2`
  - `--paper-dim: #e6ded0`
  - `--line: #161311`
  - `--accent: #d4432c` (distinct red accent)
  - `--accent-ink: #fff6ec`
  - `--panel: #fbf8f0`
  - `--muted: #847c6c`
- **Key Rules:**
  - Font family: `'Courier New', ui-monospace, monospace` for all body/code text.
  - Section titles: `Georgia, 'Times New Roman', serif; font-weight: 900; font-style: italic; text-transform: uppercase;`.
  - Border: Solid 2–3px `var(--ink)`. Offset shadow: `box-shadow: 6px 6px 0 var(--ink)` (zero blur, zero spread).
  - Corner radius: **Zero everywhere**. Strictly square corners.
  - Buttons: Solid `var(--ink)` fill, `var(--paper)` text, 3px solid `var(--ink)` border. Hover swaps to `var(--accent)`.
  - Letter-spacing: 1–2px uppercase on button labels, tab headers, and status badges.
  - Drop zones: 3px dashed `var(--muted)`, switching to `var(--accent)` on dragover.

---

### 3.3 Workspace Manager Subsystem
State machine defined in `SPEC.md §2`:
```
        open()                index()              close()
UNOPENED ────► OPENING ────► INDEXING ────► READY ────► CLOSED
                   │                            │  ▲
                   │ index error                │  │ file change detected
                   ▼                            ▼  │
                 ERROR                      RE-INDEXING
```
- **State Semantics:**
  - `UNOPENED`: No workspace active.
  - `OPENING`: Validating path, attaching/creating SQLite database.
  - `INDEXING`: Tree-sitter running initial AST parse and dependency graph construction.
  - `READY`: Knowledge graph current, full capabilities enabled.
  - `RE-INDEXING`: Non-blocking incremental update triggered by file changes.
  - `ERROR`: Indexing failure surfaced with retry option without app crash.
  - `CLOSED`: Workspace released and memory caches purged.

---

### 3.4 Repository Intelligence Engine (RIE)
- **Scanning & Tech Detection:** Detects languages, package managers (npm, pip, cargo, etc.), build tools, config files, monorepos/microservices.
- **Tree-sitter AST Parser:** Parses code into concrete syntax trees across languages.
- **Symbol Extraction:** Identifies classes, functions, methods, top-level constants/variables, imports, and exports.
- **Dependency Mapping:** Computes relationships (`dependsOn`), symbol call chains, and module hierarchies.
- **Architecture Classification:** Analyzes structural layout to identify patterns (MVC, Clean Architecture, DDD, Monolith, etc.).
- **Incremental File-Watcher:** Hooks filesystem events to re-parse changed files and update SQLite symbol tables without full rescans.

---

### 3.5 Context Engine Contract
- **Responsibility:** Given a prompt/task, queries the Semantic Knowledge Graph, Project Memory, git history, and conversation history to assemble the minimal necessary context.
- **Retrieval Modes:**
  1. *Symbol Retrieval*: Direct lookup of target functions/classes.
  2. *Keyword Retrieval*: Code and comment text search.
  3. *Graph Traversal Retrieval*: Dependency call-chain expansion.
  4. *Summary Retrieval*: High-level module and project blueprints.
- **Boundary Guarantee:** Pure retrieval-and-assembly boundary. Does NOT invoke LLMs, reason, or dispatch agents. Delivers minimal payload under token ceiling.
- **Degraded Fallback:** Serves last-known-good cached graph context if a re-index is in progress.

---

### 3.6 Agent Runtime Contract (LangGraph)
- **Orchestration Chain:** Minimal V1 chain: `Planner` $\longrightarrow$ `Coder` $\longrightarrow$ `Reviewer`.
- **Reasoning Step:** Each agent role executes prompts against NVIDIA Nemotron Build API.
- **Human Approval Checkpoint:** Any proposed filesystem write or git mutation halts the chain and yields an `EditPreview` to the UI for user approval.
- **Error Normalization:** Catches provider errors, socket timeouts, and bad inputs, returning structured `ApiResponse` errors. Never exposes raw Python tracebacks.

---

### 3.7 Tool Runtime Contract
- **Permission Layer:** Deterministic tool execution (Filesystem, Git, Terminal, Search).
- **Edit Lifecycle:**
  $$\text{Agent Request} \longrightarrow \text{Diff Generation} \longrightarrow \text{POST /edit/preview} \longrightarrow \text{User Approval} \longrightarrow \text{POST /edit/apply} \longrightarrow \text{Disk Write}$$
- **Preview Expiration:** Previews carry an expiration TTL (1 hour). Unmatched or expired preview IDs are rejected.
- **Containment Checks:** Rejects paths outside `rootPath`, Windows root traversal (`/` resolving to `C:\`), or directory modification attempts.

---

### 3.8 Memory & Continuity Subsystem
- **Session Memory:** Retains current chat goal, referenced symbols, and conversation turns; stored in SQLite, tied to `sessionId`.
- **Project Memory:** Workspace-scoped persistence for coding conventions, architectural decisions, and preferred libraries.
- **Global Memory:** Machine-local developer preferences across workspaces (cross-device team sync deferred to V3).

---

## 4. Local API & IPC Specification

All sidecar HTTP responses use the universal response envelope:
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

### Complete Endpoint Reference

| Method | Path | Request Body | Response `data` | Description / Error Codes |
|---|---|---|---|---|
| `POST` | `/workspace/open` | `{ path: string }` | `Workspace` | Opens repository, creates/attaches SQLite DB, auto-triggers index. Error: `INVALID_PATH`, `ACCESS_DENIED`. |
| `POST` | `/workspace/close` | `{}` | `{ closed: boolean }` | Closes active workspace, flushes state, purges preview cache. |
| `GET` | `/workspace/status` | None | `Workspace` | Returns active workspace state machine status and timestamps. |
| `POST` | `/workspace/index` | `{ force?: boolean }` | `{ symbolsIndexed: number, filesScanned: number, timestamp: string }` | Forces full AST scan and dependency graph re-index. |
| `GET` | `/workspace/symbols` | Query: `?kind=&search=` | `SymbolNode[]` | Queries symbol table from SQLite graph. Filters by `class`, `function`, `variable`, `import`, `export`. |
| `WS` | `/chat/stream` | `{ prompt: string, sessionId?: string, fileReferences?: string[] }` | Streamed tokens & previews | Bidirectional WebSocket streaming LLM reasoning, code deltas, and preview markers. |
| `POST` | `/chat/stream` | `{ prompt: string, sessionId?: string, fileReferences?: string[] }` | SSE text chunks | HTTP streaming fallback for chat completions. |
| `GET` | `/session/history` | Query: `?sessionId=` | `Session` | Retrieves message turns and referenced entities for active/specified session. |
| `POST` | `/edit/preview` | `{ filePath: string, operation: string, content?: string }` | `EditPreview` | Computes unified diff preview without writing to disk. Error: `PATH_TRAVERSAL`, `IS_DIRECTORY`. |
| `POST` | `/edit/apply` | `{ previewId: string }` | `{ filePath: string, applied: boolean }` | Applies previously previewed diff to disk. Error: `PREVIEW_EXPIRED`, `PREVIEW_NOT_FOUND`. |
| `GET` | `/git/status` | None | `{ branch: string, clean: boolean, modified: string[], added: string[], deleted: string[], untracked: string[] }` | Queries git repository status. Error: `NOT_A_GIT_REPO`. |
| `POST` | `/git/commit` | `{ message: string, files?: string[] }` | `{ commitHash: string, message: string }` | Stages files and commits with verified message. Error: `GIT_COMMIT_FAILED`. |
| `GET` | `/config` | None | `ConfigData` | Reads effective config (model, loopback host, hasApiKey flag). API key is masked. |
| `POST` | `/config` | `{ ...updates }` | `ConfigData` | Updates workspace or global configuration settings. |

### Electron IPC Channels
- `dialog:openDirectory`: Native OS folder picker, returns chosen absolute path string or null.
- `engine:getLoopbackPort`: Returns negotiated loopback port (default 8000).

---

## 5. Data Types & Schemas (`SPEC.md §9`)

```typescript
interface Workspace {
  id: string;
  rootPath: string;
  state: "UNOPENED" | "OPENING" | "INDEXING" | "READY" | "RE-INDEXING" | "ERROR" | "CLOSED";
  lastIndexedAt: string | null; // ISO 8601 string
}

interface Session {
  id: string;
  workspaceId: string;
  createdAt: string;
  messages: Message[];
}

interface Message {
  id: string;
  sessionId: string;
  role: "user" | "assistant" | "system";
  content: string;
  fileReferences?: string[]; // Relative to workspace root
  createdAt: string;
}

interface SymbolNode {
  id: string;
  workspaceId: string;
  filePath: string;
  kind: "class" | "function" | "variable" | "import" | "export";
  name: string;
  dependsOn: string[]; // Target SymbolNode IDs
}

interface EditPreview {
  id: string;
  filePath: string;
  operation: "insert" | "replace" | "delete" | "rename" | "move";
  diff: string; // Unified diff text
  requiresApproval: true; // Invariant: always true in V1
}
```

---

## 6. Features Discovered & Specification Inventory Matrix

| # | Category | Feature | Description | Inputs | Outputs | Error Behavior | Discovered Via |
|---|----------|---------|-------------|--------|---------|----------------|----------------|
| 1 | **Desktop Shell** | Process Lifecycle Manager | Electron spawns, monitors, and terminates FastAPI engine sidecar on 127.0.0.1. | App launch / exit | Sidecar child process | Surfaces "Engine failed to start" on timeout | `SPEC.md §1`, `GEMINI.md §3` |
| 2 | **Desktop Shell** | Native Directory Picker | Safe OS directory selection via IPC context bridge without direct Python execution. | User click | Absolute directory path | Returns null if cancelled | `SPEC.md §1`, `IMPLEMENTATION.md Phase 1` |
| 3 | **UI / Shell** | System A App Shell | Dark theme desktop UI with sidebar, header, chat area, semantic radii, and surface ladder. | UI events | Styled DOM elements | Graceful responsive degradation (640px) | `GEMINI.md §10.1` |
| 4 | **UI / Shell** | System B Document Surface | Flat printed paper-and-ink styling with 2px borders and 6px offset shadow for diffs and graph. | Preview & Graph data | High-contrast monospace view | Isolated namespacing (`.doc-surface`) | `GEMINI.md §10.2` |
| 5 | **Workspace** | Workspace State Machine | Manages lifecycle states: UNOPENED, OPENING, INDEXING, READY, RE-INDEXING, ERROR, CLOSED. | Open, close, re-index | Updated Workspace record | Moves to ERROR on unreadable path/failure | `SPEC.md §2`, `IMPLEMENTATION.md Phase 2` |
| 6 | **Workspace** | Persistent Projects Grid | Multi-workspace retention with project cards, search, sort, and auto-reconnect on startup. | Workspace metadata | Rendered card grid | Cleans invalid workspaces gracefully | `Final Year Project Memory/Content/progress.md` |
| 7 | **Workspace** | Project Detail View | Breadcrumb navigation, project overview, centered prompt card, and project chat list. | Selected workspace | Project dashboard | Fallback to Projects grid if missing | `Final Year Project Memory/Content/progress.md` |
| 8 | **Workspace** | Create Project Modal | Multi-field project setup ("What are you working on?", "What are you trying to achieve?"). | User input & path | Created workspace record | Validates directory existence | `Final Year Project Memory/Content/progress.md` |
| 9 | **Chat** | Bidirectional Streaming | WebSocket token streaming with fallback to chunked HTTP POST streaming. | User prompt & session | Streamed tokens & previews | Normalizes errors to ApiResponse format | `SPEC.md §8`, `FEATURES.md §4` |
| 10 | **Chat** | Markdown Renderer | Custom markdown parser with syntax-highlighted code blocks, badges, and copy buttons. | Raw markdown string | Formatted React elements | Fallback to plain text on parse error | `GEMINI.md §10.1`, `FEATURES.md §4` |
| 11 | **Chat** | Streaming Visuals | Thinking dots-loader during reasoning, blinking cursor during token emission. | Stream state events | Animated DOM state | Cleans up on stream close | `Final Year Project Memory/Content/progress.md` |
| 12 | **Chat** | Message Actions & Toasts | Copy to clipboard, thumbs up/down, retry prompt, and auto-dismissing toast notifications. | Click events | Clipboard write / toast | Toast auto-dismisses after 4s | `GEMINI.md §10.1`, `progress.md` |
| 13 | **Chat** | AI Title Generation | Automatically generates 3-4 word concise chat titles on first query. | Initial prompt text | Short session title | Fallbacks to prompt slice on model error | `Final Year Project Memory/Content/progress.md` |
| 14 | **Chat** | Context Menu & Flyouts | Flyout on chat items: Pin (P), Rename (R), Change Project (>), Remove, Delete (D). | Hover & click | Updated session state | Resets active chat if viewed chat deleted | `Final Year Project Memory/Content/progress.md` |
| 15 | **RIE** | Repository Scanner | Detects languages, package managers, build tools, frameworks, and architecture patterns. | Workspace root | Detected tech stack metadata | Warns on missing or unrecognized tooling | `SPEC.md §4`, `FEATURES.md §5` |
| 16 | **RIE** | Tree-sitter AST Parser | Multi-language syntax parsing into AST representations for symbol mapping. | Source code files | AST node representations | Skips unparseable / binary files | `SPEC.md §4`, `IMPLEMENTATION.md Phase 3` |
| 17 | **RIE** | Symbol Extraction | Extracts classes, functions, methods, top-level constants/variables, imports, and exports. | AST nodes | `SymbolNode` records | Deduplicates duplicate symbols | `SPEC.md §4`, `decisions.md §5` |
| 18 | **RIE** | Dependency Graph Builder | Maps call hierarchies and import/export links into SQLite `dependsOn` relationships. | Extracted symbols | Queryable graph edges | Cyclic link guards prevent infinite recursion | `SPEC.md §4`, `FEATURES.md §6` |
| 19 | **RIE** | Incremental Re-indexer | File-watcher detects changes and updates only modified files in SQLite. | File change event | Incremental DB update | Rate-limits to avoid watcher thrashing | `SPEC.md §4`, `GEMINI.md §6` |
| 20 | **Graph** | Symbol Graph Queries | Query symbols by kind (`class`, `function`, `variable`, etc.) or search string. | Query params | Filtered `SymbolNode[]` | Returns empty array if no match | `SPEC.md §9`, `decisions.md §5` |
| 21 | **Graph** | Knowledge Graph Explorer | System B interactive visual symbol browser with kind filter buttons and search. | User filter clicks | Filtered symbol cards | Shows empty state if zero symbols | `progress.md`, `GEMINI.md §10.2` |
| 22 | **Context Engine** | Minimal Context Assembly | Assembles high-signal context from graph, memory, and git, staying under token ceiling. | Task prompt | Assembled context payload | Falls back to last-known-good on re-index | `SPEC.md §5`, `FEATURES.md §7` |
| 23 | **Agent Runtime** | Multi-Agent Coordination | Coordinates Planner → Coder → Reviewer chain via LangGraph. | Assembled context | Agent execution plan | Fails safely with structured ApiResponse | `SPEC.md §6`, `FEATURES.md §8` |
| 24 | **Agent Runtime** | Approval Checkpoint | Enforces human approval before any filesystem write or git mutation. | Proposed change | Execution pause | Blocks execution until explicit approval | `SPEC.md §6`, `GEMINI.md §3` |
| 25 | **Tool Runtime** | Unified Diff Generator | Computes unified diff preview with addition/deletion markings and line numbers. | File + new content | `EditPreview` object | Line-delimited diffs; rejects binary edits | `SPEC.md §7`, `decisions.md §5` |
| 26 | **Tool Runtime** | Diff Viewer & Multi-Queue | System B viewer rendering diffs with sequential multi-file queue accept/reject controls. | `EditPreview` queue | Interactive diff UI | Empty state when queue is cleared | `progress.md`, `GEMINI.md §10.2` |
| 27 | **Tool Runtime** | Preview-Gated Apply | Writes approved changes to disk only with valid, unexpired preview ID. | Preview ID | File written to disk | Rejects `PREVIEW_EXPIRED` or `NOT_FOUND` | `SPEC.md §7`, `GEMINI.md §3` |
| 28 | **Tool Runtime** | Workspace Path Guard | Confines file operations to active workspace; guards against Windows traversal (`/` -> `C:\`). | Target file path | Normalized safe path | Rejects `PATH_TRAVERSAL` outright | `SPEC.md §10`, `decisions.md §5` |
| 29 | **Tool Runtime** | File Deletion Support | Safely deletes target file when preview operation is `delete`. | Delete preview ID | File removed from disk | Fails safely if file already removed | `decisions.md §5`, `progress.md` |
| 30 | **Git Integration** | Working Tree Status | Inspects git working directory, returning branch, clean status, and changed files. | Workspace path | Git status model | Returns structured error if not a git repo | `SPEC.md §8`, `FEATURES.md §12` |
| 31 | **Git Integration** | Safe Commit Operation | Stages approved files and executes commit with developer message. | Commit message | Commit hash & status | Returns stderr in `error.detail` on failure | `SPEC.md §8`, `progress.md` |
| 32 | **Git Integration** | Git Management Panel | System A UI panel displaying modified/added/deleted files with commit action button. | User commit clicks | Updated git status | Button acts as explicit human gate | `progress.md`, `GEMINI.md §3` |
| 33 | **LLM Integration** | Nemotron Build API Client | Connects to NVIDIA Build API chat completions endpoint using OpenAI-compatible client. | Model prompts | Token stream | Retries on network backoff / error | `SPEC.md §1`, `GEMINI.md §3` |
| 34 | **LLM Integration** | Thinking Token Parsing | Extracts reasoning chunks from `delta.reasoning_content` and tokens from `delta.content`. | Raw stream chunks | Clean stream text | Guarantees continuous token flow | `progress.md (2026-09-10)` |
| 35 | **LLM Integration** | Template Kwargs Retry | Handles model rejection of `chat_template_kwargs` by retrying without thinking flags. | HTTP 400 Bad Request | Successful completion | Prevents stream starvation | `progress.md (2026-09-10)` |
| 36 | **Memory** | Session History Persistence | Stores conversation turns and referenced symbols in SQLite per session. | Chat messages | Persisted DB records | Restores prior chat on workspace open | `SPEC.md §3`, `FEATURES.md §14` |
| 37 | **Memory** | Project Memory Persistence | Stores project conventions, architectural decisions, and preferred libraries. | Conventions / rules | Persisted workspace memory | Applies across future sessions | `SPEC.md §3`, `FEATURES.md §14` |
| 38 | **Config** | Settings & Invariant View | Reads merged configuration and verifies platform guardrails (loopback, sole provider). | Settings open | Read-only diagnostics | Masks API keys; zero editing from UI | `GEMINI.md §3`, `progress.md` |
| 39 | **Doc Generator** | Basic Documentation | Generates README, inline code comments, and basic architecture summaries. | Code context | Generated markdown | Grounded in real AST symbols | `FEATURES.md §13`, `README.md` |
| 40 | **Dev Tooling** | Graphify Integration | Builds dev-side AST knowledge graph in `graphify-out/` and checks commit staleness. | Source repository | Graph JSON & reports | Auto-runs on git commit divergence | `GEMINI.md §0.1 & §9` |
| 41 | **Dev Tooling** | Obsidian Memory Vault | Maintains project memory vault in `Final Year Project Memory/Content/`. | Design decisions & progress | Synced vault docs | Append-only logs preserve history | `GEMINI.md §0.2 & §11` |
| 42 | **Dev Tooling** | Custom Slash Command `/acp` | Auto-stages `git add .`, commits concise 6-7 word imperative message, pushes upstream. | User command `/acp` | Git commit & push | Halts if clean; never force-pushes | `GEMINI.md §8` |

---

## 7. Edge Cases & Observed System Behaviors

| # | Feature / Boundary | Input / Trigger Condition | Observed / Documented System Behavior |
|---|--------------------|---------------------------|---------------------------------------|
| 1 | `POST /workspace/open` | Non-existent or unreadable filesystem path. | Rejects with structured `ApiResponse` (`success: false`, `error: { code: "INVALID_PATH" }`). UI displays error message without crash. |
| 2 | `POST /edit/preview` | File path outside active workspace `rootPath`. | Rejects outright with `PATH_TRAVERSAL` error code; blocks path traversal attempts. |
| 3 | `POST /edit/preview` | Leading slash on Windows relative path (e.g. `/app/main.js`). | Strips leading slash to prevent Windows resolving path against root drive (`C:\`). |
| 4 | `POST /edit/preview` | Path resolves to an existing directory instead of a file. | Rejects with `IS_DIRECTORY` error; diff generator requires regular file targets. |
| 5 | `POST /edit/apply` | Preview ID older than 1 hour TTL. | Rejects with `PREVIEW_EXPIRED`. Forces agent or user to regenerate diff preview before applying. |
| 6 | `POST /edit/apply` | Unknown, missing, or already applied preview ID. | Rejects with `PREVIEW_NOT_FOUND`. Prevents blind writes or repeated application. |
| 7 | Sidecar Bootstrap | FastAPI engine fails to launch or loopback port occupied. | Electron startup health-check timer expires; renderer renders clear "Engine failed to start" screen. |
| 8 | `WS /chat/stream` | WebSocket connection fails or times out. | Frontend chat service immediately falls back to chunked HTTP POST streaming (`POST /chat/stream`). |
| 9 | Nemotron Model Streaming | Model emits reasoning tokens in `delta.reasoning_content`. | Stream parser extracts tokens from both `content` and `reasoning_content`, preventing empty streaming pauses. |
| 10 | Nemotron API Request | Model returns 400 Bad Request due to `chat_template_kwargs`. | Client intercepts 400, automatically strips `chat_template_kwargs`, and retries request cleanly. |
| 11 | Scanner Directory Walk | Codebase contains cyclic directory symlinks. | Scanner tracks visited real paths; ignores cyclic links to prevent infinite recursion and stack overflows. |
| 12 | SQLite Symbol Indexing | Duplicate symbol names or identical method names across files. | SQLite uses composite unique keys (`workspace_id`, `file_path`, `name`, `kind`) and `INSERT OR REPLACE` to prevent `IntegrityError`. |
| 13 | SQLite Relational Integrity | Inserting message turns or symbols before workspace/session exists. | Database layer executes workspace and session upserts prior to child insertions, preventing `FOREIGN KEY` failures. |
| 14 | `POST /git/commit` | Git commit attempted when working tree has zero staged/modified files. | Captures git status/stderr, returns clean `ApiResponse` explaining working directory is clean. |
| 15 | Active Chat Deletion | User deletes the chat session currently open in the chat area. | `App.jsx` resets `selectedChat` to null and clears active message list, returning smoothly to Welcome screen. |
| 16 | Multi-File Diff Queue | Diff queue contains preview object with undefined diff text. | Diff viewer guards against null pointer crash, displaying safe placeholder or advancing to next item. |
| 17 | Environment Config | `.env` missing `NEMOTRON_API_KEY` or `NVIDIA_API_KEY`. | Engine startup or config query returns `hasApiKey: false`; settings inspector warns user of missing key. |

---

## 8. Version Roadmap (V1 Core vs V2 Advanced vs V3 Enterprise)

```
┌────────────────────────────────────────────────────────────────────────┐
│ V1 — Core MVP (Current Target)                                         │
│ • Desktop App Shell (Electron + React/Vite)                            │
│ • FastAPI Sidecar Engine on 127.0.0.1                                  │
│ • Workspace Manager & State Machine                                    │
│ • Repository Intelligence Engine (Tree-sitter AST)                     │
│ • SQLite Semantic Knowledge Graph                                      │
│ • Context Engine (Minimal context assembly)                            │
│ • Minimal Agent Runtime (Planner → Coder → Reviewer via LangGraph)     │
│ • Tool Runtime (Filesystem, Terminal, Git, Search)                     │
│ • Diff-Before-Apply Editing Protocol                                   │
│ • NVIDIA Nemotron Build API Integration                                │
│ • Git Status & Commit native panels                                    │
│ • Session & Project Memory Persistence                                 │
└───────────────────────────────────┬────────────────────────────────────┘
                                    │
                                    ▼
┌────────────────────────────────────────────────────────────────────────┐
│ V2 — Advanced Tier (Post-MVP)                                          │
│ • Full Multi-Agent Expansion (Architect, Tester, Debugger, Auditor)    │
│ • Extensible Skills System (/architect, /reviewer, /security, etc.)   │
│ • Testing Automation (Unit, integration, E2E test generation)          │
│ • Security Analysis (Secrets, injection, CVE detection)               │
│ • Multi-File Refactoring Engine (Across symbol dependency graph)       │
│ • Third-Party Plugin SDK (Custom tools, retrievers, languages)         │
│ • Greenfield Project Generation (Empty folder → full scaffold)         │
│ • Advanced Documentation (API specs, Mermaid architecture diagrams)   │
└───────────────────────────────────┬────────────────────────────────────┘
                                    │
                                    ▼
┌────────────────────────────────────────────────────────────────────────┐
│ V3 — Enterprise & Cloud Tier (Future Roadmap)                          │
│ • Cloud Synchronization & Multi-User Team Project Memory               │
│ • Multi-Provider LLM Support (OpenAI, Anthropic, Google, Ollama)       │
│ • Enterprise Multi-Seat Governance, SSO, Compliance                    │
│ • IDE Companion Extensions (VS Code, JetBrains, Neovim)                │
│ • CI/CD Autonomous Agents (GitHub Actions, Jira, Slack, Linear)        │
│ • Distributed / Remote Agent Execution & Local GPU Acceleration        │
│ • Live Collaborative Multi-User Sessions                               │
│ • Repository Analytics & Architecture Health Dashboards                │
└────────────────────────────────────────────────────────────────────────┘
```

---

## 9. Verification & Completeness Ledger

- **Authoritative Documents Audited:**
  - `docs/PRD.md` — Complete
  - `docs/PROJECT.md` — Complete
  - `docs/FEATURES.md` — Complete
  - `docs/SPEC.md` — Complete
  - `docs/IMPLEMENTATION.md` — Complete
  - `GEMINI.md` — Complete
  - `README.md` — Complete
  - `Final Year Project Memory/Content/` — Complete
- **Total Features Mapped:** 42 distinct features across 16 categories
- **Total Edge Cases Documented:** 17 verified operational failure modes
- **Specification Version:** `spec-v1.0.0` declared across all schemas.
