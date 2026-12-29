# Intellego Phase 11 Benchmarks

Baseline performance and efficiency measurements captured with `engine/test_benchmarks.py` (standard `unittest` suite; no CLI entry point per `GEMINI.md` §6).

## Environment

| Property | Value |
|----------|-------|
| Commit | `b694baf` |
| OS | `Windows-11-10.0.26300-SP0` |
| CPU | `AMD Ryzen 5 5600H with Radeon Graphics` |
| RAM | `15.3 GB` |
| Python | `3.14.3` (MSC v.1944 64 bit AMD64) |
| SQLite | `3.50.4` |
| `tree-sitter` | `0.26.1` |
| `tree-sitter-python` | `0.25.0` |
| `tree-sitter-javascript` | `0.25.0` |
| `tree-sitter-typescript` | `0.23.2` |
| `langgraph` | `1.2.22` |
| `langchain-core` | `1.8.1` |
| `fastapi` | `0.141.1` |
| `watchdog` | `7.1.0` |
| `httpx` | `0.28.1` |

## How to Reproduce

```bash
engine\.venv\Scripts\python.exe -m unittest engine/test_benchmarks.py -v
```

No `NEMOTRON_API_KEY` is required. Benchmark 3 forces `INTELLEGO_MOCK_LLM=1` via `unittest.mock.patch.dict(os.environ, ...)`, and all SQLite databases and synthetic repositories live inside `tempfile.TemporaryDirectory()` so the active workspace is never modified.

## Methodology

1. **Context Engine token savings (`test_01_context_engine_token_savings_vs_full_dump`)**
   - Indexes the real repository (`REPO_ROOT`) read-only via `scanner.scan_workspace()` into a temporary SQLite database.
   - Runs four representative symbol and architecture queries through `context_engine.assemble_context(..., token_budget=2200)` after clearing the last-known-good cache before each query.
   - Compares `estimated_tokens` (`(len(context_text) + 3) // 4`) against `baseline_tokens` (`context_engine._estimate_baseline_tokens(REPO_ROOT)`).
   - Independently runs an uncapped walk (`_count_repo_raw_tokens`) using the same `IGNORED_DIRS` and `_BINARY_EXTS` filters to confirm this repo does not hit the built-in `max_files=400` / `max_bytes=2_000_000` caps.
   - Assertions: `0 < estimated_tokens < baseline_tokens`, `estimated_tokens <= 2200`, `savings_pct > 50.0`.

2. **Incremental re-index latency vs cold full index (`test_02_incremental_vs_cold_full_index_latency`)**
   - **Part A (Real repo, read-only):** Compares single cold `scanner.scan_workspace()` + `db.save_symbols()` against 3 runs of unchanged `db.get_file_hashes()` + `db.get_symbols()` + `scanner.scan_workspace_incremental()`.
   - **Part B (Deterministic synthetic repo, `n=5` runs):** Generates 61 files (`pkg/__init__.py`, 30 Python modules, 30 JSX components; 328 symbols with cross-file imports and JSX references). Measures end-to-end:
     - `cold_full`: `db.init_db()` + `scan_workspace()` + SHA-256 hashing + `save_symbols()`
     - `incremental_unchanged`: load hashes/symbols + `scan_workspace_incremental()` (0 changed files)
     - `incremental_1_edit`: append one function to `pkg/module_00.py`, run `scan_workspace_incremental()` + `save_symbols_incremental()`, reset baseline before each timed iteration
   - Assertions: `scanned_files == []` when unchanged; `scanned_files == ["pkg/module_00.py"]` and `skipped_files == 60` on 1-file edit; edited symbol persists in SQLite; both incremental medians are `<= cold_full` median.

3. **Mocked LangGraph agent TTFT and total latency (`test_03_mocked_langgraph_agent_ttft_and_total_latency`)**
   - Runs `agent.stream_agent_run()` with `INTELLEGO_MOCK_LLM=1` using the real-repo Context Engine bundle for `"where is ApiResponse used"`.
   - Measures both a read query (`"where is ApiResponse used"`) and an edit query (`"create demo_bench.py"`).
   - Records 1 cold first run separately, then `n=10` warm runs capturing: `meta` event time, first `stage` event time, first `token` event time (TTFT), and total time to `result` event.
   - Assertions: stages are `['planner', 'coder', 'reviewer']`, `approved is True`, `review_verdict == "APPROVED"`, `0 <= ttft_ms <= total_ms + 1.0`, `total_ms < 5000.0`, edit query yields 1 `proposed_change` and does not write `demo_bench.py` to disk.

## Exact Measured Results

Test run summary: `Ran 3 tests in 5.801s — OK` (wall clock including Python/dependency startup: ~12s).

### 1. Context Engine Token Savings vs Naive Full-Repo Dump (Real Repo)

- Indexed files: `70`
- Extracted symbols: `961`
- Uncapped raw text dump: `70` files, `1,472,288` bytes, `368,072` tokens (`bytes / 4` rounded up)
- Matches `context_engine._estimate_baseline_tokens()` cap-free (`70 < 400` files, `1.47 MB < 2.00 MB`)

| Query | Assembled Tokens | Baseline Dump Tokens | Savings | Matched Symbols | Assembly Latency (ms) |
|-------|------------------|----------------------|---------|-----------------|-----------------------|
| `where is ApiResponse used` | `1,348` | `368,072` | `99.6%` | `30` | `120.910` |
| `how does preview apply gate work` | `1,660` | `368,072` | `99.5%` | `30` | `104.580` |
| `how does Tree-sitter incremental scanning work` | `1,478` | `368,072` | `99.6%` | `30` | `102.892` |
| `where is LangGraph agent graph built` | `1,373` | `368,072` | `99.6%` | `30` | `105.434` |

### 2. Incremental Re-Index Latency vs Cold Full Index

#### Part A — Real Repository (Read-Only, Temp SQLite)

`70` files, `961` symbols.

| Mode | Runs | Median (ms) | Mean (ms) | Min (ms) | Max (ms) | Scanned / Skipped |
|------|------|-------------|-----------|----------|----------|-------------------|
| `cold_scan` (Tree-sitter parse + resolve) | `1` | `954.487` | — | — | — | `70 / 0` |
| `cold_save` (SQLite `save_symbols`) | `1` | `53.438` | — | — | — | — |
| `cold_total` (`cold_scan + cold_save`) | `1` | `1007.925` | — | — | — | `70 / 0` |
| `incremental_unchanged` | `3` | `31.993` | `32.263` | `31.056` | `33.740` | `0 / 70` |

Observed speedup (`cold_total / incremental_unchanged median`): **31.50x** (note: single cold run reflects initial cold-start overhead; Part B below provides multi-run repeated medians).

#### Part B — Deterministic Synthetic Repository (Tree-sitter + SQLite)

`61` files (`pkg/__init__.py`, 30 Python modules, 30 JSX components), `328` symbols, `n=5` runs per mode.

| Mode | Median (ms) | Mean (ms) | Min (ms) | Max (ms) | Scanned / Skipped | Speedup vs Cold Median |
|------|-------------|-----------|----------|----------|-------------------|------------------------|
| `cold_full` | `81.751` | `262.871` | `75.796` | `969.267` | `61 / 0` | `1.00x` |
| `incremental_unchanged` | `27.996` | `28.102` | `20.854` | `40.647` | `0 / 61` | `2.92x` |
| `incremental_1_edit` | `43.248` | `43.494` | `37.487` | `49.831` | `1 / 60` | `1.89x` |

Note on `cold_full` variance: run 0 hit `969.267 ms` while warm runs settled near `75.8–82 ms`, so median is the representative metric for repeated indexing.

### 3. Mocked LangGraph Agent Latency (Planner -> Coder -> Reviewer)

Mock mode (`INTELLEGO_MOCK_LLM=1`), `n=10` warm runs per scenario (1 cold first run measured separately). No live Nemotron network latency is included.

| Scenario | Cold TTFT / Total (ms) | Warm `meta` Med (ms) | Warm First Stage Med (ms) | Warm TTFT Med (ms) | Warm TTFT Mean / Min / Max (ms) | Warm Total Med (ms) | Warm Total Mean / Min / Max (ms) | Token Chunks | Proposed Changes |
|----------|------------------------|----------------------|---------------------------|--------------------|---------------------------------|---------------------|----------------------------------|--------------|------------------|
| `read_query` | `50.612 / 50.637` | `0.050` | `31.670` | `34.562` | `36.018 / 32.995 / 44.543` | `34.587` | `36.040 / 33.015 / 44.569` | `11` | `0` |
| `edit_query` | `124.377 / 124.406` | `0.047` | `115.953` | `121.496` | `125.512 / 100.995 / 157.794` | `121.522` | `125.538 / 101.023 / 157.815` | `12` | `1` |

## Notes & Architectural Observations

- **Why TTFT ≈ total latency:** `agent.stream_agent_run()` yields the `meta` event immediately (~`0.05 ms`), executes the full `Planner -> Coder -> Reviewer` LangGraph graph, and only emits `token` chunks after the Reviewer security gate approves/sanitizes `final_response`. This adds ~`0.025–0.03 ms` between TTFT and `result` in mock mode by design, ensuring unreviewed text or leaked secrets are never streamed to the UI.
- **Why `edit_query` is slower than `read_query`:** In mock mode, `planner_node` runs `tool_runtime.search_workspace()` on `REPO_ROOT` for query terms (`"demo_bench"` / `"create"` filtering), and `coder_node` checks workspace containment for the target filename.
- **Baseline token estimator caveat:** `context_engine._estimate_baseline_tokens()` estimates raw byte count / 4 (capped at `400` files / `2,000,000` bytes). This repo has `70` files (`1,472,288` bytes), so the estimate is uncapped; larger repositories will see conservative baseline counts and higher real savings.
- **Mock vs live LLM latency:** Benchmark 3 measures local orchestration, workspace search, and Reviewer gate overhead only. Live NVIDIA Nemotron Build API latency depends on network RTT, queue depth, and streaming generation speed.
