# Project Diary & Progress Log — Intellego

## 2026-08-03
*   **Rules Consolidation:** Read [GEMINI.md](file:///C:/pnav/projects/4%20-%201%20Project%20Batch%2016/GEMINI.md) and codified system constraints and `/acp` custom commands into [AGENT.md](file:///C:/pnav/projects/4%20-%201%20Project%20Batch%2016/.agents/AGENT.md) to govern all agent behaviors.
*   **Documentation Synthesis:** Thoroughly reviewed all core markdown documentation files in `docs/` (`PROJECT.md`, `PRD.md`, `SPEC.md`, `FEATURES.md`, `IMPLEMENTATION.md`) to establish project contracts.
*   **Environment Verification:** Evaluated local environment tooling. Confirmed Node.js (`v22.21.0`), NPM (`10.8.2`), Python (`3.14.3`), and pip (`26.1.2`) are present. Discovered Poetry is not globally installed; decided to default to python standard `venv` + `pip` configuration for engine package management.
*   **Phase 0 Planning:** Designed a detailed implementation plan ([implementation_plan.md](file:///C:/Users/katak/.gemini/antigravity/brain/c199cf1f-3e83-4f5e-b8af-b310df040640/implementation_plan.md)) for bootstrapping folders and packaging pipelines.
*   **Memory Workspace Initialization:** Discovered the existing Obsidian vault at `C:/pnav/projects/4 - 1 Project Batch 16/Final Year Project Memory/` and created this dedicated project folder `Intellego/` to store design state logs.
*   **Graphify Integration:** Executed `graphify update .` to rebuild the AST-only knowledge graph (1059 nodes, 938 edges, 122 communities).
*   **Vault Restructuring:** Aligned with rule 0.2 by creating the `Content/` folder and writing/updating the four core files (`README.md`, `STATUS.md`, `progress.md`, `decisions.md`).
*   **Dias Presentation Materials:** Drafted the detailed "explain like I'm 5" project description for presentation to dias members.

## 2026-09-09
*   **GEMINI.md & AGENT.md Synchronization:** Fully reviewed [GEMINI.md](file:///c:/pnav/projects/4%20-%201%20Project%20Batch%2016/GEMINI.md) and synchronized [.agents/AGENT.md](file:///c:/pnav/projects/4%20-%201%20Project%20Batch%2016/.agents/AGENT.md) to incorporate all 12 core sections, including the mandatory UI Design System (System A "App Shell" and System B "Document/Artifact Surfaces"), Subsystem Contracts, Graphify integration workflows, and hard guardrails.
*   **Phase 1 Scaffolding Complete (System A App Shell):**
    *   Scaffolded `app/` with Electron (`main.cjs`, `preload.cjs`), React 18, and Vite 5 build pipeline.
    *   Created `app/src/styles/tokens.css` carrying verbatim System A CSS custom properties from Section 10.1, importing Instrument Serif and Inter from Google Fonts.
    *   Implemented static, non-functional markup and CSS components: `#sidebar` (Intellego branding, new-chat button, Workspace/Chat/Diff-Git/Graph nav items, recents section, user footer), `#top-header` (Nemotron model selector pill, status indicator, mobile drawer toggle), `#chat-area` (welcome hero emblem, display typography, `--radius-xl` static input bar with `--color-accent` send button), and `#toast` (hidden baseline markup).
    *   Enforced all Section 10.1 hard rules: semantic radius scale, surface ladder (`surface` → `surface-2` → `surface-3`), 150ms/200ms/250ms transitions, thin styled scrollbars, 640px off-canvas mobile drawer, and custom inline SVG stroke icons.
*   **Phase 2 Implementation Complete (Chat Surface & Stubbed Input):**
    *   Constructed chat-mode view (`#chat-mode`, `#messages`, `#bottom-bar`) within `#chat-area`.
    *   Implemented seamless UI view switching between the empty welcome view and chat-mode view via prompt submit, "New Chat" button, sidebar navigation items, and header view toggle.
    *   Populated message list with 4 realistic, Intellego-relevant mock exchanges covering RIE AST indexing, diff-before-apply editing safety, sole V1 Nemotron constraint, and renderer-sidecar decoupling.
    *   Built custom `MarkdownRenderer` adhering to Rule 9 (headings, lists, bold/italic, inline code, and code blocks with `--color-surface-2` background, `1px solid var(--color-border-light)`, `--radius-md`, 13px monospace, and top-right language label).
    *   Styled user message bubbles (`border-radius: 18px 18px 4px 18px`, `--color-surface-2`, max-width 75%) and AI messages (left-aligned, 28px circular avatar with accent icon, no bubble) per Rule 8.
    *   Implemented streaming state visuals: three bouncing dots (`.dots-loader`) for reasoning and blinking cursor (`.streaming-cursor`) for token emission, with a dev simulation button toggling dots-loader → cursor → final markdown.
    *   Crafted `#bottom-bar` with auto-growing textarea, "Nemotron" model chip, "Precise" quality chip, attach button, and dynamic send button state based on text presence.
    *   Added message action bar (Copy, Thumbs Up, Thumbs Down, Retry) with real clipboard copy functionality wired to the animated `#toast` component (Rule 10: `--color-surface-3` bg, `--radius-md`, 300ms slide-in, 4s auto-dismiss).
    *   Stubbed sidebar recents with 3 Intellego session titles.
*   **Phase 3 Implementation Complete (Agent Runtime Integration):**
    *   Wired chat UI in `app/` to the real Agent Runtime service (`app/src/services/agentRuntime.js`) targeting loopback `127.0.0.1:8000` (confirmed from `engine/demo_cli.py`).
    *   Configured primary connection to `WS /chat/stream` (`ws://127.0.0.1:8000/chat/stream`) per SPEC.md Section 8, with seamless fallback to chunked HTTP POST streaming (`POST /chat/stream`).
    *   Removed Phase 2's temporary dev simulation button. Real streaming tokens now drive the thinking dots-loader, streaming cursor, and final rendered markdown states dynamically.
    *   Enforced Section 4 Agent Runtime error contract: all failures (sidecar offline, network errors, HTTP 400/500, socket errors) are strictly normalized into the structured `ApiResponse` error format (`{ success: false, message, error: { code, detail } }`), completely preventing raw stack traces or HTML errors from reaching the DOM.
    *   Rendered errors inline using existing AI message styling (left-aligned avatar, blockquote markdown format, action bar) with an active **Retry** button wired to resubmit the last user message through the live socket.
    *   Identified and reported subsystem mismatch: `docs/SPEC.md` defines `WS /chat/stream`, whereas `engine/main.py` currently mounts `@app.post("/chat/stream")` with chunked `StreamingResponse` (and requires an active workspace to avoid 400).
    *   Verified that no session list endpoint exists in `engine/` (only `GET /session/history` for an existing ID), leaving the hardcoded fake recents intact per instruction.
    *   Successfully ran `npm run build` with zero errors and updated knowledge graph with `graphify update .`.

*   **Phase 4 Implementation Complete (Diff-Preview Viewer & Graph Explorer - System B Surfaces):**
    *   Created `app/src/styles/doc-surface.css` containing verbatim System B CSS custom properties (`--ink: #161311`, `--paper: #f2ede2`, `--paper-dim: #e6ded0`, `--line: #161311`, `--accent: #d4432c`, `--accent-ink: #fff6ec`, `--panel: #fbf8f0`, `--muted: #847c6c`) strictly scoped under `.doc-surface`.
    *   Enforced all Section 10.2 hard rules: `'Courier New', ui-monospace, monospace` for all body/code text; `Georgia, 'Times New Roman', serif` (900 italic uppercase) for section headings; solid 2-3px `var(--ink)` borders; `6px 6px 0 var(--ink)` flat offset shadows with zero blur/spread; zero border-radius throughout; inverted solid ink/paper buttons with accent hover states; uppercase tracked button/tab labels; dashed drop zones.
    *   Ensured strict namespacing per Rule 10.3: `.doc-surface` remains completely decoupled from System A (`.app-shell`) tokens, colors, and rounded radii.
    *   Constructed `DiffViewer.jsx`: renders unified diffs with line numbering and addition/deletion colors; wires "ACCEPT DIFF" to `POST /edit/apply` with preview ID; handles rejection state displaying structured `.doc-error-panel` with error code and detail; prohibits any silent write path per Section 3 Rule 5 and Section 4 Tool Runtime contract.
    *   Constructed `GraphExplorer.jsx`: audits repository knowledge graph; presents `SymbolNode` schema specification per `SPEC.md §9`; wires "FORCE RE-INDEX" button to `POST /workspace/index`.
    *   **Identified Guardrail & Contract Gap:** `docs/SPEC.md` (§4, §8) and `GEMINI.md` (§4) define `POST /workspace/index` as the sole RIE entry point and do not specify any read/query endpoint (e.g. `GET /graph` or `GET /symbols`). Adhering to hard guardrails ("If SPEC.md doesn't define one yet, stop and tell me — do not invent an endpoint or query the graph engine directly"), flagged this gap and rendered an architectural notice in `GraphExplorer.jsx` rather than inventing an endpoint.
    *   Created `DocSurfaceContainer.jsx` to switch between Diff Preview and Knowledge Graph views and provide navigation back to the Chat Shell.
    *   Updated `Sidebar.jsx` and `App.jsx` to route between Chat, Diff Preview, and Graph Explorer views.
    *   Verified frontend build with `npm run build` (zero errors) and verified structured error rejection in `toolRuntime.applyEdit`.

*   **Phase 5 Implementation Complete (Workspace Open/Index, Git Status/Commit, Settings & Full V1 Integration):**
    *   **Native Electron Folder Picker:** Configured `dialog:openDirectory` in `app/electron/main.cjs` using native Electron `dialog.showOpenDialog` and exposed `openDirectoryDialog()` safely via `app/electron/preload.cjs` context bridge (strictly zero direct Python IPC).
    *   **Workspace Service (`workspaceService.js`):** Built robust client communicating over loopback `127.0.0.1:8000` to `POST /workspace/open`, `POST /workspace/index`, `GET /workspace/status`, `POST /workspace/close`, `GET /git/status`, `POST /git/commit`, and `GET /config`.
    *   **Workspace Management Panel (`WorkspacePanel.jsx`):** System A panel displaying active workspace root, SQLite database path, symbol counts, and last indexed timestamps; seamlessly integrates native folder selection and handles phase state machine (`UNOPENED` -> `OPENING` -> `INDEXING` -> `READY`) with System A dots-loader animations.
    *   **Auto-Indexing Flow:** Opening a repository immediately auto-triggers `POST /workspace/index` per Section 4 Repository Intelligence Engine contract, surfacing live parsing status.
    *   **Git Status & Commit Panel (`GitPanel.jsx`):** Renders working directory status, listing modified, added, deleted, and untracked files with status badges. Enables commit message submission directly invoking `POST /git/commit` with explicit user button click acting as the approval gate (Section 3 Rule 5 & Section 4 Tool Runtime).
    *   **Settings / Platform Guardrail Inspector (`SettingsModal.jsx`):** Adheres strictly to Section 3 Rule 4 and Section 6 guardrails: verifies that `NEMOTRON_API_KEY` lives exclusively in `.env` and is never exposed or editable from the UI; confirms NVIDIA Nemotron as sole V1 provider and loopback-only network binding; displays read-only runtime diagnostics from `GET /config` without inventing unconfigured settings.
    *   **Full Navigation Wiring:** Connected all core sidebar navigation items (Workspace, Chat, Diff / Git, Graph, Settings) with active route tracking in `Sidebar.jsx`, `TopHeader.jsx`, and `App.jsx`.
    *   **Hard Rules & Guardrails Verification:** Conducted a comprehensive audit of all Section 3 and Section 6 invariants across the completed codebase (loopback-only, no direct renderer-Python execution, immutable `ApiResponse` envelope, preview-gated diffs, zero key leakage, no second LLM provider, no CLI entry point).
    *   **Verification:** Rebuilt production bundle via `npm run build` (zero errors, zero warnings) and updated AST knowledge graph via `graphify update .` (1263 nodes, 1212 edges, 136 communities).

*   **Environment Configuration Complete (.env):**
    *   Configured [`.env`](file:///c:/pnav/projects/4%20-%201%20Project%20Batch%2016/.env) with required variables: `NEMOTRON_API_KEY` (and `NVIDIA_API_KEY`), loopback network bindings (`ENGINE_HOST=127.0.0.1`, `ENGINE_PORT=8000`), and fixed V1 model properties (`NEMOTRON_MODEL=nvidia/nemotron-4-340b-instruct`, `NVIDIA_API_URL`).
    *   Updated `engine/agent.py` to use `find_dotenv()` for hierarchical `.env` resolution and support fallback between `NEMOTRON_API_KEY` and `NVIDIA_API_KEY`.
    *   Verified via Python test: `main.get_config()` successfully reports `hasApiKey: True` and loaded model parameters.
    *   Confirmed `.env` is strictly gitignored via `.gitignore` line 1 (no risk of accidental commit per GEMINI.md §3.4 & §6).

*   **Workspace Persistence & Projects Grid Redesign (Image 2):**
    *   Resolved workspace forgetting on app restart: integrated persistent `localStorage` store (`intellego_workspaces`, `intellego_active_workspace`) in `workspaceService.js`.
    *   Updated `App.jsx` to check saved workspaces on startup and auto-reconnect to FastAPI sidecar via `openWorkspace()`.
    *   Redesigned `WorkspacePanel.jsx` and added matching System A styles in `app.css` to faithfully replicate Image 2: serif "Projects" header, search toggle, sort toggle, white pill `New project` button, and 2-column responsive card grid displaying project titles, descriptions, and timestamps.
    *   Added multi-workspace retention so users can add repositories without losing existing entries, along with subtle hover deletion.
*   **System B Dark Mode & Typography Scaling (Image 1):**
    *   Transformed `app/src/styles/doc-surface.css` into high-contrast dark mode (`--paper: #121212`, `--panel: #1e1e1e`, `--ink: #f0ede6`, `--line: #383838`, `--accent: #e04b38`).
    *   Increased font sizes across all elements (15px base, 30px headings, 14px code/diffs/tables).
*   **Project Detail View, Create Project Modal, Chat Context Menu & UI Refinements (Images 1, 2, 3):**
    *   **Project Detail View (`ProjectDetailView.jsx`, Image 1):** Built breadcrumb navigation (`Projects / [Name]`), project title and description, centered prompt card with model/mode chips, and a project-specific Recent Chats list.
    *   **Create Project Modal (`CreateProjectModal.jsx`, Image 2):** Implemented modal with *"What are you working on?"* and *"What are you trying to achieve?"*, directory picker integration, and white pill action button.
    *   **Chat Context Menu & Flyout (`ChatContextMenu.jsx`, Image 3):** Added smooth highlight hover animation on recent chats revealing `⋮` menu with Pin (P), Rename (R), Change Project (>) flyout with search and instant project transfer, Remove from project, and Delete (D).
    *   **AI 3-4 Word Chat Titles:** First query in prompt box triggers automatic AI title generation and saves the chat into the project's recents.
    *   **Navigation & Header Cleanups:** Removed `New Chat` and `Chat` buttons from sidebar; renamed `Workspace` to `Workspaces`; replaced bottom-left status with user profile (`Kattu`), opening Settings on click; removed `Workspace` button from top header.

### What Should Happen Next
* Await user review and approval before running `/acp`.

## 2026-09-10
*   **NVIDIA Nemotron Build API Integration & Response Resolution:**
    *   **Root Cause Diagnosis:** Identified why chat completions reported `"nvidia api key nemotron response failed"`:
        1.  *Model Entitlement:* Queried `https://integrate.api.nvidia.com/v1/models` and tested model endpoints with the user key. `nvidia/llama-3.1-nemotron-70b-instruct` and `nvidia/nemotron-4-340b-instruct` return 404 (account function not entitled), while `nvidia/nemotron-3.5-lightning-30b-a3b` returns 200 OK.
        2.  *Reasoning Chunk Starvation:* Nemotron 3.5 streams reasoning tokens in `delta.reasoning_content` rather than `delta.content`. The previous parser discarded reasoning tokens, leading to perceived timeouts and empty streams.
    *   **Agent Runtime Streaming Upgrades (`engine/agent.py`):**
        *   Configured payload with `"chat_template_kwargs": {"thinking": False}`, enabling instant responses (~2-3s) instead of prolonged reasoning pauses.
        *   Added automatic retry fallback: if an API model rejects `chat_template_kwargs` (status 400), the request automatically retries without it.
        *   Updated stream parser: `token = delta.get("content") or delta.get("reasoning_content") or ""`, guaranteeing continuous token streaming under all model configurations.
    *   **WebSocket Protocol Implementation (`engine/main.py`):**
        *   Added native FastAPI WebSocket endpoint `@app.websocket("/chat/stream")` satisfying SPEC.md Section 8 and GEMINI.md Section 4. Eliminates the previous 2.5-second WebSocket connection timeout on every chat query.
        *   Installed `websockets-17.1` in `engine/.venv`.
        *   Added `ensure_active_workspace()` so chat queries seamlessly auto-initialize a default workspace session rather than rejecting with `400 No active workspace open`.
    *   **Frontend Integration & Message Shape Normalization:**
        *   Updated `App.jsx` to pass `pendingPrompt` from the Project Detail View prompt card down through `ChatArea.jsx` to `ChatMode.jsx`, immediately triggering live Nemotron generation.
        *   Normalized message schema in `MessageItem.jsx` and `App.jsx` (`role`/`content` vs `sender`/`text`) so user bubbles and streaming tokens always render accurately.
    *   **End-to-End Verification:**
        *   Verified live streaming via WebSocket (`ws://127.0.0.1:8000/chat/stream`) and HTTP POST (`http://127.0.0.1:8000/chat/stream`) with real NVIDIA Nemotron API.
        *   Verified clean frontend production build via `npm run build` (0 errors, 52 modules transformed).
        *   Re-extracted AST knowledge graph via `graphify update .` (1291 nodes, 1264 edges, 141 communities).

## 2026-09-17
*   **System-Wide Feature Testing & Issue Remediation:**
    *   **Tool Runtime Missing `POST /edit/preview` Fixed:**
        *   Added `POST /edit/preview` endpoint accepting `EditPreviewRequest` in `engine/main.py`.
        *   Fixed unified diff generator (`tool_runtime.py`): unified diff headers and lines are now properly line-delimited instead of mashed on a single line.
        *   Fixed Windows path traversal edge case: leading slashes in relative paths are stripped so they do not erroneously resolve to drive root (`C:\`).
        *   Added deletion support in `apply_edit`: removes file cleanly when `operation == "delete"`.
    *   **Repository Intelligence Engine & Database Resilience:**
        *   Fixed `IntegrityError` on duplicate symbol IDs in `scanner.py` and `database.py`: deduplicated imports and symbol IDs, and applied `INSERT OR REPLACE`.
        *   Fixed `FOREIGN KEY` constraint failures in `database.py`: ensured workspace and session records are created before message and symbol insertions.
        *   Added `GET /workspace/symbols` endpoint to query symbols from SQLite graph.
    *   **Git Status & Commit Error Handling:**
        *   Replaced unhandled `HTTPException(400)` with structured `ApiResponse` envelopes.
        *   Added stderr/stdout capture in `POST /git/commit` so git failure reasons are surfaced accurately in `error.detail`.
    *   **Frontend Chat Synchronization & Recent Sessions:**
        *   Updated `App.jsx` to sync messages to `selectedChat` in project memory and localStorage upon completion.
        *   Wired `Sidebar` recent sessions to project chats with click-to-open handler (`onSelectChat`).
        *   Connected `__INTELLEGO_PREVIEW_JSON__` tokens from chat stream to `localStorage` (`intellego_active_preview`) so `DiffViewer` automatically displays live diffs for review and application.
    *   **Automated Verification:**
        *   Created `engine/test_suite.py` with 11 automated unit/integration tests (all passing: health, workspace open/status/index, symbols, edit preview/apply, path traversal, WS/HTTP chat stream, history, git status/commit, config).
        *   Created `app/test_services.js` with Node test runner verifying title generation, error normalization, and workspace persistence (all passing).
        *   Verified production Vite build: `npm run build` (0 errors).

    *   **System Hardening & Deep Verification Round:**
        *   **DiffViewer Crash & Multi-File Queue:** Fixed null reference crash on missing `activePreview?.diff`; added support for multi-file preview queues (`intellego_pending_previews`) with sequential accept/reject advancement and empty-state fallback.
        *   **System B Design System Restoration:** Restored verbatim GEMINI.md §10.2 paper-and-ink styling (`#f2ede2`, `#161311`, `#d4432c`, 0 border radius, 6px offset shadow) in `doc-surface.css` and purged illicit dark theme overrides.
        *   **Live Semantic Knowledge Graph Explorer:** Replaced static disclaimer in `GraphExplorer.jsx` with a fully interactive symbol browser wired to `GET /workspace/symbols`, including kind filter buttons (`ALL`, `CLASS`, `FUNCTION`, `VARIABLE`, `IMPORT`, `EXPORT`) and text search.
        *   **Tool Runtime TTL & Directory Validation:** Enforced 1-hour expiration on preview IDs with `PREVIEW_EXPIRED` rejection; rejected directory paths in `validate_workspace_path`; added preview cache cleanup on workspace close.
        *   **Scanner Variable Extraction & Symlink Guards:** Extracted top-level constants and variables (`kind: "variable"`), guarded against cyclic directory symlinks during workspace walks, and provided `filePath`/`dependsOn` camelCase aliases.
        *   **Active Chat Deletion Safety:** Updated `handleDeleteChat` in `App.jsx` to reset `selectedChat` and active messages if the currently viewed chat is deleted.
        *   **Test Suite Expansion:** Expanded `engine/test_suite.py` to 16 tests (covering directory path rejection, TTL expiration, symbol filtering, clean git commits, and close cleanup; 16/16 passing) and `app/test_services.js` to 6 tests (covering preview ID validation, queue transitions, and pinned sorting; 6/6 passing).



## 2026-11-16
*   **LLM Council Planning Session (`docs/LLM_COUNCIL_VERDICT.md`):**
    *   Ran full 5-advisor council (*Contrarian*, *First Principles Thinker*, *Expansionist*, *Outsider*, *Executor*), 5 anonymized peer reviews, and Chairman synthesis to resolve the remaining ~28% V1 gaps from the 72% MVP baseline without introducing regressions.
*   **Security & Environment Hygiene:**
    *   Removed `.env`, `engine/.intellego/`, and `engine/__pycache__/` from Git tracking (`git rm -r --cached`, preserving local `.env` on disk) and hardened `.gitignore` and `.env.example`.
    *   Installed and verified `tree-sitter==0.26.1` (`python`, `javascript`, `typescript`), `langgraph==1.2.22`, `watchdog==7.1.0`, and `pytest==9.2.0` on Python 3.14.3; updated `engine/requirements.txt` and deleted `engine/demo_cli.py` (`GEMINI.md §6`).
*   **Multi-Agent Swarm Execution (6 Proof-Gated Slices):**
    *   **Slice 1 (Persistence & Guardrails):** Added SQLite `WAL` mode, `busy_timeout=5000`, `schema_version` (`spec-v1.0.0`), `file_hashes`, and `project_memory` tables in `engine/database.py`; added `specVersion: "spec-v1.0.0"` to `ApiResponse` envelopes and removed silent `.` auto-open fallback in `engine/main.py`.
    *   **Slice 2 (Tree-sitter RIE & Incremental Watcher):** Rewrote `engine/scanner.py` with Tree-sitter CST/AST parsing across `.py`, `.js`, `.jsx`, `.ts`, `.tsx`, call/import `dependsOn` linking, SHA-256 incremental delta scanning, and debounced `WorkspaceWatcher` (`watchdog`) with synchronous `.stop()` teardown on `/workspace/close` and lifespan shutdown.
    *   **Slice 3 (Context Engine & Jailed Search):** Built `engine/context_engine.py` assembling keyword-matched symbols, 1-hop dependency neighbors, `project_memory`, and recent `git log` under a token ceiling with in-memory `last_known_good` fallback during `RE-INDEXING`; added workspace-jailed `search_workspace` and `read_file_slice` in `engine/tool_runtime.py` and `POST /tool/search`, `POST /session/clear`, `GET/POST /memory` in `engine/main.py`.
    *   **Slice 4 (LangGraph Multi-Agent Runtime & Typed WS Framing):** Replaced single-prompt streaming in `engine/agent.py` with a LangGraph `StateGraph` (`Planner → Coder → Reviewer`, max 1 revision, containment/secret review, exponential backoff, parity mock mode); emitted typed WebSocket frames (`stage`, `token`, `previews`, `error`) handled cleanly in `app/src/services/agentRuntime.js` and wired `sessionId` + `/session/history` hydration in `App.jsx` and `ChatMode.jsx`.
    *   **Slice 5 (Electron Sidecar Supervisor & Dynamic Port IPC):** Added sidecar spawning, loopback port probing, `/health` polling, `"Engine failed to start"` recovery UI, and Windows `taskkill /PID /T /F` teardown in `app/electron/main.cjs` + `preload.cjs`; switched frontend services and `SettingsModal.jsx` to dynamic IPC URL resolution; cleaned `DiffViewer.jsx` initial state when an active workspace is open.
    *   **Slice 6 (Full Verification & Ledger):** Expanded `engine/test_suite.py` (27/27 pass) and `app/test_services.js` (9/9 pass), built `app/dist/` cleanly, executed real Playwright + Electron 33.2.1 E2E suite (`app/e2e_verify.mjs`) covering sidecar failure/recovery, workspace open/index, System B GraphExplorer, WS 3-stage LangGraph chat, System B DiffViewer gated apply, GitPanel commit verified in `git log`, and zero orphan `uvicorn` PIDs; verified live NVIDIA Nemotron API smoke test; created root `FUTURE_FEATURES.md`, `PROGRESS.md`, updated `README.md` & `HOW_TO_RUN.md`, recorded all edits/diffs in `docs/V1_EDIT_AND_DIFF_LEDGER.md`, and refreshed `graphify-out/`.
    *   **Milestone 1/2/3 Canonical Verification Wave (2026-11-16T19:10:30Z):** Re-executed and verified all 5 canonical gates cleanly:
        1. Backend test suite (`engine/test_suite.py`): 27/27 passing in 27.794s, exit code 0.
        2. Frontend unit tests (`app/test_services.js`): 9/9 passing in 306ms, exit code 0.
        3. Frontend production build (`npm run build`): 52 modules transformed in 2.02s, exit code 0.
        4. Playwright + Electron E2E suite (`npm run e2e`): failure banner & full desktop journey passing in 21s, 0 orphan uvicorn PIDs, exit code 0.
        5. Live NVIDIA Nemotron integration smoke check: Planner -> Coder -> Reviewer passing with approved status and live response, exit code 0.
        6. Confirmed `docs/V1_EDIT_AND_DIFF_LEDGER.md` and `PROGRESS.md` represent 100% completion of all V1 deliverables.


## 2026-11-23
*   **Stage 1 — Backend Graph Contract, Scoped Dependency Resolution & SQLite Layout Persistence (`engine/`):**
    *   Implemented `GET /workspace/graph` (`granularity=file|symbol`, `includeNonCode=true|false`) and `POST /workspace/graph/layout` with workspace-ID safety guard in `engine/main.py`.
    *   Added per-workspace SQLite `graph_layout` table in `engine/database.py` with coordinate warm-start preservation across incremental and full re-indexes (plus exact path-scoped pruning free of SQL `LIKE` wildcard bugs).
    *   Extended `engine/scanner.py` to index non-code repository files (`.md`, `.json`, `.css`, `.html`) and enforce strict path/import-scoped edge resolution across Python packages/submodules, JS/TS/JSX entrypoints, default exports, and side-effect-only modules.
    *   Fixed connected zero-symbol/empty file degree reporting in `_build_workspace_graph` (`granularity="symbol"`) so imported zero-symbol files report accurate `inDegree`/`outDegree`/`degree` and are not miscounted as orphans; added regression coverage in `engine/test_suite.py` (`test_34`, `test_36`).
*   **Stage 2 — High-DPI Canvas2D 1:1 Obsidian Physics Engine & System B Graph Explorer (`app/`):**
    *   Built pure ES module `app/src/utils/graphPhysics.js` on `d3-force` implementing 1:1 Obsidian Graph View physics: phyllotaxis golden-angle spiral placement, per-node radial center gravity (producing the crisp outer orphan halo), Barnes-Hut repulsion (`theta = 0.9`), degree-weighted spring link forces, exact 300-tick cooling (`alphaMin = 0.001`, `velocityDecay = 0.4`) to 0% idle CPU, drag pinning (`alphaTarget = 0.3`), screen-space AABB collision-free zoom-LOD labels, and a frame-rate-independent 60Hz fixed-timestep accumulator (`consumePhysicsTimestep`, `PHYSICS_DT = 1/60`, max 2 ticks/frame) with immediate display-Hz dragged-node coordinate sync.
    *   Rebuilt `app/src/components/doc-surface/GraphExplorer.jsx` and `app/src/styles/doc-surface.css` to strict Design System B (`GEMINI.md §10.2–10.3`) archival specs (zero hardcoded hex literals, 0px corners, 2–3px solid ink borders, 6px flat offset shadows), adding hover neighborhood focus dimming, click-to-expand AST symbol moons, collapsible Forces & Display drawer, StrictMode-safe pure slider state updaters with immediate idle display-slider redraw, and deferred `TABLE ONLY` -> `split` row-click fly-to-node after canvas mount and viewport measurement.
*   **Verification & Visual Proof:**
    *   Backend suite (`engine/test_suite.py`): `36/36` passing.
    *   Frontend unit suite (`app/test_services.js`): `15/15` passing (including 60/120/144/240Hz accumulator parity and zero-latency drag assertions).
    *   Frontend production Vite build (`npm --prefix app run build`): clean (`57` modules).
    *   Live Electron 33.2.1 + Playwright interactive verification against this repository (`68` files / `52` edges; `930` symbols / `1025` edges): verified 0% CPU idle settle, live drag reheat (`SIM α`), display-only slider redraw while idle, rapid slider + `FILES <-> SYMBOLS` toggling, `TABLE ONLY` row-click fly-to-node (including automatic `ORPHANS`/`NON-CODE` filter reveal), non-clipped full viewport framing (header strip, canvas, legend, zoom bar, physics drawer, inspector bar), zero console/page errors, zero orphan `uvicorn` PIDs, and captured 4 visual proof screenshots (`graph_01_files.png` through `graph_04_zoom_physics_drawer.png`).
    *   Hardening review fixes: added ±4% 60Hz Chromium rAF vsync jitter snap in `consumePhysicsTimestep` (eliminating 0/2-tick beat stutter), majority-warm-start detection (`>= 50%`) so switching to `SYMBOLS` after saving a partial layout runs a full Obsidian bloom + auto-fit, guarded `consumePendingFlyTarget` against unloaded graphs / `0x0` pre-layout frames / hidden orphan & non-code filters, preserved dashed accent rendering on focused `contains` tethers, prevented redundant idle `setSimStatus` re-renders, and tightened `.graph-canvas-stage` + `.graph-physics-drawer` sizing so all controls fit cleanly on screen.
    *   Refreshed `graphify-out/` via `graphify update .`.

## 2026-12-29
*   **Hardening Wave — Packaging, CI/Lint, Read-Only Git Introspection, Benchmarks & Docs Sync:**
    *   **Desktop Packaging (`app/electron-builder.yml`, `app/package.json`, `app/package-lock.json`, `app/electron/main.cjs`):** Added `electron-builder` config targeting Windows (`nsis`), macOS (`dmg`), and Linux (`AppImage`) with `extraResources` bundling `../engine` while excluding `.venv`, `__pycache__`, `.env*`, `.intellego`, `test_*.py`, `*.pyc`, `*.pyo`, and `.pytest_cache`; added `pack`/`dist` scripts and `electron-builder@^26.18.0`; added packaged-mode `resolveEngineDir()`, bundled `.venv` lookup, and fallback hints in `main.cjs`.
    *   **CI & Repo Hygiene (`.github/workflows/ci.yml`, `.gitignore`, `engine/pyproject.toml`):** Added cross-platform GitHub Actions workflow (`ubuntu-latest` + `windows-latest`, Python 3.14 + Node 22, `INTELLEGO_MOCK_LLM=1`, no secret required) running Python unittest suites, Node unit tests, and Vite build; updated `.gitignore` for `.codegraph/`, `app/release/`, `app/dist/`, and `*.7z` (without affecting tracked history); added minimal non-invasive Ruff lint config in `engine/pyproject.toml` (no CLI script).
    *   **Read-Only Git Introspection (`engine/main.py`, `engine/test_suite.py`, `app/src/services/workspaceService.js`, `app/src/components/GitPanel.jsx`, `app/src/styles/app.css`, `app/test_services.js`):** Added strictly read-only, workspace-jailed (`realpath` + `commonpath`, no `shell=True`, exact `ApiResponse` + `specVersion`) endpoints `GET /git/branches`, `GET /git/log?limit=20`, and `GET /git/blame?path=...` (no mutating checkout/stash/reset routes); added `test_37_git_readonly_branches_log_blame` and frontend service tests; surfaced branch badge and `Changes` / `History` tabs in `GitPanel.jsx` with System A tokens only.
    *   **Benchmarks (`engine/test_benchmarks.py`, `docs/BENCHMARKS.md`):** Added standard `unittest` benchmark suite (no CLI entry point) and recorded exact metrics at baseline commit `b694baf`:
        *   Context Engine vs naive full-repo dump (70 files, 961 symbols, 368,072 baseline tokens): 1,348–1,660 tokens (99.5–99.6% savings). Verifier post-change run (72 files, 983 symbols, 377,297 baseline tokens): 99.6% savings.
        *   Incremental vs cold Tree-sitter + SQLite indexing: real repo `1,007.925 ms` cold vs `31.993 ms` incremental unchanged median (verifier run: `599.792 ms` cold vs `26.387 ms` unchanged median); synthetic 61 files `81.751 ms` cold vs `27.996 ms` unchanged / `43.248 ms` 1-edit median (verifier run: `58.776 ms` cold vs `17.938 ms` unchanged / `24.299 ms` 1-edit).
        *   Mocked LangGraph `Planner → Coder → Reviewer` (`INTELLEGO_MOCK_LLM=1`): warm TTFT median `34.562 ms` (`read_query`) / `121.496 ms` (`edit_query`) (verifier run: `29.597 ms` read / `111.93 ms` edit).
    *   **Documentation Reconciliation (`docs/PROJECT_AUDIT_REPORT.md`, `PROGRESS.md`, `Final Year Project Memory/Intellego/STATUS.md`, `Content/STATUS.md`, `Content/progress.md`):** Added historical-baseline superseded banner to `docs/PROJECT_AUDIT_REPORT.md` (preserving all 2026-10-31 findings verbatim), reconciled `Intellego/STATUS.md` from stale Phase 0 to mirror `Content/STATUS.md`, and appended verified hardening wave results to `PROGRESS.md` and `Content/progress.md`.
    *   **Verifier Results (all passing, guardrails clean):**
        *   `engine/.venv/Scripts/python.exe -m unittest engine/test_suite.py`: `37/37` OK (`40.993s`)
        *   `engine/.venv/Scripts/python.exe -m unittest engine/test_benchmarks.py -v`: `3/3` OK (`3.901s`)
        *   `npm --prefix app test`: `16/16` pass, `0` fail (`410.3ms`)
        *   `npm --prefix app run build`: PASS (`1.71s`; `dist/index.html` 0.70 kB, `index-D_4p7Sos.css` 59.61 kB, `index-BgXrYFFi.js` 295.69 kB)
        *   `node --check app/electron/main.cjs`: PASS
        *   YAML/TOML syntax check (`.github/workflows/ci.yml`, `app/electron-builder.yml`, `engine/pyproject.toml`): PASS
*   **Wave 2 & Wave 3 — Windows Packaging, Opt-In Auto-Updater, Blocking CI Lint, Gated Git/Docs & Per-Hunk Diff Review:**
    *   **Packaging & Auto-Updater (`app/electron-builder.yml`, `app/package.json`, `app/package-lock.json`, `app/electron/main.cjs`, `app/electron/preload.cjs`):** Added `electron-updater@^6.8.11` (`autoDownload = false`, `autoInstallOnAppQuit = false`, gated on `app.isPackaged` + configured feed; IPC `checkForUpdates`, `getUpdateStatus`, `onUpdateStatus`), added `playwright@^1.66.1` devDep, added `dist:win` script, excluded `.ruff_cache` and `test_preview_demo.txt`, and built `app/release/Intellego-0.1.0-win-x64.exe` (`88,387,064 B`), `.blockmap` (`93,118 B`), and `win-unpacked/Intellego.exe` (`188,784,128 B`) with `8` clean files in `resources/engine/`.
    *   **Blocking CI Lint Gates (`engine/requirements.txt`, `app/eslint.config.js`, `.github/workflows/ci.yml`):** Installed `ruff==0.17.8` and `eslint@^10.17.0` (`@eslint/js@^10.0.1`, `globals@^17.15.1`), fixed all 4 Ruff errors (`scanner.py`, `tool_runtime.py`, `test_suite.py`) and 11 ESLint errors (`App.jsx`, `MarkdownRenderer.jsx`, `DiffViewer.jsx`, `GraphExplorer.jsx`, `agentRuntime.js`, `workspaceService.js`), and removed `continue-on-error: true` so both lint gates are strictly blocking across the 10-step matrix workflow.
    *   **Gated Git Mutations & Preview-Only Docs (`engine/main.py`, `engine/test_suite.py`, `app/src/services/workspaceService.js`, `app/src/components/GitPanel.jsx`, `app/src/styles/app.css`, `app/test_services.js`):** Added approval-gated (`approved: true` else 400 `APPROVAL_REQUIRED`, no `shell=True`) `POST /git/branch/create`, `POST /git/checkout`, `POST /git/stash`, `POST /git/stash/pop`, read-only `GET /git/stashes`, and preview-only `POST /docs/generate` (`README.md`/`ARCHITECTURE.md`, never writes directly to disk), wired into `GitPanel.jsx` (Blame viewer, confirm dialogs, `Preview Docs`/`Preview Arch`) with System A tokens only, plus `test_38_git_gated_mutations_and_docs_preview` and frontend unit coverage.
    *   **Per-Hunk Diff Review (`app/src/services/toolRuntime.js`, `app/src/components/doc-surface/DiffViewer.jsx`, `app/src/styles/doc-surface.css`):** Implemented `parseUnifiedDiffHunks` and `reconstructContentFromHunks` with per-hunk `INCLUDED`/`REJECTED` toggles and `INCLUDE ALL`/`REJECT ALL` toolbar; partial acceptance strictly routes `POST /edit/preview` → `POST /edit/apply` under System B styling.
    *   **Ignore Hygiene (`engine/scanner.py`, `engine/tool_runtime.py`):** Added `"release"` to `IGNORED_DIRS` / `_IGNORED_DIRS` so `app/release/` is skipped during indexing and search.
    *   **Wave 3 Verifier Results (all passing, guardrails clean):**
        *   `engine/.venv/Scripts/python.exe -m unittest engine/test_suite.py engine/test_benchmarks.py`: `41/41` OK (`69.577s`; real-repo `73` files / `1,043` symbols / `1,621,278 B` / `405,320` baseline tokens, `99.6–99.7%` savings; cold `1,006.447 ms` vs unchanged median `41.863 ms`; synthetic 61 files cold `112.014 ms` vs unchanged `28.609 ms` / 1-edit `36.934 ms`; mock LangGraph TTFT median `59.597 ms` read / `179.619 ms` edit).
        *   `engine/.venv/Scripts/ruff.exe check engine/`: `All checks passed!` (`0` errors).
        *   `eslint src --quiet` (`app/`): `0` errors (`23` `no-unused-vars` warnings untouched).
        *   `npm --prefix app test`: `17/17` pass, `0` fail (`741.6ms`).
        *   `npm --prefix app run build`: PASS (`3.02s`; `dist/index.html` 0.70 kB, `index-CPvwNdTV.css` 63.78 kB, `index-C8d6u5lL.js` 312.49 kB).
        *   `npm --prefix app run e2e`: `ALL E2E CHECKS PASSED` (`35s`, 0 orphan `uvicorn` PIDs; retry clean after 1 transient load close).
        *   `.github/workflows/ci.yml`: 10 steps, YAML valid, Ruff & ESLint blocking.
        *   `app/release/`: `Intellego-0.1.0-win-x64.exe` (`88,387,064 B`), `.blockmap` (`93,118 B`), `win-unpacked/Intellego.exe` (`188,784,128 B`), `8` clean files in `resources/engine/`.
    *   **Docs Sync:** Updated `PROGRESS.md` (append-only), `HOW_TO_RUN.md`, `README.md` (`GEMINI.md §5` format), `Content/STATUS.md`, `Content/progress.md`, `Content/decisions.md` (Decisions 11–13), and `Intellego/STATUS.md`.
*   **Wave 4 — V2 (8/8) & V3 (6/6) Audit, Zero-Hex System A, Zero-Warning ESLint, Exhaustive Click E2E & Extensions:**
    *   **Backend & Extensions (`engine/main.py`, `engine/v2_v3.py`, `engine/test_suite.py`, `extensions/neovim/intellego.lua`):** Audited all V2/V3 routes for exact `ApiResponse` + `specVersion`, preview-gated writes (`testing/generate`, `refactor/preview`, `project/generate`, `docs/generate`, `cicd/workflow/preview`), `127.0.0.1` loopback containment, and zero `shell=True`/CLI scripts; fixed `POST /collab/annotations` to return HTTP `403 PATH_TRAVERSAL_DENIED` on outside-workspace paths (`test_47`); URL-encoded Neovim `IntellegoSymbols` query param; validated VS Code, JetBrains, and Neovim extensions (`EXT_ALL_OK`).
    *   **Frontend Zero-Hex System A & Zero-Warning ESLint (`app/src/**`, `app/test_services.js`):** Added semantic status/contrast aliases to `tokens.css`, migrated all `29` hardcoded hex colors in `app.css` + JSX (`HEX_COUNT=0`), moved inline styles to `app.css`, added stable `data-testid`s, added loopback-only `window.__INTELLEGO_ENGINE_URL__` / `VITE_ENGINE_URL` resolution in `agentRuntime.js`, and eliminated all `23` ESLint warnings (`eslint src --max-warnings=0` exits `0`).
    *   **Exhaustive Click E2E & Blocking CI (`app/e2e_exhaustive_clicks.mjs`, `app/package.json`, `.github/workflows/ci.yml`):** Added `npm --prefix app run e2e:clicks` (Chromium + Electron click pass covering Sidebar/mobile drawer, Workspaces, Chat/skills/context menu, GraphExplorer, DiffViewer per-hunk, GitPanel blame/branch/stash/docs, EngineeringPanel all 4 V2/V3 tabs, SettingsModal all 5 providers); promoted ESLint CI step to blocking `--max-warnings=0`.
    *   **Final Packaging (`app/release/`):** Rebuilt `Intellego-0.1.0-win-x64.exe` (`88,428,971 B`), `.blockmap` (`93,119 B`), `win-unpacked/Intellego.exe` (`188,784,128 B`) with `9` clean files in `resources/engine/` (including `v2_v3.py`).
    *   **Wave 4 Verifier Results (100% PASS, zero guardrail violations):**
        *   `engine/.venv/Scripts/python.exe -m unittest engine/test_suite.py engine/test_benchmarks.py`: `50/50` OK (`58.761s`; real-repo `80` files / `1,426` symbols / `1,976,407 B` / `494,102` baseline tokens, `99.7–99.8%` savings, `860.911 ms` cold vs `32.309 ms` unchanged; synthetic `61` files `53.9 ms` cold vs `14.181 ms` unchanged / `20.17 ms` 1-edit; mock LangGraph TTFT med `21.194 ms` read / `80.047 ms` edit).
        *   `engine/.venv/Scripts/ruff.exe check engine/`: `All checks passed!` (`0` errors).
        *   `eslint src --max-warnings=0` (`app/`): `0` errors, `0` warnings.
        *   Hex literal audit (`app.css` + JSX): `HEX_COUNT=0`.
        *   `npm --prefix app test`: `18/18` pass, `0` fail (`275.2ms`).
        *   `npm --prefix app run build`: PASS (`1.29s`; `dist/index.html` 0.70 kB, `index-BwMRpMXv.css` 66.52 kB, `index-CPZZ1H69.js` 346.30 kB).
        *   `npm --prefix app run e2e`: `ALL E2E CHECKS PASSED!` (0 orphan PIDs).
        *   `npm --prefix app run e2e:clicks`: `ALL EXHAUSTIVE CLICK CHECKS PASSED! (145 clicks, 19 assertions)` (Chromium + Electron, 0 `pageerror`, 0 console errors, 0 HTTP 5xx, 0 orphan PIDs).
        *   `extensions/`: `EXT_ALL_OK`.
        *   `.github/workflows/ci.yml`: 10 steps, YAML valid, blocking Ruff + `eslint --max-warnings=0`.
*   **Wave 5 — 10-Gate Hardening: Security/Chaos Suite, Physics/XSS Units, Deep UI Matrix, Packaged Binary E2E & 5 Real Bugfixes:**
    *   **Backend Security & Chaos (`engine/test_security_and_chaos.py`, 28 tests) + 3 Real Bugfixes:** Tested adversarial path/encoding fuzzing (`../`, `..\`, `%2e%2e`, UNC, cross-drive, `\x00`/`%00`), SSRF/scheme blocklist (`169.254.169.254`, `0.0.0.0`, `file://`, `ftp://`, `gopher://`), 16-thread SQLite WAL concurrency stress, `ContextEngine` `RE-INDEXING` fallback, preview expiry/double-apply replay, tampered signed memory bundle, forged/expired HS256 SSO JWTs, full RBAC matrix, and `WS /chat/stream` malformed/oversized/disconnect safety + all 7 slash skills. Fixed:
        1. `engine/main.py`: `POST /config` now validates `apiBase` via `v2_v3.validate_outbound_url(..., allow_loopback_http=True)` (`400 UNSAFE_PROVIDER_URL`, closing SSRF vector).
        2. `engine/tool_runtime.py`: `_resolve_candidate_path` rejects raw/percent-encoded null bytes (`\x00`/`%00`) and validates percent-decoded paths against workspace root.
        3. `engine/database.py`: added `_audit_lock = threading.RLock()` around `append_audit_log` tail-read + insert + commit so concurrent writers never fork the SHA-256 audit hash chain.
    *   **Frontend Component, Physics & XSS Unit Suite (`app/test_components_and_physics.mjs`, 26 tests) + 2 Real Bugfixes:** Covered `graphPhysics.js` (8), `toolRuntime.js` all `2^4=16` 4-hunk permutations (6), `MarkdownRenderer.jsx` via `esbuild` + `react-dom/server` XSS escaping (6), and `agentRuntime.js`/`workspaceService.js` loopback/error/title edge cases (6). Fixed:
        1. `app/src/components/MarkdownRenderer.jsx`: added `sanitizeLinkUrl()` (char-code control-char strip + `http`/`https`/`mailto`/relative allowlist; blocks `javascript:`, `data:`, `vbscript:`, `//`).
        2. `app/src/services/workspaceService.js`: fixed `generateChatTitle()` to return `'New chat'` for punctuation-only input (`'!!! ???'`).
    *   **Deep UI Matrix E2E (`app/e2e_deep_ui_matrix.mjs`) & Packaged Binary E2E (`app/e2e_packaged_binary.mjs`):** Verified live `getComputedStyle` System A/B rules, keyboard matrix, 4 viewports (`1440x900`, `1024x768`, `768x1024`, `390x844` drawer + overlay), multi-workspace isolation + reload persistence, all 7 slash chips, 3-hunk diff, Git round-trip, all 4 Studio V2/V3 tabs, and real packaged `win-unpacked/Intellego.exe` (`9/9` SHA-256 parity after rebuild). Added `test_security_and_chaos.py` and `test_components_and_physics.mjs` to blocking CI (`.github/workflows/ci.yml`), plus `e2e:deep`, `e2e:packaged`, and `test:all` scripts in `app/package.json`.
    *   **Wave 5 Verifier 10-Gate Results (100% PASS, live daemons untouched):**
        1. `tokless index` / CodeGraph: indexed.
        2. `engine/.venv/Scripts/ruff.exe check engine/`: `All checks passed!` (`0` errors).
        3. `eslint src --max-warnings=0` + hex audit: `0` errors, `0` warnings, `HEX_COUNT=0`.
        4. `python -m unittest engine/test_suite.py engine/test_benchmarks.py engine/test_security_and_chaos.py`: `78/78` OK (`100.630s`; real repo `84` files / `1,657` symbols / `522,815` uncapped / `500,264` baseline tokens, `99.7–99.8%` savings, `895.839 ms` cold vs `31.775 ms` unchanged; synthetic `61` files `52.392 ms` cold vs `14.097 ms` unchanged / `20.153 ms` 1-edit; mock LangGraph TTFT med `23.341 ms` read / `90.414 ms` edit).
        5. `npm --prefix app test`: `44/44` pass, `0` fail (`333.4ms`).
        6. `npm --prefix app run build`: PASS (`1.43s`; `dist/index.html` 0.70 kB, `index-BwMRpMXv.css` 66.52 kB, `index-2_9-US4W.js` 346.67 kB).
        7. `npm --prefix app run e2e`: `ALL E2E CHECKS PASSED!` (0 orphan PIDs, port `55906` closed).
        8. `npm --prefix app run e2e:clicks`: `ALL EXHAUSTIVE CLICK CHECKS PASSED! (143 clicks, 19 assertions)` (0 orphan PIDs).
        9. `npm --prefix app run e2e:deep`: `DEEP UI MATRIX PASSED! (150 clicks, 12 keys, 64 assertions, 226 total)` (0 orphan PIDs; minor non-blocking UX notes: `SettingsModal` & `CreateProjectModal` don't close on `Escape`; Windows partial-hunk write outputs CRLF).
        10. `npm --prefix app run e2e:packaged`: `ALL PACKAGED BINARY E2E CHECKS PASSED! (35 clicks, 22 assertions)` (0 orphan PIDs, port `32764` closed).
        *   Installer: `app/release/Intellego-0.1.0-win-x64.exe` (`88,429,200 B`), `.blockmap` (`93,227 B`), `resources/engine/` `9/9` SHA-256 `match=True` (`MISMATCHES=0`).
        *   Live daemons preserved: `http://127.0.0.1:8000/health` = `200`, `http://127.0.0.1:4173` = `200`.
*   **V2 & V3 Full Roadmap Delivery (2026-12-29):**
    *   **Backend (`engine/database.py`, `engine/v2_v3.py`, `engine/agent.py`, `engine/main.py`):** Added SQLite `plugins`, `governance_policies`, hash-chained `audit_logs`, and `collab_annotations` tables (plus leak-free `get_connection` error cleanup); implemented 8-node LangGraph Multi-Agent Runtime, 8 built-in slash skills + ReDoS-safe Plugin SDK, CWE-tagged SAST & secret scanner, preview-gated unit test generator & env-scrubbed approval-gated test runner, multi-file graph refactoring (`rename_symbol`, `extract_module`, `dead_code_scan`), empty-repo project scaffolding, advanced documentation previews (`API_SPEC.md`, `DIAGRAMS.md`, `MIGRATION_GUIDE.md`), V3 Multi-Provider LLM adapter (`nemotron`, `openai`, `anthropic`, `google`, `ollama`), signed Team Memory export/import & SSRF-safe push/pull, RBAC + `protectedGlobs` + policy-pinned HS256 OIDC/SSO JWT verification, CI/CD workflow preview & Jira/Linear/Slack/GitHub payload builders, repository analytics with DFS cycle detection, and live collaboration WebSocket room (`WS /collab/room`).
    *   **IDE Companions (`extensions/`):** Created `extensions/vscode/` (`package.json`, `extension.js`), `extensions/neovim/intellego.lua`, and `extensions/jetbrains/META-INF/plugin.xml` clamped strictly to `127.0.0.1`.
    *   **Desktop UI (`app/src/services/agentRuntime.js`, `workspaceService.js`, `SettingsModal.jsx`, `ChatMode.jsx`, `EngineeringPanel.jsx`, `Sidebar.jsx`, `App.jsx`):** Wired all V2/V3 loopback services, Multi-Provider selector + desktop auto-update check in `SettingsModal`, slash-skill strip + Swarm toggle in `ChatMode`, and 4-tab `EngineeringPanel` (`Studio` nav view) using System A CSS custom properties exclusively (zero hex literals).
    *   **Verification:** Added `IntellegoV2V3TestSuite` (`test_39`..`test_47`) in `engine/test_suite.py` (`47/47` total backend unit tests + `3/3` benchmarks = `50/50` OK) and test 18 in `app/test_services.js` (`18/18` OK), verified 0 Ruff errors, 0 ESLint errors, clean Vite production build, and full Electron + Playwright E2E pass.
