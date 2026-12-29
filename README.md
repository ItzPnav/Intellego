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

It pairs an Electron + React desktop UI with a supervised local FastAPI sidecar that builds a persistent **Semantic Knowledge Graph** via Tree-sitter, retrieves minimal task context through a dedicated **Context Engine**, orchestrates reasoning through a **LangGraph (`Planner → Coder → Reviewer`)** workflow powered by **NVIDIA Nemotron**, and gates every file or git mutation behind an explicit diff preview and approval step.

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
│  - Workspace Projects Grid  │                    │  3. Agent Runtime (LangGraph) │
│  - Streaming Chat Panel     │                    │  4. Tool Runtime (jailed/TTL) │
│  - Git & Settings Panels    │                    └───────────────┬───────────────┘
│  System B (.doc-surface)    │                                    ↓
│  - Diff-Before-Apply Viewer │                    SQLite (WAL, symbols, edges,
│  - Knowledge Graph Explorer │                    file_hashes, memory, spec-v1)
└─────────────────────────────┘                                    ↓
                                                   NVIDIA Nemotron (sole V1 LLM)
```

---

# <img src="https://raw.githubusercontent.com/tabler/tabler-icons/main/icons/outline/sparkles.svg" width="22" height="22" align="center"/> **Features**

### <img src="https://raw.githubusercontent.com/tabler/tabler-icons/main/icons/outline/message-circle.svg" width="18" height="18" align="center"/> AI Chat
Ask architecture and implementation questions grounded in the Semantic Knowledge Graph over `WS /chat/stream`, with live LangGraph stage indicators, markdown rendering, and persistent SQLite session history.

### <img src="https://raw.githubusercontent.com/tabler/tabler-icons/main/icons/outline/topology-star.svg" width="18" height="18" align="center"/> Semantic Knowledge Graph
Tree-sitter parses Python, JavaScript, TypeScript, and TSX files into AST symbols and `dependsOn` edges persisted in SQLite (`WAL` mode), updated incrementally via SHA-256 hashes and a debounced `watchdog` observer.

### <img src="https://raw.githubusercontent.com/tabler/tabler-icons/main/icons/outline/filter.svg" width="18" height="18" align="center"/> Context Engine
Retrieves matched symbols, 1-hop dependency neighbors, persisted `project_memory`, and recent `git log` commits under a strict token ceiling, serving last-known-good context while `RE-INDEXING`.

### <img src="https://raw.githubusercontent.com/tabler/tabler-icons/main/icons/outline/git-branch.svg" width="18" height="18" align="center"/> Agent Runtime
A real LangGraph `StateGraph` (`Planner → Coder → Reviewer`) calls NVIDIA Nemotron with exponential backoff and a bounded revision loop before emitting reviewer-approved responses and `<proposed_change>` blocks.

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
| Agent Orchestration | LangGraph `StateGraph` (`Planner → Coder → Reviewer`) |
| Persistence | SQLite (`WAL` mode, `spec-v1.0.0` schema, `file_hashes`, `graph_layout`, `project_memory`) |
| LLM Provider | NVIDIA Nemotron (`nvidia/nemotron-3.5-lightning-30b-a3b`, Build API) |
| CI & Quality | GitHub Actions (`ubuntu-latest`, `windows-latest`), Ruff 0.17, ESLint 10, Playwright 1.66 |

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

6. **Run the full verification suites (backend, benchmarks, lint, frontend, build, and Electron E2E):**

```bash
engine/.venv/Scripts/python -m unittest engine/test_suite.py engine/test_benchmarks.py
engine/.venv/Scripts/ruff check engine/
cd app && node node_modules/eslint/bin/eslint.js src --quiet && cd ..
npm --prefix app test
npm --prefix app run build
npm --prefix app run e2e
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
* Run `npm --prefix app run build` before launching packaged/production Electron (`NODE_ENV=production`) or running `npm --prefix app run e2e`.
* `app/electron-builder.yml` excludes `.venv`, `__pycache__`, `.env*`, `.intellego`, `test_*.py`, `test_preview_demo.txt`, `*.pyc`, `*.pyo`, `.pytest_cache`, and `.ruff_cache` from `resources/engine/`, and `electron-updater` stays opt-in (`autoDownload = false`, feed required).

---

# <img src="https://raw.githubusercontent.com/tabler/tabler-icons/main/icons/outline/plug.svg" width="22" height="22" align="center"/> **API Endpoints**

### Workspace

```
GET  /health                — Engine health probe and active spec version
POST /workspace/open        — Open or create a Workspace and start incremental watcher
POST /workspace/close       — Close Workspace, stop watcher, and clear pending previews
GET  /workspace/status      — Current Workspace state (UNOPENED/OPENING/INDEXING/READY/RE-INDEXING/ERROR/CLOSED)
POST /workspace/index       — Run incremental Tree-sitter index (or force full rescan)
GET  /workspace/symbols     — Query persisted SQLite SymbolNodes by kind or text
GET  /workspace/graph       — Retrieve file or symbol dependency graph JSON
POST /workspace/graph/layout — Persist warm-start node coordinates in SQLite
```

### Chat & Sessions

```
WS   /chat/stream           — Bidirectional streamed LangGraph chat (stage, token, previews, error frames)
POST /chat/stream           — HTTP chunked streaming fallback
GET  /session/history       — Retrieve persisted message history for a Session
POST /session/clear         — Clear messages for the active or specified Session
GET  /memory                — List persisted Project Memory entries for the active Workspace
POST /memory                — Upsert a Project Memory convention or decision
GET  /config                — Read effective engine configuration (masked API key state)
POST /config                — Update runtime model/API configuration
```

### Editing & Git

```
POST /edit/preview          — Generate a 1-hour-TTL unified diff preview without writing to disk
POST /edit/apply            — Apply a previously previewed edit by valid previewId
POST /tool/search           — Workspace-scoped read-only code search
POST /docs/generate         — Preview-only README.md or ARCHITECTURE.md generator (returns previewId)
GET  /git/status            — Current git working-tree status for the Workspace
GET  /git/branches          — Read-only current and local git branches
GET  /git/log               — Read-only recent git commits (limit clamped 1..200)
GET  /git/blame             — Read-only workspace-jailed line-level git blame
GET  /git/stashes           — Read-only git stash list
POST /git/commit            — Stage and commit approved changes
POST /git/branch/create     — Approval-gated branch creation (requires approved: true)
POST /git/checkout          — Approval-gated local branch checkout (requires approved: true)
POST /git/stash             — Approval-gated git stash push (requires approved: true)
POST /git/stash/pop         — Approval-gated git stash pop (requires approved: true)
```

---

# <img src="https://raw.githubusercontent.com/tabler/tabler-icons/main/icons/outline/map.svg" width="22" height="22" align="center"/> **Roadmap**

* [ ] Full multi-agent runtime (Architect, Tester, Debugger, Security Auditor, Documenter)
* [ ] Skills system (`/architect`, `/reviewer`, `/security`, `/tester`, `/explain`, `/commit`)
* [ ] Testing automation and security analysis
* [ ] Dedicated multi-file refactoring engine
* [ ] Plugin SDK
* [ ] Empty-repo project generation
* [ ] Advanced documentation (API specs, sequence/Mermaid diagrams, migration guides)
* [ ] Cross-platform installer packaging (`electron-builder`) and auto-update delivery
* [ ] Cloud sync and shared team memory
* [ ] Multi-provider LLM support (OpenAI, Anthropic, Google, Ollama, local)
* [ ] Enterprise multi-seat governance and SSO
* [ ] IDE companion extensions (VS Code, JetBrains, Neovim)
* [ ] CI/CD agent integrations (GitHub Actions, Jira, Slack, Linear)
* [ ] Repository analytics dashboards and live multi-user collaboration

---

# <img src="https://raw.githubusercontent.com/tabler/tabler-icons/main/icons/outline/lock.svg" width="22" height="22" align="center"/> **Security Notes**

* API keys live in `.env` only, are ignored by Git, and are never hardcoded, logged, or exposed via `/config` or the Settings modal.
* The FastAPI sidecar is bound exclusively to `127.0.0.1` — no external host or network peer can connect to it.
* Every filesystem write and generated doc (`POST /docs/generate`) requires a prior `POST /edit/preview` and explicit user approval via `POST /edit/apply`; mutating git endpoints require `approved: true`.
* Tool calls validate `realpath` and `commonpath` against the active Workspace root and execute git via list args with no `shell=True`, rejecting traversal attempts outright.

---

# <img src="https://raw.githubusercontent.com/tabler/tabler-icons/main/icons/outline/folder.svg" width="22" height="22" align="center"/> **Folder Structure**

```
intellego/
│
├── .github/workflows/ci.yml    # Blocking Ruff, ESLint, unittest, Node test, and Vite build CI
├── app/                        # Electron main/preload + electron-builder.yml + eslint.config.js + React/Vite renderer + e2e_verify.mjs
├── engine/                     # FastAPI sidecar: database, Tree-sitter RIE, Context Engine, LangGraph, Tool Runtime, pyproject.toml, benchmarks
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
* **LangGraph** — stateful `Planner → Coder → Reviewer` orchestration
* **SQLite** — embedded WAL-mode per-workspace persistence
* **NVIDIA Nemotron (Build API)** — sole V1 LLM provider

---

# Made with passion by **Kattu**

> *Understand the repo once, act on it forever — no more re-reading the same codebase on every question.*
