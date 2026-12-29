# Project Status — Intellego

## Current Snapshot
*   **Active Phase:** V1 Spec-Compliant + Interactive 1:1 Obsidian Force-Directed Semantic Knowledge Graph + Waves 1–3 (Windows Packaging, Opt-In Auto-Updater, Blocking Ruff/ESLint CI, Read-Only & Gated Git + Docs Preview, Per-Hunk Diff Review, Benchmarks) Complete & Verified.
*   **State:** Ready for Final Year Project Review / Defense.
*   **Key Environment Versions:**
    *   Node.js: `v22.22.0`
    *   NPM: `10.8.2`
    *   Python: `3.14.3`
    *   Electron: `33.2.1`
    *   electron-builder: `26.18.0`
    *   electron-updater: `6.8.11`
    *   Vite: `5.4.11`
    *   d3-force: `3.0.1`
    *   Tree-sitter: `0.26.1` (`python`, `javascript`, `typescript`, `tsx`)
    *   LangGraph: `1.2.22`
    *   Watchdog: `7.1.0`
    *   Ruff: `0.17.8`
    *   ESLint: `10.17.0`
    *   Playwright: `1.66.1`

---

## Current Status Summary (100% V1 Spec Coverage + Force Graph Visualizer + Waves 1–3)
*   **Electron Sidecar Supervisor, Packaging & Opt-In Auto-Updater (`app/electron/main.cjs`, `preload.cjs`, `app/electron-builder.yml`, `app/package.json`):** Spawns `engine/.venv` Python `uvicorn` on `127.0.0.1` with dynamic loopback port negotiation, polls `/health`, renders a System A `"Engine failed to start"` banner with Retry recovery on failure, passes config/status via `contextBridge`, and terminates child process trees cleanly on quit (`taskkill /PID /T /F` on Windows). Adds packaged-mode `resolveEngineDir()` + bundled `.venv` lookup, opt-in `electron-updater@^6.8.11` (`autoDownload = false`, `autoInstallOnAppQuit = false`, gated on `app.isPackaged` + configured feed; IPC `checkForUpdates`, `getUpdateStatus`, `onUpdateStatus`), `playwright@^1.66.1` devDep, `pack`/`dist`/`dist:win` scripts, and `app/release/Intellego-0.1.0-win-x64.exe` (`88,387,064 B`) + `win-unpacked/Intellego.exe` (`188,784,128 B`) with 8 clean files in `resources/engine/` (excluding `.venv`, `__pycache__`, `.env*`, `.intellego`, `test_*.py`, `test_preview_demo.txt`, `*.pyc`, `*.pyo`, `.pytest_cache`, `.ruff_cache`).
*   **CI & Blocking Lint Gates (`.github/workflows/ci.yml`, `.gitignore`, `engine/pyproject.toml`, `engine/requirements.txt`, `app/eslint.config.js`):** 10-step cross-platform GitHub Actions workflow (`ubuntu-latest` + `windows-latest`, Python 3.14 + Node 22, `INTELLEGO_MOCK_LLM=1`, no secret required) with **blocking** `ruff check engine/` (`ruff==0.17.8`) and `eslint src` (`eslint@^10.17.0`, flat config, no `continue-on-error`), Python tests, Node tests, and Vite build; `.gitignore` covers `.codegraph/`, `app/release/`, `app/dist/`, and `*.7z`.
*   **Read-Only & Gated Git + Docs Preview (`engine/main.py`, `app/src/services/workspaceService.js`, `app/src/components/GitPanel.jsx`, `app/src/styles/app.css`):** Read-only, workspace-jailed `GET /git/branches`, `GET /git/log?limit=20`, `GET /git/blame?path=...`, `GET /git/stashes`; approval-gated (`approved: true` else HTTP 400 `APPROVAL_REQUIRED`, no `shell=True`) `POST /git/branch/create`, `POST /git/checkout`, `POST /git/stash`, `POST /git/stash/pop`; preview-only `POST /docs/generate` (`README.md`/`ARCHITECTURE.md`, returns `previewId`, never writes directly to disk). Wired into `GitPanel.jsx` with Blame viewer, confirm dialogs, and `Preview Docs` / `Preview Arch` buttons (System A tokens only).
*   **Per-Hunk Diff Review (`app/src/services/toolRuntime.js`, `app/src/components/doc-surface/DiffViewer.jsx`, `app/src/styles/doc-surface.css`):** Unified diff hunk parser (`parseUnifiedDiffHunks`) and reverse-order reconstruction (`reconstructContentFromHunks`) with per-hunk `INCLUDED`/`REJECTED` toggles and `INCLUDE ALL`/`REJECT ALL` toolbar; partial acceptance strictly routes `POST /edit/preview` → `POST /edit/apply`.
*   **Benchmarks & Ignore Hygiene (`engine/test_benchmarks.py`, `docs/BENCHMARKS.md`, `engine/scanner.py`, `engine/tool_runtime.py`):** Standard `unittest` benchmark suite (no CLI entry point); `"release"` added to `IGNORED_DIRS` / `_IGNORED_DIRS` so `app/release/` is excluded from indexing and context search.
*   **Repository Intelligence Engine (`engine/scanner.py`, `engine/database.py`, `engine/main.py`):** Uses real **Tree-sitter** CST/AST parsing across Python, JavaScript, TypeScript, and TSX plus non-code link/config extraction (`.md`, `.json`, `.css`, `.html`); resolves strict path/import-scoped `dependsOn` edges; serves `GET /workspace/graph` (`file` and `symbol` granularities with accurate degrees including imported zero-symbol files) and `POST /workspace/graph/layout` with SQLite `graph_layout` warm-start persistence across incremental and full re-indexes; runs a debounced `watchdog` observer toggling `RE-INDEXING` with synchronous `.stop()` cleanup on `/workspace/close`.
*   **Interactive Knowledge Graph Visualizer (`app/src/utils/graphPhysics.js`, `app/src/components/doc-surface/GraphExplorer.jsx`, `app/src/styles/doc-surface.css`):** High-DPI single-canvas `d3-force` engine matching 1:1 Obsidian Graph View physics (phyllotaxis spiral placement, radial center gravity producing the outer orphan halo, Barnes-Hut repulsion, degree-weighted spring links, 300-tick cooling to 0% idle CPU, fixed-60Hz timestep accumulator with display-Hz zero-latency drag), strict Design System B archival styling (CSS custom properties only), hover focus dimming, click-to-expand AST symbols, screen-space collision-free zoom-LOD labels, collapsible Forces & Display drawer, and `TABLE ONLY` -> `split` row-click fly-to-node focus.
*   **Persistence & Versioning (`engine/database.py`):** Configured with `WAL` mode, `PRAGMA foreign_keys = ON`, `busy_timeout = 5000`, `schema_version` (`spec-v1.0.0`), `file_hashes`, `graph_layout`, and `project_memory`.
*   **Context Engine (`engine/context_engine.py`):** Pure retrieval boundary pulling matched symbols, 1-hop `depends_on` neighbors, `project_memory`, and recent `git log` under a token budget, with immediate last-known-good fallback while `RE-INDEXING`.
*   **LangGraph Agent Runtime (`engine/agent.py`):** Real LangGraph `StateGraph` (`Planner → Coder → Reviewer`, max 1 revision loop) supporting live NVIDIA Nemotron (`nvidia/nemotron-3.5-lightning-30b-a3b`) with exponential backoff + `chat_template_kwargs` fallback, as well as deterministic mock mode; emits typed WebSocket frames (`stage`, `token`, `previews`, `error`) strictly after Reviewer validation.
*   **Tool Runtime & Safety Gates (`engine/tool_runtime.py`):** Enforces `realpath` + `commonpath` workspace containment, 1-hour-TTL unified diffs (`POST /edit/preview` → `POST /edit/apply`), and workspace-jailed read-only `search_workspace` / `read_file_slice` (`POST /tool/search`). Deleted `engine/demo_cli.py`.
*   **Verification & Ledger (2026-12-29 Wave 3):**
    *   Backend + Benchmarks (`engine/test_suite.py` + `engine/test_benchmarks.py`): `41/41` passing (`69.577s`; `38` unit tests incl. `test_37`/`test_38` + `3` benchmarks; real-repo `73` files / `1,043` symbols / `405,320` baseline tokens, `99.6–99.7%` savings).
    *   Lint gates: `ruff check engine/` `0` errors (`All checks passed!`); `eslint src --quiet` `0` errors (`23` `no-unused-vars` warnings untouched).
    *   Frontend unit suite (`app/test_services.js`): `17/17` passing (`741.6ms`).
    *   Frontend production Vite build (`app/dist/`): PASS (`3.02s`; `dist/index.html` 0.70 kB, `index-CPvwNdTV.css` 63.78 kB, `index-C8d6u5lL.js` 312.49 kB).
    *   Electron 33.2.1 + Playwright E2E (`npm --prefix app run e2e`): `ALL E2E CHECKS PASSED` (`35s`, 0 orphan `uvicorn` PIDs).
    *   CI & Release artifacts: `.github/workflows/ci.yml` 10 steps valid & blocking; `app/release/Intellego-0.1.0-win-x64.exe` (`88,387,064 B`), `.blockmap` (`93,118 B`), `win-unpacked/Intellego.exe` (`188,784,128 B`), `8` clean files in `resources/engine/`.
    *   Audit, Benchmarks & Diff Ledger: `docs/PROJECT_AUDIT_REPORT.md` (historical 2026-10-31 baseline, superseded), `docs/LLM_COUNCIL_VERDICT.md`, `docs/V1_EDIT_AND_DIFF_LEDGER.md`, and `docs/BENCHMARKS.md`.

---

## Hard Rules & Guardrails Audit (GEMINI.md §3 & §6)
1. **Local-First, Loopback-Only (§3.1):** Engine binds strictly to `127.0.0.1` on negotiated loopback port.
2. **Renderer-Engine Decoupling (§3.2):** Renderer communicates solely via `contextBridge` IPC and `127.0.0.1` HTTP/WS.
3. **Fixed V1 Stack (§3.3):** Electron + React/Vite + FastAPI + Tree-sitter + LangGraph + SQLite + NVIDIA Nemotron.
4. **Secrets Isolation (§3.4):** `.env` untracked from Git index and listed in `.gitignore`; `.env.example` holds placeholder template only; UI Settings strictly read-only.
5. **Gated Filesystem & Git Writes (§3.5):** Zero silent writes; all edits require valid unexpired `previewId` via `POST /edit/apply`, and Git commits require explicit user submission.
6. **Workspace Scope (§3.6):** All path validation enforces `realpath` + `commonpath` containment inside active `rootPath`.
7. **No Second LLM Provider (§6):** NVIDIA Nemotron Build API remains sole provider.
8. **No CLI Entry Point (§6):** Legacy `engine/demo_cli.py` deleted.
9. **Immutable ApiResponse Envelope (§6):** All endpoints preserve `{ success, message, data?, error? }` plus additive `specVersion: "spec-v1.0.0"`.

---

## Next Actions
1. Present final completion report, E2E results, and diff ledger to the user for Final Year Project defense.

---

## Blockers
*   None.
