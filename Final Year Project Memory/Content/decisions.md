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

---

## 14. Full V2 & V3 Scope Approved with Multi-Provider Adapter & Preview-Gated Generators
*   **Decision:** Expand Intellego beyond V1's sole-Nemotron constraint to include the full V2 (8/8) and V3 (6/6) roadmap (`engine/v2_v3.py`, `EngineeringPanel.jsx`, `extensions/`), including a multi-provider LLM adapter (Nemotron default; OpenAI, Anthropic, Google, Ollama, local), while keeping ALL file-writing actions (`testing/generate`, `refactor/preview`, `project/generate`, `docs/generate`, `cicd/workflow/preview`) routed strictly through `tool_runtime.create_edit_preview(...)` and enforcing HTTP `403 PATH_TRAVERSAL_DENIED` on `POST /collab/annotations`.
*   **Rationale:** Explicitly directed by the user to complete V2+V3 while preserving local-first loopback safety (`127.0.0.1`), zero silent disk writes, and strict workspace containment.
*   **Date:** 2026-12-29
*   **Revisit Date:** Permanent safety boundary; revisit provider defaults as model catalogs evolve.

---

## 15. Zero-Hex System A CSS Tokens & Blocking `--max-warnings=0` ESLint Gate
*   **Decision:** Migrate all 29 remaining hardcoded hex literals in `app/src/styles/app.css` and JSX components to semantic `tokens.css` variables (`--color-success`, `--color-warning`, `--color-danger`, `--color-info`, `--color-inverse-*`, `--color-on-accent`, `--color-neutral-dim`), resolve `agentRuntime.js` engine URLs with loopback-validated `window.__INTELLEGO_ENGINE_URL__` / `VITE_ENGINE_URL` fallback, and enforce `npx eslint src --max-warnings=0` as a blocking gate in `.github/workflows/ci.yml`.
*   **Rationale:** Achieves strict `GEMINI.md §10.3` token compliance (`HEX_COUNT=0`), enables reliable browser-hosted Vite Playwright click verification (`app/e2e_exhaustive_clicks.mjs`) against dynamic loopback ports, and prevents warning drift in CI.
*   **Date:** 2026-12-29
*   **Revisit Date:** Permanent frontend hygiene invariant.

---

## 16. Wave 5 Security Hardening: SSRF Validation, Encoded Null-Byte Rejection, Audit Chain Lock & Link Sanitization
*   **Decision:** Close all 5 real defects exposed by Wave 5 adversarial/chaos and component suites: (1) validate `POST /config` `apiBase` via `v2_v3.validate_outbound_url(..., allow_loopback_http=True)` (`400 UNSAFE_PROVIDER_URL`), (2) reject raw/percent-encoded null bytes (`\x00`/`%00`) and percent-decoded traversal paths in `tool_runtime._resolve_candidate_path`, (3) serialize `database.append_audit_log` with `threading.RLock()` to guarantee a linear SHA-256 hash chain under concurrent writes, (4) enforce strict URL scheme allowlisting (`http`/`https`/`mailto`/relative) in `MarkdownRenderer.jsx` `sanitizeLinkUrl()`, and (5) normalize punctuation-only titles to `'New chat'` in `workspaceService.generateChatTitle()`.
*   **Rationale:** Defense-in-depth caught real concurrency, SSRF, XSS, and path-decoding edge cases; keeping fixes minimal and backed by permanent regression suites (`engine/test_security_and_chaos.py`, `app/test_components_and_physics.mjs`) blocks regressions in CI.
*   **Date:** 2026-12-29
*   **Revisit Date:** Permanent security invariants.

---

## 17. Packaged Release SHA-256 Parity & Ephemeral-Port E2E Isolation
*   **Decision:** Verify byte-for-byte SHA-256 parity between `engine/` and `app/release/win-unpacked/resources/engine/` after every backend edit before releasing, and bind all E2E suites (`e2e_verify.mjs`, `e2e_exhaustive_clicks.mjs`, `e2e_deep_ui_matrix.mjs`, `e2e_packaged_binary.mjs`) to ephemeral loopback `127.0.0.1` ports with `PYTHONDONTWRITEBYTECODE=1` so tests never touch live user daemons (`8000`/`4173`) or pollute packaged engine directories.
*   **Rationale:** Caught a real stale `database.py` in `win-unpacked/resources/engine/` during Wave 5 verification; guarantees the shipped Windows installer matches tested source byte-for-byte.
*   **Date:** 2026-12-29
*   **Revisit Date:** Permanent release engineering contract.

---

## 14. V2 Multi-Agent/Refactor/SAST/Plugin Architecture & V3 Multi-Provider/Governance/Sync Design
*   **Decision:** Expand LangGraph conditionally from `planner` through 5 V2 specialist nodes (`architect`, `debugger`, `security_auditor`, `tester`, `documenter`) when slash skills or `agentMode="full"` are invoked while keeping `planner → coder → reviewer` as the default `core` path; gate all V2 multi-file refactors, empty-repo scaffolds, test generations, advanced docs, and V3 CI/CD workflows exclusively through `tool_runtime.create_edit_preview(...)`; validate Plugin SDK manifests declaratively (blocking ReDoS nested quantifiers and built-in skill overrides); scrub all provider/SSO/sync secrets from child test-runner environments; enforce V3 RBAC, `protectedGlobs`, policy-pinned HS256 OIDC/SSO JWT verification, and SHA-256 hash-chained `audit_logs` in SQLite; and restrict sidecar & IDE companions (`extensions/`) strictly to `127.0.0.1` with SSRF blocking on outbound sync/webhook URLs.
*   **Rationale:** Delivers the complete V2 and V3 roadmap (`FUTURE_FEATURES.md`) as deterministic, local-first, testable software without breaking any V1 contracts (`spec-v1.0.0`, 3-stage default WebSocket frames, Nemotron default provider, zero silent disk writes, `127.0.0.1` loopback binding, single SQLite engine, System A / System B CSS isolation).
*   **Date:** 2026-12-29
*   **Revisit Date:** Re-evaluate RS256/JWKS discovery when connecting to live external OIDC identity providers.
