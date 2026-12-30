# Project Status — Intellego

## Current Snapshot
*   **Active Phase:** V1 + V2 (8/8) + V3 (6/6) Complete — All 5 Waves & 10 Verification Gates PASS (2026-12-29).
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

## Current Status Summary (100% V1 + V2 8/8 + V3 6/6 Coverage — Waves 1–5 / 10 Gates PASS)
*   **Electron Sidecar Supervisor, Packaging & Opt-In Auto-Updater (`app/electron/main.cjs`, `preload.cjs`, `app/electron-builder.yml`, `app/package.json`):** Spawns `engine/.venv` Python `uvicorn` on `127.0.0.1` with dynamic loopback port negotiation, polls `/health`, renders a System A `"Engine failed to start"` banner with Retry recovery on failure, passes config/status via `contextBridge`, and terminates child process trees cleanly on quit (`taskkill /PID /T /F` on Windows). Adds packaged-mode `resolveEngineDir()` + bundled `.venv` lookup, opt-in `electron-updater@^6.8.11` (`autoDownload = false`, `autoInstallOnAppQuit = false`, gated on `app.isPackaged` + configured feed; IPC `checkForUpdates`, `getUpdateStatus`, `onUpdateStatus`), `playwright@^1.66.1` devDep, `e2e:clicks`/`e2e:deep`/`e2e:packaged`/`test:all` + `pack`/`dist`/`dist:win` scripts, and `app/release/Intellego-0.1.0-win-x64.exe` (`88,429,200 B`) + `.blockmap` (`93,227 B`) + `win-unpacked/Intellego.exe` (`188,784,128 B`) with **9/9 SHA-256 `match=True`** (`MISMATCHES=0`) in `resources/engine/`.
*   **CI & Blocking Lint Gates (`.github/workflows/ci.yml`, `.gitignore`, `engine/pyproject.toml`, `engine/requirements.txt`, `app/eslint.config.js`):** 10-step cross-platform GitHub Actions workflow (`ubuntu-latest` + `windows-latest`, Python 3.14 + Node 22, `INTELLEGO_MOCK_LLM=1`, no secret required) running **blocking** `ruff check engine/`, `npx eslint src --max-warnings=0`, `test_suite.py` + `test_benchmarks.py` + `test_security_and_chaos.py`, `test_services.js` + `test_components_and_physics.mjs`, and Vite build.
*   **Zero-Hex System A Refactor (`app/src/styles/tokens.css`, `app/src/styles/app.css`, `app/src/components/**`, `app/src/services/agentRuntime.js`):** All 29 hardcoded hex literals migrated to semantic CSS custom properties (`HEX_COUNT=0`), inline styles moved into `app.css`, stable `data-testid`s added, loopback-validated `window.__INTELLEGO_ENGINE_URL__` / `VITE_ENGINE_URL` override added in `agentRuntime.js`, and all ESLint warnings eliminated (`0` errors, `0` warnings).
*   **Read-Only & Gated Git + Docs Preview (`engine/main.py`, `app/src/services/workspaceService.js`, `app/src/components/GitPanel.jsx`, `app/src/styles/app.css`):** Read-only, workspace-jailed `GET /git/branches`, `GET /git/log?limit=20`, `GET /git/blame?path=...`, `GET /git/stashes`; approval-gated (`approved: true` else HTTP 400 `APPROVAL_REQUIRED`, no `shell=True`) `POST /git/branch/create`, `POST /git/checkout`, `POST /git/stash`, `POST /git/stash/pop`; preview-only `POST /docs/generate` (`README.md`/`ARCHITECTURE.md`, returns `previewId`, never writes directly to disk). Wired into `GitPanel.jsx` with Blame viewer, confirm dialogs, and `Preview Docs` / `Preview Arch` buttons (System A tokens only).
*   **Per-Hunk Diff Review (`app/src/services/toolRuntime.js`, `app/src/components/doc-surface/DiffViewer.jsx`, `app/src/styles/doc-surface.css`):** Unified diff hunk parser (`parseUnifiedDiffHunks`) and reverse-order reconstruction (`reconstructContentFromHunks`) with per-hunk `INCLUDED`/`REJECTED` toggles and `INCLUDE ALL`/`REJECT ALL` toolbar; partial acceptance strictly routes `POST /edit/preview` → `POST /edit/apply`.
*   **Benchmarks & Ignore Hygiene (`engine/test_benchmarks.py`, `docs/BENCHMARKS.md`, `engine/scanner.py`, `engine/tool_runtime.py`):** Standard `unittest` benchmark suite (no CLI entry point); `"release"` added to `IGNORED_DIRS` / `_IGNORED_DIRS` so `app/release/` is excluded from indexing and context search.
*   **Repository Intelligence Engine (`engine/scanner.py`, `engine/database.py`, `engine/main.py`):** Uses real **Tree-sitter** CST/AST parsing across Python, JavaScript, TypeScript, and TSX plus non-code link/config extraction (`.md`, `.json`, `.css`, `.html`); resolves strict path/import-scoped `dependsOn` edges; serves `GET /workspace/graph` (`file` and `symbol` granularities with accurate degrees including imported zero-symbol files) and `POST /workspace/graph/layout` with SQLite `graph_layout` warm-start persistence across incremental and full re-indexes; runs a debounced `watchdog` observer toggling `RE-INDEXING` with synchronous `.stop()` cleanup on `/workspace/close`.
*   **Interactive Knowledge Graph Visualizer (`app/src/utils/graphPhysics.js`, `app/src/components/doc-surface/GraphExplorer.jsx`, `app/src/styles/doc-surface.css`):** High-DPI single-canvas `d3-force` engine matching 1:1 Obsidian Graph View physics (phyllotaxis spiral placement, radial center gravity producing the outer orphan halo, Barnes-Hut repulsion, degree-weighted spring links, 300-tick cooling to 0% idle CPU, fixed-60Hz timestep accumulator with display-Hz zero-latency drag), strict Design System B archival styling (CSS custom properties only), hover focus dimming, click-to-expand AST symbols, screen-space collision-free zoom-LOD labels, collapsible Forces & Display drawer, and `TABLE ONLY` -> `split` row-click fly-to-node focus.
*   **Persistence & Versioning (`engine/database.py`):** Configured with `WAL` mode, `PRAGMA foreign_keys = ON`, `busy_timeout = 5000`, `schema_version` (`spec-v1.0.0`), `file_hashes`, `graph_layout`, and `project_memory`.
*   **Context Engine (`engine/context_engine.py`):** Pure retrieval boundary pulling matched symbols, 1-hop `depends_on` neighbors, `project_memory`, and recent `git log` under a token budget, with immediate last-known-good fallback while `RE-INDEXING`.
*   **LangGraph Agent Runtime (`engine/agent.py`):** Real LangGraph `StateGraph` (`Planner → Coder → Reviewer`, max 1 revision loop) supporting live NVIDIA Nemotron (`nvidia/nemotron-3.5-lightning-30b-a3b`) with exponential backoff + `chat_template_kwargs` fallback, as well as deterministic mock mode; emits typed WebSocket frames (`stage`, `token`, `previews`, `error`) strictly after Reviewer validation.
*   **Tool Runtime & Safety Gates (`engine/tool_runtime.py`):** Enforces `realpath` + `commonpath` workspace containment, 1-hour-TTL unified diffs (`POST /edit/preview` → `POST /edit/apply`), and workspace-jailed read-only `search_workspace` / `read_file_slice` (`POST /tool/search`). Deleted `engine/demo_cli.py`.
*   **V2 Advanced Tier (`engine/v2_v3.py`, `engine/agent.py`, `engine/main.py`, `app/src/components/EngineeringPanel.jsx`, `ChatMode.jsx`):** 8-node LangGraph Multi-Agent Runtime (`planner`, `architect`, `debugger`, `security_auditor`, `tester`, `documenter`, `coder`, `reviewer`), Slash Skills System (`/architect`, `/reviewer`, `/security`, `/tester`, `/debugger`, `/documenter`, `/explain`, `/commit`), CWE-tagged SAST & secret scanner (`POST /security/scan`), preview-gated AST unit test generator & secret-scrubbed approval-gated test runner (`POST /testing/generate`, `POST /testing/run`), multi-file graph refactoring engine (`POST /refactor/preview`: `rename_symbol`, `extract_module`, `dead_code_scan`), ReDoS-hardened declarative Plugin SDK (`GET/POST/DELETE /plugins`), empty-repo project generation (`POST /project/generate`), and advanced documentation previews (`API_SPEC.md`, `DIAGRAMS.md` Mermaid diagrams, `MIGRATION_GUIDE.md`).
*   **V3 Enterprise & Cloud Tier (`engine/v2_v3.py`, `engine/database.py`, `engine/main.py`, `extensions/`, `SettingsModal.jsx`, `EngineeringPanel.jsx`):** Multi-Provider LLM support (`nemotron` default, `openai`, `anthropic`, `google`, `ollama`/`local`), SHA-256 + HMAC-SHA256 signed Team Memory sync bundles & SSRF-protected remote push/pull (`GET /memory/sync/export`, `POST /memory/sync/import|push|pull`), RBAC governance (`admin`/`maintainer`/`developer`/`viewer` + `protectedGlobs`) + HS256 OIDC/SSO JWT verification (`alg: none` & pinned-issuer protected) + SHA-256 hash-chained tamper-evident `audit_logs`, loopback IDE companions (`extensions/vscode/`, `extensions/neovim/`, `extensions/jetbrains/` + `GET /ide/companions`, `POST /ide/context`), CI/CD workflow preview & Jira/Linear/Slack/GitHub integration builders, repository analytics with DFS cycle detection (`GET /analytics/dashboard`), and live multi-user WebSocket collaboration (`WS /collab/room`, `POST /collab/annotations`).
*   **Verification & Ledger (2026-12-29 Wave 5 — 10/10 Gates PASS):**
    1. `tokless index` / CodeGraph: indexed.
    2. `ruff check engine/`: `All checks passed!` (`0` errors).
    3. `eslint src --max-warnings=0` + hex audit: `0` errors, `0` warnings, `HEX_COUNT=0`.
    4. Python unittest (`test_suite` + `test_benchmarks` + `test_security_and_chaos`): `78/78` OK (`100.630s`: `47` unit + `3` bench + `28` security/chaos; real repo `84` files / `1,657` symbols / `522,815` uncapped / `500,264` baseline tokens, `99.7–99.8%` savings, `895.839 ms` cold vs `31.775 ms` unchanged; synthetic `61` files `52.392 ms` cold vs `14.097 ms` unchanged / `20.153 ms` 1-edit; mock LangGraph TTFT med `23.341 ms` read / `90.414 ms` edit).
    5. Frontend unit (`npm --prefix app test`: `test_services.js` + `test_components_and_physics.mjs`): `44/44` pass (`333.4ms`: `18` service + `26` physics/hunk/XSS/loopback).
    6. Vite build (`app/dist/`): PASS (`1.43s`; `dist/index.html` 0.70 kB, `index-BwMRpMXv.css` 66.52 kB, `index-2_9-US4W.js` 346.67 kB).
    7. `npm --prefix app run e2e` (`e2e_verify.mjs`): `ALL E2E CHECKS PASSED!` (0 orphan PIDs, port `55906` closed).
    8. `npm --prefix app run e2e:clicks` (`e2e_exhaustive_clicks.mjs`): `ALL EXHAUSTIVE CLICK CHECKS PASSED! (143 clicks, 19 assertions)` (0 orphan PIDs).
    9. `npm --prefix app run e2e:deep` (`e2e_deep_ui_matrix.mjs`): `DEEP UI MATRIX PASSED! (150 clicks, 12 keys, 64 assertions, 226 total)` (0 orphan PIDs; minor non-blocking UX notes: `SettingsModal` & `CreateProjectModal` do not close on `Escape`; Windows partial-hunk write outputs CRLF).
    10. `npm --prefix app run e2e:packaged` (`e2e_packaged_binary.mjs` against real `win-unpacked/Intellego.exe`): `ALL PACKAGED BINARY E2E CHECKS PASSED! (35 clicks, 22 assertions)` (0 orphan PIDs, port `32764` closed).
    *   Installer & Parity: `app/release/Intellego-0.1.0-win-x64.exe` (`88,429,200 B`), `.blockmap` (`93,227 B`), `resources/engine/` **9/9 SHA-256 `match=True` (`MISMATCHES=0`)**.
    *   Live daemons untouched: `http://127.0.0.1:8000/health` = `200`, `http://127.0.0.1:4173` = `200`.
    *   Audit, Benchmarks & Diff Ledger: `docs/PROJECT_AUDIT_REPORT.md` (historical 2026-10-31 baseline, superseded), `docs/LLM_COUNCIL_VERDICT.md`, `docs/V1_EDIT_AND_DIFF_LEDGER.md`, `docs/BENCHMARKS.md`, and `FUTURE_FEATURES.md` (`14/14` `[x]`).

---

## Hard Rules & Guardrails Audit (GEMINI.md §3 & §6)
1. **Local-First, Loopback-Only (§3.1):** Engine binds strictly to `127.0.0.1` on negotiated loopback port.
2. **Renderer-Engine Decoupling (§3.2):** Renderer communicates solely via `contextBridge` IPC and `127.0.0.1` HTTP/WS.
3. **Fixed V1 Stack (§3.3):** Electron + React/Vite + FastAPI + Tree-sitter + LangGraph + SQLite + NVIDIA Nemotron.
4. **Secrets Isolation (§3.4):** `.env` untracked from Git index and listed in `.gitignore`; `.env.example` holds placeholder template only; raw API keys are never returned by `/config` or exposed in the Settings UI.
5. **Gated Filesystem & Git Writes (§3.5):** Zero silent writes; all edits require valid unexpired `previewId` via `POST /edit/apply`, and Git commits require explicit user submission.
6. **Workspace Scope (§3.6):** All path validation enforces `realpath` + `commonpath` containment inside active `rootPath`.
7. **Multi-Provider LLM Layer (V3 Unlocked):** Defaults strictly to NVIDIA Nemotron (`nvidia/nemotron-3.5-lightning-30b-a3b`) while supporting OpenAI, Anthropic, Google Gemini, and Ollama via `GET /providers` and `POST /config` without ever exposing raw API keys.
8. **No CLI Entry Point (§6):** Legacy `engine/demo_cli.py` deleted.
9. **Immutable ApiResponse Envelope (§6):** All endpoints preserve `{ success, message, data?, error? }` plus additive `specVersion: "spec-v1.0.0"`.

---

## Next Actions
1. Present final completion report, E2E results, and diff ledger to the user for Final Year Project defense.

---

## Blockers
*   None.
