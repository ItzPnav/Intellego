# Project Status — Intellego

## Current Snapshot
*   **Active Phase:** V1 Spec-Compliant + Interactive 1:1 Obsidian Force-Directed Semantic Knowledge Graph Complete & Verified.
*   **State:** Ready for Final Year Project Review / Defense.
*   **Key Environment Versions:**
    *   Node.js: `v22.22.0`
    *   NPM: `10.8.2`
    *   Python: `3.14.3`
    *   Electron: `33.2.1`
    *   Vite: `5.4.11`
    *   d3-force: `3.0.1`
    *   Tree-sitter: `0.26.1` (`python`, `javascript`, `typescript`, `tsx`)
    *   LangGraph: `1.2.22`
    *   Watchdog: `7.1.0`
    *   Playwright: `1.65.1`

---

## Current Status Summary (100% V1 Spec Coverage + Force Graph Visualizer)
*   **Electron Sidecar Supervisor (`app/electron/main.cjs`, `preload.cjs`):** Spawns `engine/.venv` Python `uvicorn` on `127.0.0.1` with dynamic loopback port negotiation, polls `/health`, renders a System A `"Engine failed to start"` banner with Retry recovery on failure, passes config/status via `contextBridge`, and terminates child process trees cleanly on quit (`taskkill /PID /T /F` on Windows).
*   **Repository Intelligence Engine (`engine/scanner.py`, `engine/database.py`, `engine/main.py`):** Uses real **Tree-sitter** CST/AST parsing across Python, JavaScript, TypeScript, and TSX plus non-code link/config extraction (`.md`, `.json`, `.css`, `.html`); resolves strict path/import-scoped `dependsOn` edges; serves `GET /workspace/graph` (`file` and `symbol` granularities with accurate degrees including imported zero-symbol files) and `POST /workspace/graph/layout` with SQLite `graph_layout` warm-start persistence across incremental and full re-indexes; runs a debounced `watchdog` observer toggling `RE-INDEXING` with synchronous `.stop()` cleanup on `/workspace/close`.
*   **Interactive Knowledge Graph Visualizer (`app/src/utils/graphPhysics.js`, `app/src/components/doc-surface/GraphExplorer.jsx`, `app/src/styles/doc-surface.css`):** High-DPI single-canvas `d3-force` engine matching 1:1 Obsidian Graph View physics (phyllotaxis spiral placement, radial center gravity producing the outer orphan halo, Barnes-Hut repulsion, degree-weighted spring links, 300-tick cooling to 0% idle CPU, fixed-60Hz timestep accumulator with display-Hz zero-latency drag), strict Design System B archival styling (CSS custom properties only), hover focus dimming, click-to-expand AST symbols, screen-space collision-free zoom-LOD labels, collapsible Forces & Display drawer, and `TABLE ONLY` -> `split` row-click fly-to-node focus.
*   **Persistence & Versioning (`engine/database.py`):** Configured with `WAL` mode, `PRAGMA foreign_keys = ON`, `busy_timeout = 5000`, `schema_version` (`spec-v1.0.0`), `file_hashes`, `graph_layout`, and `project_memory`.
*   **Context Engine (`engine/context_engine.py`):** Pure retrieval boundary pulling matched symbols, 1-hop `depends_on` neighbors, `project_memory`, and recent `git log` under a token budget, with immediate last-known-good fallback while `RE-INDEXING`.
*   **LangGraph Agent Runtime (`engine/agent.py`):** Real LangGraph `StateGraph` (`Planner → Coder → Reviewer`, max 1 revision loop) supporting live NVIDIA Nemotron (`nvidia/nemotron-3.5-lightning-30b-a3b`) with exponential backoff + `chat_template_kwargs` fallback, as well as deterministic mock mode; emits typed WebSocket frames (`stage`, `token`, `previews`, `error`) strictly after Reviewer validation.
*   **Tool Runtime & Safety Gates (`engine/tool_runtime.py`):** Enforces `realpath` + `commonpath` workspace containment, 1-hour-TTL unified diffs (`POST /edit/preview` → `POST /edit/apply`), and workspace-jailed read-only `search_workspace` / `read_file_slice` (`POST /tool/search`). Deleted `engine/demo_cli.py`.
*   **Verification & Ledger:**
    *   Backend suite (`engine/test_suite.py`): `36/36` passing.
    *   Frontend unit suite (`app/test_services.js`): `15/15` passing.
    *   Frontend production Vite build (`app/dist/`): clean (57 modules).
    *   Live Electron 33.2.1 + Playwright verification: full desktop E2E (`app/e2e_verify.mjs`) + live repository graph visual/interactive suite (0 console/page errors, 0 orphan PIDs) passing.
    *   Live NVIDIA Nemotron smoke check: `Planner → Coder → Reviewer` approved and returned live answer.
    *   Audit & Diff Ledger: `docs/LLM_COUNCIL_VERDICT.md` and `docs/V1_EDIT_AND_DIFF_LEDGER.md`.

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
