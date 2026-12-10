# Intellego — LLM Council Verdict (72% MVP → 100% V1 Spec Completion)

**Date:** 2026-11-16  
**Baseline Audited:** 72% Functional MVP (`engine/test_suite.py`: 16/16 passing; `app/test_services.js`: 6/6 passing; Vite production build: clean)  
**Council Process:** 5 Independent Advisors (*Contrarian*, *First Principles Thinker*, *Expansionist*, *Outsider*, *Executor*) → 5 Randomized/Anonymized Peer Reviews (`Response A`–`E`) → Chairman Synthesis.

---

## Where the Council Agrees
- **Freeze V1 architecture and styling:** Keep System A/B styles (`app/src/styles/`), loopback-only `127.0.0.1` FastAPI binding, NVIDIA Nemotron as sole LLM, per-workspace SQLite, strict `POST /edit/preview` → `POST /edit/apply` gating, and workspace-root containment.
- **Cut non-V1 bloat:** Defer `electron-builder` packaging, auto-update, and deep type-inferred call graphs; delete `engine/demo_cli.py`.
- **Order bottom-up by data dependency:** `database.py` → `scanner.py`/watcher → `context_engine` → `tool_runtime.py`/`agent.py` → Electron supervision, preserving `ApiResponse` envelopes.
- **Decouple E2E from LLM flakiness:** Run Playwright `_electron.launch()` against a mocked-Nemotron sidecar, plus one isolated live Nemotron smoke check.

## Where the Council Clashes
1. **Terminal vs. no-silent-writes (`tool_runtime.py`, `SPEC.md §7–8`):** Ship workspace-jailed read-only `Search` (`search_workspace`) and read-only diagnostics only—zero unapproved mutating shell tools.
2. **Per-hunk vs. file-level preview (`DiffViewer.jsx`):** Keep file-level `EditPreview` queue per `SPEC.md §9`; remove `INITIAL_PREVIEW` fallback when a workspace is active; defer per-hunk editing.
3. **New panels vs. UI freeze (`SPEC.md §1`):** Freeze React components; wire existing views (`WorkspacePanel`, `ChatMode`, `GitPanel`, `DiffViewer`, `GraphExplorer`, `SettingsModal`) end-to-end.
4. **Dynamic port vs. `8000` constants (`agentRuntime.js`, `main.cjs`):** Resolve engine URL dynamically via `preload.cjs` IPC (`getEngineUrl()`), keeping `127.0.0.1:8000` as Vite-dev fallback.
5. **Session split-brain (`ChatMode.jsx`, `App.jsx`):** Pass active `sessionId` into `WS /chat/stream` and hydrate from `GET /session/history`.

## Blind Spots the Council Caught
- **Tracked secrets & dirty repo:** `.env`, `.intellego/`, and `engine/__pycache__/` were git-tracked while `.gitignore` omitted them; `POST /git/commit` runs `git add .`, risking secret exposure and polluted diff ledgers.
- **Windows sidecar & import traps:** `engine/main.py` uses bare imports (`import database as db`), crashing `uvicorn engine.main:app` unless spawned with `cwd=engine` via `engine/.venv`. `SIGTERM` strands Windows process trees locking SQLite; use `taskkill /PID <pid> /T /F`.
- **SQLite/watcher deadlocks:** `database.py` lacks `WAL` mode and `timeout`; unfiltered `watchdog` self-triggers `RE-INDEXING` loops on `.intellego/`, `.git/`, `__pycache__/`, and `edit/apply` writes.
- **WS framing & startup race:** `agentRuntime.js` leaks non-`{token, error}` JSON frames verbatim; `App.jsx` polls `getWorkspaceStatus()` once on mount (racing `/health`); `ensure_active_workspace()` silently opens `.`; `npm run build` must refresh `app/dist/` before `_electron.launch()`.

## The Recommendation (6 Proof-Gated Slices)
1. **Slice 1 — Hygiene & Schema (`database.py`, `main.py`, `demo_cli.py`):** Delete `demo_cli.py`; remove `ensure_active_workspace()` `.` fallback (while keeping safe handling for `POST /edit/preview` & tests when workspace is explicitly open); enable SQLite `WAL` + `busy_timeout`; add `file_hashes`, `project_memory`, and `spec_version="spec-v1.0.0"` on DB/envelopes; keep `/workspace/open` synchronous `READY` (`test_03`).
2. **Slice 2 — Tree-sitter RIE & Watcher (`scanner.py`, `main.py`):** Parse Python/JS/TS ASTs into symbols + `dependsOn` edges with SHA-256 deltas; debounce `watchdog`, ignore `.git/.intellego/__pycache__/node_modules`, and stop observer synchronously in `/workspace/close`.
3. **Slice 3 — Context Engine & Jailed Search (`context_engine.py`, `tool_runtime.py`):** Retrieve 1-hop graph slices + `project_memory` + `git log` under token cap (serving last-known-good during `RE-INDEXING`); add workspace-jailed `search_workspace` + read-only diagnostic check.
4. **Slice 4 — Bounded LangGraph & Sessions (`agent.py`, `main.py`, `agentRuntime.js`, `ChatMode.jsx`, `App.jsx`):** Build `Planner -> Coder -> Reviewer` `StateGraph` (max 1 revision, timeouts, Nemotron backoff, mock mode); stream typed WS frames (`stage`/`token`/`previews`/`error`) and wire `sessionId` + `/session/history`.
5. **Slice 5 — Electron Supervision (`main.cjs`, `preload.cjs`, `services/*.js`, `SettingsModal.jsx`):** Spawn `.venv` `uvicorn` on `127.0.0.1:<free_port>` (`cwd=engine`), await `/health` (render error UI on failure), expose URL via IPC, `taskkill /T /F` on `before-quit`, sync `SettingsModal.jsx` with `/config`.
6. **Slice 6 — E2E & Ledger:** Run `npm run build`, `unittest`, `node --test`, Playwright `_electron.launch()` (open temp git repo → index → mocked chat diff → reject expired ID → accept apply → `git/commit`), plus one live Nemotron smoke test. Write `docs/V1_EDIT_AND_DIFF_LEDGER.md`, run `python -m graphify update .`, and update Obsidian vault.

## The One Thing to Do First
Untrack `.env`, `.intellego/`, and `engine/__pycache__/` (`git rm -r --cached ...`, update `.gitignore`), then verify `tree-sitter`, `langgraph`, and `watchdog` import cleanly in `engine/.venv` on Python 3.14.3 before editing any code.
