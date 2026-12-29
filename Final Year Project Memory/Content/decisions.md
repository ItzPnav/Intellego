# Design & Architectural Decisions — Intellego

This document acts as a persistent record of decisions made during the architecture and implementation phases of the Intellego platform.

---

## 1. Stack and Subsystems (Fixed for V1)
*   **Decision:** Standardize V1 strictly on Electron (desktop shell), React + Vite (renderer), Python + FastAPI (local backend engine sidecar), Tree-sitter (parsing), LangGraph (agent orchestration), SQLite (persistence), and NVIDIA Nemotron Build API (sole V1 LLM provider).
*   **Rationale:** Reuses robust, proven commodity infrastructure. Saves custom development hours to focus entirely on the custom Repository Intelligence Engine, Context Engine, and Retrieval systems.
*   **Date:** 2026-08-03
*   **Revisit Date:** Not to be swapped or replaced during V1 lifecycle.

---

## 2. Local-Only and Loopback Binding
*   **Decision:** FastAPI engine sidecar binds strictly to local loopback (`127.0.0.1`) and never opens raw network-facing endpoints. Electron renderer communicates only via port negotiation using localhost HTTP/WebSocket.
*   **Rationale:** Secures the workspace from unauthorized remote execution and aligns with local-first, privacy-respecting design principles.
*   **Date:** 2026-08-03
*   **Revisit Date:** Re-evaluate in V3 if cloud synchronization or multi-seat features are introduced.

---

## 3. Strict Write Previews (Edit Safety)
*   **Decision:** Every filesystem-write or git-mutating action must generate an `EditPreview` object containing unified diff text. The Tool Runtime blocks application until the user explicitly accepts it via `edit/apply`.
*   **Rationale:** Establishes non-negotiable user control. Prevents AI hallucinations or errors from corrupting working directory code state.
*   **Date:** 2026-08-03
*   **Revisit Date:** Core architecture principle; permanent.

---

## 4. Python Package Environment (Local-First Alternative)
*   **Decision:** Since Poetry is not globally installed on the development machine, use Python's built-in `venv` virtual environment manager combined with a standard `requirements.txt` file inside the `/engine` directory.
*   **Rationale:** Avoids forcing third-party installer downloads, matching the local-first startup principles.
*   **Date:** 2026-08-03
*   **Revisit Date:** If complex monorepo dependency resolution issues occur in future phases, re-evaluate.

---

## 5. Tool Runtime POST /edit/preview Endpoint & AST Symbol Unique Key Invariants
*   **Decision:** Register dedicated `POST /edit/preview` in `engine/main.py` mirroring SPEC.md Table 8 and implement AST symbol deduplication and SQLite foreign-key guards in `engine/database.py` and `engine/scanner.py`.
*   **Rationale:** Resolves missing preview endpoint for frontend Tool Runtime client; prevents SQLite `IntegrityError` UNIQUE and FOREIGN KEY constraint failures during multi-import and method AST rescans.
*   **Date:** 2026-09-17
*   **Revisit Date:** Permanent contract.


---

## 6. Read-Only Search Tool & No Unapproved Shell Execution
*   **Decision:** Implement workspace-jailed read-only `search_workspace` (`POST /tool/search`) and `read_file_slice` in `engine/tool_runtime.py` while deferring arbitrary mutating Terminal execution until a dedicated command-approval endpoint exists.
*   **Rationale:** `SPEC.md §8` defines zero command-approval endpoints; shipping arbitrary shell execution without a human approval gate would violate `GEMINI.md §3.5` ("no silent writes or git mutations without preview and approval").
*   **Date:** 2026-11-16
*   **Revisit Date:** V2 (when an explicit Terminal command approval protocol is added to `SPEC.md`).

---

## 7. SQLite WAL Mode, SHA-256 Incremental Indexing & Synchronous Watcher Teardown
*   **Decision:** Configure SQLite with `PRAGMA journal_mode=WAL`, `PRAGMA busy_timeout=5000`, `file_hashes` delta persistence, and debounced `watchdog` observer stopped synchronously on `/workspace/close` and app shutdown.
*   **Rationale:** Prevents `database is locked` errors, self-triggering `.intellego/` re-index loops, and leaked Windows `ReadDirectoryChangesW` directory handles.
*   **Date:** 2026-11-16
*   **Revisit Date:** Permanent V1 reliability invariant.

---

## 8. Typed WebSocket Framing & Post-Reviewer Streaming
*   **Decision:** Emit typed WebSocket JSON frames (`stage`, `token`, `previews`, `error`) from `WS /chat/stream` and stream final response tokens only after LangGraph's `Reviewer` node approves the draft (with `max_revisions=1`).
*   **Rationale:** Prevents unreviewed `Coder` drafts (or raw JSON frames) from leaking into the Chat Panel while still giving real-time `Planner → Coder → Reviewer` stage visibility.
*   **Date:** 2026-11-16
*   **Revisit Date:** Re-evaluate in V2 when richer multi-agent intermediate traces are added to the UI.

---

## 9. Dynamic Loopback Port IPC with Vite-Dev Fallback & Windows Tree-Kill
*   **Decision:** Electron `main.cjs` resolves a free loopback port on `127.0.0.1`, spawns `uvicorn` from `engine/.venv` with `cwd=engine`, exposes URL/status via `preload.cjs` IPC (`getEngineConfig`, `onEngineStatus`), falls back to `127.0.0.1:8000` outside Electron, and uses `taskkill /PID <pid> /T /F` on Windows quit.
*   **Rationale:** Prevents static port collisions, `ModuleNotFoundError` from bare Python imports in `engine/main.py`, and orphaned Windows Python processes locking `.intellego/workspace.db`.
*   **Date:** 2026-11-16
*   **Revisit Date:** Permanent V1 desktop supervision contract.


---

## 10. High-DPI Canvas2D + d3-force 1:1 Obsidian Graph Engine & SQLite Layout Warm-Start
*   **Decision:** Implement the Semantic Knowledge Graph visualizer using a single high-DPI HTML5 Canvas2D renderer driven by manually-ticked `d3-force` (fixed-60Hz accumulator with display-Hz dragged-node sync, 0% idle CPU sleep, and Design System B tokens read dynamically from CSS custom properties) backed by `GET /workspace/graph`, `POST /workspace/graph/layout`, and a per-workspace SQLite `graph_layout` table preserving surviving `(x, y)` coordinates across incremental and full re-indexes.
*   **Rationale:** Delivers 1:1 Obsidian Graph View physics (phyllotaxis bloom, outer orphan halo, viscous dragging, zoom-LOD collision-free labels) consistently across 60/120/144/240Hz monitors without SVG/DOM overhead at ~1,000+ AST symbols, strictly upholds `GEMINI.md §10.2–10.3` System B isolation with zero hardcoded hex colors, drops to 0% CPU once settled, and prevents re-scrambling user layouts on routine edits.
*   **Date:** 2026-11-23
*   **Revisit Date:** V2 (if WebGL/PixiJS instanced rendering becomes necessary for monorepos exceeding ~5,000 visible nodes).

---

## 11. Approval-Gated Git Mutations & Preview-Only Docs Generation
*   **Decision:** Keep `GET /git/branches`, `GET /git/log`, `GET /git/blame`, and `GET /git/stashes` strictly read-only, require explicit `approved: true` (else HTTP 400 `APPROVAL_REQUIRED`) on `POST /git/branch/create`, `POST /git/checkout`, `POST /git/stash`, and `POST /git/stash/pop` with strict branch/stash validation and list-arg subprocesses (no `shell=True`), and implement `POST /docs/generate` (`README.md` / `ARCHITECTURE.md`) exclusively through `tool_runtime.create_edit_preview(...)` returning a `previewId` rather than writing to disk.
*   **Rationale:** Upholds `GEMINI.md §3.5` and `§3.6` (no unapproved git mutations or silent disk writes) while completing Phase 10 git workflows and documentation preview generation.
*   **Date:** 2026-12-29
*   **Revisit Date:** Permanent safety invariant.

---

## 12. Opt-In Auto-Updater & Clean Packaged Engine Resource Filtering
*   **Decision:** Bundle `engine/` via `electron-builder` `extraResources` with explicit exclusions (`.venv`, `__pycache__`, `.env*`, `.intellego`, `test_*.py`, `test_preview_demo.txt`, `*.pyc`, `*.pyo`, `.pytest_cache`, `.ruff_cache`), add `"release"` to `IGNORED_DIRS` / `_IGNORED_DIRS`, and configure `electron-updater` as strictly opt-in (`autoDownload = false`, `autoInstallOnAppQuit = false`, checked only when `app.isPackaged` and a feed is configured).
*   **Rationale:** Prevents secrets, caches, and test fixtures from shipping in installers, prevents `app/release/` build artifacts from bloating Repository Intelligence Engine indexing, and avoids unsolicited network calls or silent self-updates on local-first installations.
*   **Date:** 2026-12-29
*   **Revisit Date:** Re-evaluate auto-update UX when signed release hosting is provisioned.

---

## 13. Blocking Ruff/ESLint CI Gates & Re-Previewed Per-Hunk Diff Acceptance
*   **Decision:** Enforce zero-error Ruff (`engine/pyproject.toml`, `ruff==0.17.8`) and ESLint 10 (`app/eslint.config.js`, `eslint@^10.17.0`) gates as blocking steps in `.github/workflows/ci.yml` (leaving 23 existing `no-unused-vars` warnings non-blocking), and route partial per-hunk acceptances in `DiffViewer.jsx` through `reconstructContentFromHunks` → `POST /edit/preview` → `POST /edit/apply`.
*   **Rationale:** Prevents regression of code hygiene without introducing speculative churn across untouched files, and guarantees partial hunk edits still obey the exact `edit/preview` → `edit/apply` approval contract with zero silent writes.
*   **Date:** 2026-12-29
*   **Revisit Date:** Tighten `no-unused-vars` to error when frontend components are next refactored.
