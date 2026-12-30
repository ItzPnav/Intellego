# <img src="https://raw.githubusercontent.com/tabler/tabler-icons/main/icons/outline/brain.svg" width="28" height="28" align="center"/> **Intellego**

### *Native AI desktop engineer that understands your repo instead of re-reading it every time*

<div align="center">
<img src="https://img.shields.io/badge/Shell-Electron-47848F?style=for-the-badge">
<img src="https://img.shields.io/badge/Renderer-React%20%2B%20Vite-61DAFB?style=for-the-badge&labelColor=20232A">
<img src="https://img.shields.io/badge/Engine-FastAPI-009688?style=for-the-badge">
<img src="https://img.shields.io/badge/Parser-Tree--sitter-4B8BBE?style=for-the-badge">
<img src="https://img.shields.io/badge/Agents-LangGraph-1C3C3C?style=for-the-badge">
<img src="https://img.shields.io/badge/Storage-SQLite-003B57?style=for-the-badge">
<img src="https://img.shields.io/badge/LLM-NVIDIA%20Nemotron-76B900?style=for-the-badge">
</div>

---

# <img src="https://raw.githubusercontent.com/tabler/tabler-icons/main/icons/outline/info-circle.svg" width="22" height="22" align="center"/> **Overview**

**Intellego** is a native desktop AI software-engineering platform for developers who need real, unsandboxed access to their own codebase — not a terminal-only assistant, not a browser-sandboxed web app.

It pairs an Electron + React desktop UI with a supervised local FastAPI sidecar that builds a persistent **Semantic Knowledge Graph** via Tree-sitter, retrieves minimal task context through a dedicated **Context Engine**, orchestrates reasoning through an 8-node **LangGraph Multi-Agent Runtime** (`Planner`, `Architect`, `Debugger`, `Security Auditor`, `Tester`, `Documenter`, `Coder`, `Reviewer`) across **NVIDIA Nemotron** (default) and V3 multi-provider adapters (OpenAI, Anthropic, Google Gemini, Ollama), and gates every file, refactor, scaffold, test, or git mutation behind an explicit diff preview and approval step.

> Local-first by design: everything except the NVIDIA Nemotron API call runs on `127.0.0.1` on the developer's own machine.

---

# <img src="https://raw.githubusercontent.com/tabler/tabler-icons/main/icons/outline/sitemap.svg" width="22" height="22" align="center"/> **Architecture**

```
Repository (on disk)
            ↓
Electron Main (Sidecar Supervisor) ──spawns/healthcheck──→ FastAPI Sidecar (127.0.0.1:<port>)
            │ IPC (preload contextBridge)                         ↓
            ▼                                      ┌───────────────────────────────┐
Electron Renderer (React + Vite) ◄──HTTP/WS──►     │  1. Repository Intelligence   │
┌─────────────────────────────┐                    │     (Tree-sitter + watchdog)  │
│  System A (App Shell)       │                    │  2. Context Engine (LKG/cap)  │
│  - Workspace Projects Grid  │                    │  3. Multi-Agent LangGraph     │
│  - Streaming Chat + Skills  │                    │  4. Tool, SAST & Refactor     │
│  - Git, Studio & Settings   │                    │  5. Governance, Sync & Collab │
│  System B (.doc-surface)    │                    └───────────────┬───────────────┘
│  - Diff-Before-Apply Viewer │                                    ↓
│  - Knowledge Graph Explorer │                    SQLite (WAL, symbols, edges,
└─────────────────────────────┘                    audit_logs, plugins, spec-v1)
                                                                   ↓
                                                   Nemotron (default) / OpenAI /
                                                   Anthropic / Gemini / Ollama
```

---

# <img src="https://raw.githubusercontent.com/tabler/tabler-icons/main/icons/outline/sparkles.svg" width="22" height="22" align="center"/> **Features**

### <img src="https://raw.githubusercontent.com/tabler/tabler-icons/main/icons/outline/message-circle.svg" width="18" height="18" align="center"/> AI Chat
Ask architecture and implementation questions grounded in the Semantic Knowledge Graph over `WS /chat/stream`, with live LangGraph stage indicators, markdown rendering, and persistent SQLite session history.

### <img src="https://raw.githubusercontent.com/tabler/tabler-icons/main/icons/outline/topology-star.svg" width="18" height="18" align="center"/> Semantic Knowledge Graph
Tree-sitter parses Python, JavaScript, TypeScript, and TSX files into AST symbols and `dependsOn` edges persisted in SQLite (`WAL` mode), updated incrementally via SHA-256 hashes and a debounced `watchdog` observer.

### <img src="https://raw.githubusercontent.com/tabler/tabler-icons/main/icons/outline/filter.svg" width="18" height="18" align="center"/> Context Engine
Retrieves matched symbols, 1-hop dependency neighbors, persisted `project_memory`, and recent `git log` commits under a strict token ceiling, serving last-known-good context while `RE-INDEXING`.

### <img src="https://raw.githubusercontent.com/tabler/tabler-icons/main/icons/outline/git-branch.svg" width="18" height="18" align="center"/> Multi-Agent Runtime & Skills
An 8-node LangGraph `StateGraph` (`Planner`, `Architect`, `Debugger`, `Security Auditor`, `Tester`, `Documenter`, `Coder`, `Reviewer`) powers slash skills (`/architect`, `/reviewer`, `/security`, `/tester`, `/debugger`, `/documenter`, `/explain`, `/commit`) and declarative Plugin SDK extensions while preserving the 3-stage core loop.

### <img src="https://raw.githubusercontent.com/tabler/tabler-icons/main/icons/outline/shield-lock.svg" width="18" height="18" align="center"/> Security, Testing & Graph Refactoring
Run CWE-tagged static security scans, generate AST-grounded unit test previews, execute env-scrubbed approval-gated test runners, scaffold empty repositories, and preview multi-file symbol renames, module extractions, OpenAPI specs, and Mermaid diagrams.

### <img src="https://raw.githubusercontent.com/tabler/tabler-icons/main/icons/outline/building-arch.svg" width="18" height="18" align="center"/> Enterprise Governance, Team Sync & Analytics
Switch across NVIDIA Nemotron, OpenAI, Anthropic, Google Gemini, and local Ollama models, verify HS256 OIDC/SSO seats with RBAC and SHA-256 hash-chained audit logs, sync signed Team Memory bundles, connect loopback IDE companions, and inspect repository analytics with live WebSocket collaboration.

### <img src="https://raw.githubusercontent.com/tabler/tabler-icons/main/icons/outline/diff.svg" width="18" height="18" align="center"/> Diff-Before-Apply Editing
Every proposed edit generates a 1-hour-TTL unified diff preview (`POST /edit/preview`) rendered in the isolated System B `DiffViewer` with per-hunk `INCLUDED`/`REJECTED` toggles. Partial selections reconstruct target content and re-preview through `POST /edit/preview` before explicit `POST /edit/apply` approval — never writing directly to disk.

### <img src="https://raw.githubusercontent.com/tabler/tabler-icons/main/icons/outline/device-desktop.svg" width="18" height="18" align="center"/> Native Desktop Shell
Electron main spawns and health-checks the Python sidecar on `127.0.0.1`, passes the negotiated port to React via `contextBridge` IPC, surfaces startup failures with recovery retry, terminates the process tree on quit, and packages via `electron-builder` with opt-in `electron-updater` support.

---

# <img src="https://raw.githubusercontent.com/tabler/tabler-icons/main/icons/outline/stack-2.svg" width="22" height="22" align="center"/> **Tech Stack**

| Layer | Technology |
|-------|------------|
| Desktop Shell | Electron 33 (`main.cjs` sidecar supervisor, `preload.cjs` IPC, `electron-builder` 26, `electron-updater` 6) |
| Renderer UI | React 18 + Vite 5 + `d3-force` (System A App Shell + System B `.doc-surface`) |
| Backend Engine | Python 3.14 + FastAPI + Uvicorn (`127.0.0.1` loopback-only) |
| Code Parsing | Tree-sitter 0.26 (`python`, `javascript`, `typescript`, `tsx`) + `watchdog` |
| Agent Orchestration | LangGraph `StateGraph` (8-node Multi-Agent Runtime + Slash Skills + Plugin SDK) |
| Persistence | SQLite (`WAL` mode, `spec-v1.0.0`, `symbols`, `file_hashes`, `graph_layout`, `project_memory`, `plugins`, `governance_policies`, `audit_logs`, `collab_annotations`) |
| LLM Providers | NVIDIA Nemotron (default), OpenAI, Anthropic Claude, Google Gemini, Ollama / Local Loopback |
| CI & Quality | GitHub Actions (`ubuntu-latest`, `windows-latest`), Ruff 0.17, ESLint 10 (`--max-warnings=0`), Playwright 1.66 |

---

# <img src="https://raw.githubusercontent.com/tabler/tabler-icons/main/icons/outline/terminal-2.svg" width="22" height="22" align="center"/> **Setup**

1. **Clone the repository:**

```bash
git clone https://github.com/ItzPnav/intellego.git
cd intellego
```

2. **Install renderer and Electron dependencies:**

```bash
cd app && npm install
```

3. **Create the Python virtual environment and install engine dependencies:**

```bash
cd ../engine
python -m venv .venv
.venv/Scripts/python -m pip install -r requirements.txt
```

4. **Configure environment variables at the project root:**

```bash
cp .env.example .env
# Fill in NEMOTRON_API_KEY inside .env (never commit .env)
```

5. **Run the desktop application (automatically spawns the FastAPI sidecar):**

```bash
npm --prefix app run dev
```

6. **Run the full verification suites (backend, security/chaos, benchmarks, lint, frontend, build, and all 4 E2E suites):**

```bash
engine/.venv/Scripts/python -m unittest engine/test_suite.py engine/test_benchmarks.py engine/test_security_and_chaos.py
engine/.venv/Scripts/ruff check engine/
cd app && node node_modules/eslint/bin/eslint.js src --max-warnings=0 && cd ..
npm --prefix app test
npm --prefix app run build
npm --prefix app run e2e
npm --prefix app run e2e:clicks
npm --prefix app run e2e:deep
npm --prefix app run e2e:packaged
```

7. **Build packaged desktop artifacts (Windows unpacked / NSIS installer):**

```bash
npm --prefix app run pack
npm --prefix app run dist:win
```

---

# <img src="https://raw.githubusercontent.com/tabler/tabler-icons/main/icons/outline/shield-check.svg" width="22" height="22" align="center"/> **Production Tips**

* Keep `NEMOTRON_API_KEY` inside `.env` only — `.gitignore` excludes `.env`, `.venv/`, `.intellego/`, `__pycache__/`, `.codegraph/`, `app/dist/`, and `app/release/`.
* Keep the FastAPI sidecar bound strictly to `127.0.0.1`; Electron negotiates free loopback ports automatically and cleans up child trees on quit.
* Keep SQLite `WAL` mode and `busy_timeout=5000` active so debounced `watchdog` incremental updates and read queries never collide.
* Run `npm --prefix app run build` before launching packaged/production Electron (`NODE_ENV=production`) or running `e2e` / `e2e:clicks`.
* `app/electron-builder.yml` bundles 9 clean files in `resources/engine/` (including `v2_v3.py`, byte-for-byte SHA-256 verified) while excluding `.venv`, `__pycache__`, `.env*`, `.intellego`, `test_*.py`, `test_preview_demo.txt`, `*.pyc`, `*.pyo`, `.pytest_cache`, and `.ruff_cache`; `electron-updater` stays opt-in (`autoDownload = false`, feed required).

---

# <img src="https://raw.githubusercontent.com/tabler/tabler-icons/main/icons/outline/plug.svg" width="22" height="22" align="center"/> **API Endpoints**

### Workspace

```
GET    /health                  — Engine health probe and active spec version
POST   /workspace/open          — Open or create a Workspace and start incremental watcher
POST   /workspace/close         — Close Workspace, stop watcher, and clear pending previews
GET    /workspace/status        — Current Workspace state (UNOPENED/OPENING/INDEXING/READY/RE-INDEXING/ERROR/CLOSED)
POST   /workspace/index         — Run Tree-sitter index and refresh SHA-256 file hashes
GET    /workspace/symbols       — Query persisted SQLite SymbolNodes by kind or text
GET    /workspace/graph         — Retrieve file or symbol dependency graph JSON
POST   /workspace/graph/layout  — Persist warm-start node coordinates in SQLite
GET    /analytics/dashboard     — Compute repository analytics, fan-in/fan-out hotspots, cycles, and token savings
GET    /ide/companions          — Loopback IDE companion metadata (VS Code, Neovim, JetBrains)
POST   /ide/context             — Query 1-hop callers, callees, and file slices for IDE companions
```

### Chat & Sessions

```
WS     /chat/stream             — Bidirectional streamed LangGraph chat (stage, token, previews, error frames)
POST   /chat/stream             — HTTP chunked streaming fallback
GET    /agents                  — List all 8 V1/V2 LangGraph specialist agents and execution modes
GET    /skills                  — List built-in and Plugin SDK slash skills
GET    /plugins                 — List discovered and SQLite-registered workspace plugins
POST   /plugins/register        — Validate and register a declarative Plugin SDK manifest
DELETE /plugins/{plugin_id}     — Remove a registered plugin
GET    /providers               — List Multi-Provider LLM catalog and active credential readiness
GET    /session/history         — Retrieve persisted message history for a Session
POST   /session/clear           — Clear messages for the active or specified Session
GET    /memory                  — List persisted Project Memory entries for the active Workspace
POST   /memory                  — Upsert a Project Memory convention or decision
GET    /memory/sync/export      — Export SHA-256 / HMAC-SHA256 signed shared Team Memory bundle
POST   /memory/sync/import      — Approval-gated import of signed Team Memory bundle
POST   /memory/sync/push        — Approval-gated, SSRF-checked HTTPS push of Team Memory bundle
POST   /memory/sync/pull        — Approval-gated, SSRF-checked HTTPS pull of Team Memory bundle
GET    /governance/policy       — Retrieve active RBAC seat role, protected path globs, and SSO policy
POST   /governance/policy       — Update workspace RBAC policy (admin role required)
GET    /governance/audit        — Retrieve SHA-256 hash-chained audit trail and chain integrity status
POST   /governance/sso/verify   — Verify HS256 OIDC/SSO JWT and activate verified seat
WS     /collab/room             — Live multi-user collaboration presence and cursor sync
GET    /collab/state            — Active collaboration peers and shared file/preview review annotations
POST   /collab/annotations      — Add workspace-jailed collaboration annotation (403 PATH_TRAVERSAL_DENIED on escape)
POST   /collab/annotations/resolve — Resolve or reopen a collaboration review annotation
GET    /config                  — Read effective engine configuration (masked API key state)
POST   /config                  — Switch active LLM provider, model, or runtime API configuration
```

### Editing & Git

```
POST   /edit/preview            — Generate a 1-hour-TTL unified diff preview without writing to disk
POST   /edit/apply              — Apply a previously previewed edit by valid previewId (RBAC & protected-glob enforced)
POST   /refactor/preview        — Multi-file graph refactoring previews (rename_symbol, extract_module, dead_code_scan)
POST   /project/generate        — Empty-repo multi-file project scaffold previews (python-fastapi, react-vite, node-service)
POST   /security/scan           — Static SAST, CWE, secret, and unpinned-dependency workspace scanner
POST   /testing/generate        — AST-grounded unit test suite preview generator
POST   /testing/run             — Approval-gated, secret-scrubbed workspace test runner (unittest, pytest, node)
POST   /tool/search             — Workspace-scoped read-only code search
POST   /docs/generate           — Preview-only generator for README.md, ARCHITECTURE.md, API_SPEC.md, DIAGRAMS.md, MIGRATION_GUIDE.md
POST   /cicd/workflow/preview   — Preview-only GitHub Actions CI workflow generator
POST   /integrations/payload    — Build structured payloads for GitHub, Jira, Linear, and Slack
POST   /integrations/dispatch   — Approval-gated, SSRF-checked webhook dispatcher
GET    /git/status              — Current git working-tree status for the Workspace
GET    /git/diff                — Current git working-tree unified diff (excluding .intellego/)
GET    /git/branches            — Read-only current and local git branches
GET    /git/log                 — Read-only recent git commits (limit clamped 1..200)
GET    /git/blame               — Read-only workspace-jailed line-level git blame
GET    /git/stashes             — Read-only git stash list
POST   /git/commit              — Stage and commit approved changes
POST   /git/branch/create       — Approval-gated branch creation (requires approved: true)
POST   /git/checkout            — Approval-gated local branch checkout (requires approved: true)
POST   /git/stash               — Approval-gated git stash push (requires approved: true)
POST   /git/stash/pop           — Approval-gated git stash pop (requires approved: true)
```

---

# <img src="https://raw.githubusercontent.com/tabler/tabler-icons/main/icons/outline/map.svg" width="22" height="22" align="center"/> **Roadmap**

* [x] Full multi-agent runtime (Architect, Tester, Debugger, Security Auditor, Documenter)
* [x] Skills system (`/architect`, `/reviewer`, `/security`, `/tester`, `/explain`, `/commit`)
* [x] Testing automation and security analysis
* [x] Dedicated multi-file refactoring engine
* [x] Plugin SDK
* [x] Empty-repo project generation
* [x] Advanced documentation (API specs, sequence/Mermaid diagrams, migration guides)
* [x] Cross-platform installer packaging (`electron-builder`) and auto-update delivery
* [x] Cloud sync and shared team memory
* [x] Multi-provider LLM support (OpenAI, Anthropic, Google, Ollama, local)
* [x] Enterprise multi-seat governance and SSO
* [x] IDE companion extensions (VS Code, JetBrains, Neovim)
* [x] CI/CD agent integrations (GitHub Actions, Jira, Slack, Linear)
* [x] Repository analytics dashboards and live multi-user collaboration

---

# <img src="https://raw.githubusercontent.com/tabler/tabler-icons/main/icons/outline/lock.svg" width="22" height="22" align="center"/> **Security Notes**

* API keys live in `.env` only, are ignored by Git, and are never hardcoded, logged, or exposed via `/config` or the Settings modal.
* The FastAPI sidecar is bound exclusively to `127.0.0.1` — no external host or network peer can connect to it.
* Every filesystem write (`edit`, `testing/generate`, `refactor/preview`, `project/generate`, `docs/generate`, `cicd/workflow/preview`) requires a prior `POST /edit/preview` and explicit user approval via `POST /edit/apply`; mutating git endpoints require `approved: true`.
* Tool calls and collaboration annotations validate `realpath` and `commonpath` against the active Workspace root (`403 PATH_TRAVERSAL_DENIED` on escape) and execute git via list args with no `shell=True`.

---

# <img src="https://raw.githubusercontent.com/tabler/tabler-icons/main/icons/outline/folder.svg" width="22" height="22" align="center"/> **Folder Structure**

```
intellego/
│
├── .github/workflows/ci.yml    # Blocking Ruff, ESLint (--max-warnings=0), unittest, Node test, and Vite build CI
├── app/                        # Electron main/preload + electron-builder.yml + eslint.config.js + React/Vite renderer (incl. Studio) + 4 Playwright E2E suites + physics/XSS unit tests
├── engine/                     # FastAPI sidecar: database, Tree-sitter RIE, Context Engine, 8-node LangGraph, Tool Runtime, v2_v3 engine, benchmarks, security & chaos suite
├── extensions/                 # Loopback (127.0.0.1) IDE companions for VS Code, Neovim (Lua), and JetBrains (plugin.xml)
├── docs/                       # PROJECT.md, FEATURES.md, SPEC.md, IMPLEMENTATION.md, PRD.md, BENCHMARKS.md, LLM_COUNCIL_VERDICT.md, V1_EDIT_AND_DIFF_LEDGER.md
├── Final Year Project Memory/  # Obsidian project memory vault (Content/, Intellego/)
├── .env.example                # Non-secret environment variable template
├── FUTURE_FEATURES.md          # Append-only V2/V3 roadmap
├── PROGRESS.md                 # Append-only V1 completion checklist
├── HOW_TO_RUN.md               # Quickstart, verification, and packaging commands
└── README.md
```

---

# <img src="https://raw.githubusercontent.com/tabler/tabler-icons/main/icons/outline/git-branch.svg" width="22" height="22" align="center"/> **Contributing**

PRs and issues are welcome. Fork freely and build on top of this.

---

# <img src="https://raw.githubusercontent.com/tabler/tabler-icons/main/icons/outline/scale.svg" width="22" height="22" align="center"/> **License**

MIT License — use freely.

---

# <img src="https://raw.githubusercontent.com/tabler/tabler-icons/main/icons/outline/heart.svg" width="22" height="22" align="center"/> **Credits**

* **Electron** — native desktop shell, sidecar supervision, and OS dialogs
* **Tree-sitter** — multi-language AST parsing (`python`, `javascript`, `typescript`, `tsx`)
* **LangGraph** — stateful 8-node multi-agent orchestration (`Planner → Architect/Debugger/Security/Tester/Documenter/Coder → Reviewer`)
* **SQLite** — embedded WAL-mode per-workspace persistence
* **NVIDIA Nemotron (Build API)** — default LLM provider alongside V3 multi-provider adapters (OpenAI, Anthropic, Google Gemini, Ollama)

---

# Made with passion by **Kattu**

> *Understand the repo once, act on it forever — no more re-reading the same codebase on every question.*
