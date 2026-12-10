# Intellego — Implementation Progress Checklist

> Append-only checklist mirroring `docs/IMPLEMENTATION.md` V1 phases. Check off items as verified; never remove prior items.

## V1 Core Delivery
- [x] **Phase 0 — Foundation:** Monorepo structure (`app/` + `engine/`), Vite 5 + React 18, Python 3.14 FastAPI environment, `.env.example`, `.gitignore` hygiene, and test suites (`unittest` + `node --test`).
- [x] **Phase 1 — Desktop Shell & Sidecar Bootstrap:** Electron main process (`app/electron/main.cjs`) spawning and supervising FastAPI `uvicorn` on `127.0.0.1` with free-port negotiation, `/health` polling, IPC bridge (`app/electron/preload.cjs`), `"Engine failed to start"` recovery UI, and Windows `taskkill /T /F` graceful teardown.
- [x] **Phase 2 — Workspace Manager:** Open/close/status lifecycle, native OS folder picker (`dialog:openDirectory`), per-workspace SQLite initialization (`spec-v1.0.0`, `WAL` + `busy_timeout`), and persistent multi-workspace UI store.
- [x] **Phase 3 — Repository Intelligence Engine (RIE):** Real Tree-sitter AST parsing (`python`, `javascript`, `typescript`, `tsx`) extracting classes, functions, variables, imports, exports, and `dependsOn` call/import edges; SHA-256 incremental delta updates (`file_hashes`); debounced `watchdog` observer handling `RE-INDEXING` and synchronous close cleanup.
- [x] **Phase 4 — Retrieval & Context Engine:** Pure retrieval module (`engine/context_engine.py`) querying SQLite symbols, 1-hop dependency edges, `project_memory`, and recent `git log` under a token budget with last-known-good fallback during `RE-INDEXING`.
- [x] **Phase 5 — Conversation State & Memory:** Persistent `sessions`, `messages`, `project_memory`, and `schema_version` (`spec-v1.0.0`) tables; `sessionId` propagation and `/session/history` hydration; `/session/clear` and `/memory` endpoints.
- [x] **Phase 6 — Agent Runtime (LangGraph):** Real LangGraph `StateGraph` (`Planner → Coder → Reviewer`) in `engine/agent.py` with bounded revision (`max_revisions=1`), guardrail/secret verification, typed WebSocket frames (`stage`, `token`, `previews`, `error`), exponential backoff retries, and parity mock mode.
- [x] **Phase 7 — Tool Runtime:** Strict workspace containment (`realpath` + `commonpath`), unified diff previews (`POST /edit/preview`) with 1-hour TTL, gated writes (`POST /edit/apply`), and workspace-jailed read-only `search_workspace` / `read_file_slice` tools.
- [x] **Phase 8 — NVIDIA Nemotron Integration:** Sole V1 LLM integration via NVIDIA Build API with streaming support, `chat_template_kwargs` fallback, retry/backoff, and live API smoke verification.
- [x] **Phase 9 — Desktop UI & Design Systems:** System A App Shell (`.app-shell`) and System B Artifact Surfaces (`.doc-surface` DiffViewer & GraphExplorer) isolated per `GEMINI.md §10`, plus `SettingsModal` dynamic config & model alignment.
- [x] **Phase 10 — Git Integration & E2E Proof:** Working-tree status (`GET /git/status`), gated commits (`POST /git/commit`), `GitPanel`, real Playwright + Electron 33.2.1 E2E suite (`app/e2e_verify.mjs`), and complete edit/diff ledger (`docs/V1_EDIT_AND_DIFF_LEDGER.md`).

---
*Status: 100% V1 Implementation Complete & Multi-Tier Verified (2026-11-16T19:10:30Z)*  
*Verified across Backend (27/27 OK), Frontend Unit (9/9 OK), Vite Build (52 modules OK), Playwright+Electron E2E (All 2/2 journeys OK), and Live NVIDIA Nemotron Integration (OK).*
