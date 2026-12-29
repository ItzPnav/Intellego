import asyncio
import os
import statistics
import sys
import tempfile
import time
import unittest
from typing import Any, Dict, List, Tuple
from unittest.mock import patch

ENGINE_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.abspath(os.path.join(ENGINE_DIR, ".."))
if ENGINE_DIR not in sys.path:
    sys.path.insert(0, ENGINE_DIR)

import agent
import context_engine
import database as db
import scanner


def _median_mean_min_max(samples_ms: List[float]) -> Tuple[float, float, float, float]:
    return (
        round(statistics.median(samples_ms), 3),
        round(statistics.mean(samples_ms), 3),
        round(min(samples_ms), 3),
        round(max(samples_ms), 3),
    )


def _create_deterministic_repo(root_dir: str, num_modules: int = 60) -> List[str]:
    """Create a deterministic multi-file Python + JS/JSX repository for indexing benchmarks."""
    py_dir = os.path.join(root_dir, "pkg")
    ui_dir = os.path.join(root_dir, "web")
    os.makedirs(py_dir, exist_ok=True)
    os.makedirs(ui_dir, exist_ok=True)

    init_path = os.path.join(py_dir, "__init__.py")
    with open(init_path, "w", encoding="utf-8") as f:
        f.write('"""Deterministic benchmark package."""\n')

    py_count = num_modules // 2
    js_count = num_modules - py_count
    created: List[str] = ["pkg/__init__.py"]

    for i in range(py_count):
        fpath = os.path.join(py_dir, f"module_{i:02d}.py")
        import_line = f"from pkg.module_{i - 1:02d} import Service_{i - 1:02d}\n" if i > 0 else ""
        dep_call = f"        self._prev = Service_{i - 1:02d}()\n" if i > 0 else "        self._prev = None\n"
        content = (
            f"{import_line}\n"
            f"class Service_{i:02d}:\n"
            f'    """Synthetic service {i:02d} for Tree-sitter benchmarking."""\n\n'
            f"    def __init__(self) -> None:\n"
            f"{dep_call}"
            f"        self.index = {i}\n\n"
            f"    def compute_{i:02d}(self, value: int) -> int:\n"
            f"        base = value + self.index\n"
            f"        return transform_{i:02d}(base)\n\n"
            f"def transform_{i:02d}(x: int) -> int:\n"
            f"    return (x * 3) + {i}\n\n"
            f"def helper_{i:02d}(items: list) -> list:\n"
            f"    return [transform_{i:02d}(int(v)) for v in items]\n"
        )
        with open(fpath, "w", encoding="utf-8") as f:
            f.write(content)
        created.append(f"pkg/module_{i:02d}.py")

    for i in range(js_count):
        fpath = os.path.join(ui_dir, f"Panel_{i:02d}.jsx")
        import_line = (
            f'import {{ Panel_{i - 1:02d} }} from "./Panel_{i - 1:02d}.jsx";\n' if i > 0 else ""
        )
        nested = f"<Panel_{i - 1:02d} count={{count}} />" if i > 0 else "<span>{count}</span>"
        content = (
            f"{import_line}\n"
            f"export function formatLabel_{i:02d}(count) {{\n"
            f"  return `panel-{i:02d}-${{count}}`;\n"
            f"}}\n\n"
            f"export function Panel_{i:02d}({{ count = 0 }}) {{\n"
            f"  const label = formatLabel_{i:02d}(count);\n"
            f"  return (\n"
            f'    <section data-label={{label}}>\n'
            f"      {nested}\n"
            f"    </section>\n"
            f"  );\n"
            f"}}\n"
        )
        with open(fpath, "w", encoding="utf-8") as f:
            f.write(content)
        created.append(f"web/Panel_{i:02d}.jsx")

    return created


def _count_repo_raw_tokens(root_path: str) -> Tuple[int, int, int]:
    """Uncapped walk matching scanner IGNORED_DIRS and context_engine binary filters."""
    total_bytes = 0
    file_count = 0
    abs_root = os.path.abspath(root_path)

    for root, dirs, files in os.walk(abs_root, followlinks=False):
        dirs[:] = [
            d
            for d in dirs
            if d not in scanner.IGNORED_DIRS
            and not d.startswith(".")
            and not os.path.islink(os.path.join(root, d))
        ]
        for fname in files:
            if fname.startswith("."):
                continue
            _, ext = os.path.splitext(fname)
            if ext.lower() in context_engine._BINARY_EXTS:
                continue
            full_path = os.path.join(root, fname)
            if os.path.islink(full_path):
                continue
            try:
                with open(full_path, "rb") as f:
                    sample = f.read(1024)
                if b"\x00" in sample:
                    continue
                size = os.path.getsize(full_path)
            except OSError:
                continue
            total_bytes += size
            file_count += 1

    est_tokens = (total_bytes + 3) // 4 if total_bytes > 0 else 0
    return file_count, total_bytes, est_tokens


def _run_agent_stream_once(
    messages: List[Dict[str, str]],
    context_bundle: Dict[str, Any],
    root_path: str,
) -> Dict[str, Any]:
    async def _collect() -> Dict[str, Any]:
        t0 = time.perf_counter()
        meta_ms = None
        first_stage_ms = None
        ttft_ms = None
        stages: List[str] = []
        tokens: List[str] = []
        result_event: Dict[str, Any] = {}

        async for event in agent.stream_agent_run(
            messages, context_bundle, root_path=root_path
        ):
            now_ms = (time.perf_counter() - t0) * 1000.0
            etype = event.get("type")
            if etype == "meta" and meta_ms is None:
                meta_ms = now_ms
            elif etype == "stage":
                if first_stage_ms is None:
                    first_stage_ms = now_ms
                stages.append(str(event.get("stage", "")))
            elif etype == "token":
                if ttft_ms is None:
                    ttft_ms = now_ms
                tokens.append(str(event.get("token", "")))
            elif etype == "result":
                result_event = event

        total_ms = (time.perf_counter() - t0) * 1000.0
        return {
            "meta_ms": meta_ms if meta_ms is not None else -1.0,
            "first_stage_ms": first_stage_ms if first_stage_ms is not None else -1.0,
            "ttft_ms": ttft_ms if ttft_ms is not None else -1.0,
            "total_ms": total_ms,
            "stages": stages,
            "token_chunks": len(tokens),
            "result": result_event,
        }

    return asyncio.run(_collect())


class IntellegoBenchmarkSuite(unittest.TestCase):
    """Phase 11 benchmark suite (standard unittest; no CLI entry point)."""

    @classmethod
    def setUpClass(cls) -> None:
        cls._tmp = tempfile.TemporaryDirectory(prefix="intellego_bench_")
        cls.tmp_dir = cls._tmp.name
        cls.real_db_path = os.path.join(cls.tmp_dir, "real_repo.db")
        cls.real_ws_id = "bench-real-repo"

        db.init_db(cls.real_db_path)
        t0 = time.perf_counter()
        cls.real_symbols = scanner.scan_workspace(REPO_ROOT)
        cls.real_cold_scan_ms = (time.perf_counter() - t0) * 1000.0

        t_save = time.perf_counter()
        real_hashes = {}
        for rel, abs_file, _ in scanner._discover_workspace_files(REPO_ROOT):
            real_hashes[rel] = scanner.compute_file_sha256(abs_file)
        conn = db.get_connection(cls.real_db_path)
        try:
            db.save_symbols(
                conn,
                cls.real_ws_id,
                cls.real_symbols,
                root_path=REPO_ROOT,
                file_hashes=real_hashes,
            )
            db.upsert_project_memory(
                conn,
                cls.real_ws_id,
                "edit-safety",
                "architecture",
                "All writes must pass edit/preview before edit/apply.",
            )
        finally:
            conn.close()
        cls.real_cold_save_ms = (time.perf_counter() - t_save) * 1000.0
        cls.real_file_count = len(real_hashes)

    @classmethod
    def tearDownClass(cls) -> None:
        context_engine.clear_cache()
        cls._tmp.cleanup()

    def test_01_context_engine_token_savings_vs_full_dump(self) -> None:
        queries = [
            "where is ApiResponse used",
            "how does preview apply gate work",
            "how does Tree-sitter incremental scanning work",
            "where is LangGraph agent graph built",
        ]
        uncapped_files, uncapped_bytes, uncapped_tokens = _count_repo_raw_tokens(REPO_ROOT)
        print("\n[BENCH 1] Context Engine Tokens vs Naive Full-Repo Dump (Real Repo)")
        print(
            f"  repo_root={REPO_ROOT} | indexed_files={self.real_file_count} | "
            f"symbols={len(self.real_symbols)} | uncapped_files={uncapped_files} | "
            f"uncapped_bytes={uncapped_bytes} | uncapped_tokens={uncapped_tokens}"
        )

        for query in queries:
            context_engine.clear_cache(self.real_ws_id)
            t0 = time.perf_counter()
            bundle = context_engine.assemble_context(
                workspace_id=self.real_ws_id,
                db_path=self.real_db_path,
                root_path=REPO_ROOT,
                user_query=query,
                workspace_state="READY",
                token_budget=2200,
            )
            elapsed_ms = (time.perf_counter() - t0) * 1000.0

            est_tokens = bundle["estimated_tokens"]
            baseline_tokens = bundle["baseline_tokens"]
            savings_pct = bundle["savings_pct"]
            matched_count = len(bundle["matched_symbols"])

            print(
                f"  query={query!r} | est_tokens={est_tokens} | "
                f"baseline_tokens={baseline_tokens} | savings_pct={savings_pct}% | "
                f"matched_symbols={matched_count} | assemble_ms={elapsed_ms:.3f}"
            )

            self.assertGreater(baseline_tokens, 0)
            self.assertGreater(est_tokens, 0)
            self.assertLess(est_tokens, baseline_tokens)
            self.assertLessEqual(est_tokens, 2200)
            self.assertGreater(savings_pct, 50.0)

    def test_02_incremental_vs_cold_full_index_latency(self) -> None:
        # Part A: Real repository read-only cold vs unchanged incremental re-index
        real_inc_samples: List[float] = []
        for _ in range(3):
            conn = db.get_connection(self.real_db_path)
            try:
                t0 = time.perf_counter()
                existing_hashes = db.get_file_hashes(conn, self.real_ws_id)
                existing_syms = db.get_symbols(conn, self.real_ws_id)
                res = scanner.scan_workspace_incremental(
                    REPO_ROOT, existing_hashes, existing_symbols=existing_syms
                )
                if res["scanned_files"] or res["removed_files"]:
                    db.save_symbols_incremental(
                        conn,
                        self.real_ws_id,
                        res["symbols_by_file"],
                        res["removed_files"],
                        res["updated_hashes"],
                        root_path=REPO_ROOT,
                    )
                real_inc_samples.append((time.perf_counter() - t0) * 1000.0)
            finally:
                conn.close()
        real_cold_total_ms = self.real_cold_scan_ms + self.real_cold_save_ms
        real_inc_med, real_inc_mean, real_inc_min, real_inc_max = _median_mean_min_max(
            real_inc_samples
        )
        print("\n[BENCH 2A] Real Repo Index Latency (Read-Only, Temp SQLite)")
        print(
            f"  files={self.real_file_count} | symbols={len(self.real_symbols)} | "
            f"cold_scan_ms={self.real_cold_scan_ms:.3f} | cold_save_ms={self.real_cold_save_ms:.3f} | "
            f"cold_total_ms={real_cold_total_ms:.3f}"
        )
        print(
            f"  incremental_unchanged (n=3): median={real_inc_med}ms | mean={real_inc_mean}ms | "
            f"min={real_inc_min}ms | max={real_inc_max}ms | scanned={len(res['scanned_files'])} | "
            f"skipped={len(res['skipped_files'])}"
        )
        self.assertEqual(len(res["scanned_files"]), 0)
        self.assertEqual(len(res["removed_files"]), 0)
        self.assertLessEqual(real_inc_med, real_cold_total_ms)

        # Part B: Deterministic 60-module temp repo (cold full, unchanged incremental, 1-file edit incremental)
        synth_root = os.path.join(self.tmp_dir, "synth_repo")
        created_files = _create_deterministic_repo(synth_root, num_modules=60)
        synth_db_path = os.path.join(self.tmp_dir, "synth_repo.db")
        synth_ws_id = "bench-synth-repo"
        target_rel = "pkg/module_00.py"
        target_abs = os.path.join(synth_root, "pkg", "module_00.py")
        with open(target_abs, "r", encoding="utf-8") as f:
            original_target_content = f.read()

        runs = 5
        cold_samples: List[float] = []
        inc_unchanged_samples: List[float] = []
        inc_one_edit_samples: List[float] = []
        synth_symbol_count = 0

        for _ in range(runs):
            if os.path.exists(synth_db_path):
                os.remove(synth_db_path)
            db.init_db(synth_db_path)
            t0 = time.perf_counter()
            symbols = scanner.scan_workspace(synth_root)
            hashes = {
                rel: scanner.compute_file_sha256(abs_file)
                for rel, abs_file, _ in scanner._discover_workspace_files(synth_root)
            }
            conn = db.get_connection(synth_db_path)
            try:
                db.save_symbols(
                    conn,
                    synth_ws_id,
                    symbols,
                    root_path=synth_root,
                    file_hashes=hashes,
                )
            finally:
                conn.close()
            cold_samples.append((time.perf_counter() - t0) * 1000.0)
            synth_symbol_count = len(symbols)

        for _ in range(runs):
            conn = db.get_connection(synth_db_path)
            try:
                t0 = time.perf_counter()
                existing_hashes = db.get_file_hashes(conn, synth_ws_id)
                existing_syms = db.get_symbols(conn, synth_ws_id)
                inc_res = scanner.scan_workspace_incremental(
                    synth_root, existing_hashes, existing_symbols=existing_syms
                )
                if inc_res["scanned_files"] or inc_res["removed_files"]:
                    db.save_symbols_incremental(
                        conn,
                        synth_ws_id,
                        inc_res["symbols_by_file"],
                        inc_res["removed_files"],
                        inc_res["updated_hashes"],
                        root_path=synth_root,
                    )
                inc_unchanged_samples.append((time.perf_counter() - t0) * 1000.0)
            finally:
                conn.close()
            self.assertEqual(inc_res["scanned_files"], [])
            self.assertEqual(inc_res["removed_files"], [])

        last_edit_res: Dict[str, Any] = {}
        for i in range(runs):
            # Ensure baseline DB matches original content before each timed 1-file edit
            with open(target_abs, "w", encoding="utf-8") as f:
                f.write(original_target_content)
            conn = db.get_connection(synth_db_path)
            try:
                base_hashes = db.get_file_hashes(conn, synth_ws_id)
                base_syms = db.get_symbols(conn, synth_ws_id)
                reset_res = scanner.scan_workspace_incremental(
                    synth_root, base_hashes, existing_symbols=base_syms
                )
                if reset_res["scanned_files"] or reset_res["removed_files"]:
                    db.save_symbols_incremental(
                        conn,
                        synth_ws_id,
                        reset_res["symbols_by_file"],
                        reset_res["removed_files"],
                        reset_res["updated_hashes"],
                        root_path=synth_root,
                    )
            finally:
                conn.close()

            with open(target_abs, "w", encoding="utf-8") as f:
                f.write(
                    original_target_content
                    + f"\ndef bench_added_{i}(val: int) -> int:\n    return val + {i + 1}\n"
                )

            conn = db.get_connection(synth_db_path)
            try:
                t0 = time.perf_counter()
                existing_hashes = db.get_file_hashes(conn, synth_ws_id)
                existing_syms = db.get_symbols(conn, synth_ws_id)
                edit_res = scanner.scan_workspace_incremental(
                    synth_root, existing_hashes, existing_symbols=existing_syms
                )
                db.save_symbols_incremental(
                    conn,
                    synth_ws_id,
                    edit_res["symbols_by_file"],
                    edit_res["removed_files"],
                    edit_res["updated_hashes"],
                    root_path=synth_root,
                )
                inc_one_edit_samples.append((time.perf_counter() - t0) * 1000.0)
                last_edit_res = edit_res
            finally:
                conn.close()

            self.assertEqual(edit_res["scanned_files"], [target_rel])
            self.assertEqual(len(edit_res["skipped_files"]), len(created_files) - 1)
            self.assertEqual(edit_res["removed_files"], [])

        # Confirm edited symbol persisted in SQLite
        conn = db.get_connection(synth_db_path)
        try:
            found = db.get_symbols(conn, synth_ws_id, query=f"bench_added_{runs - 1}")
        finally:
            conn.close()
        self.assertTrue(any(s["name"] == f"bench_added_{runs - 1}" for s in found))

        c_med, c_mean, c_min, c_max = _median_mean_min_max(cold_samples)
        u_med, u_mean, u_min, u_max = _median_mean_min_max(inc_unchanged_samples)
        e_med, e_mean, e_min, e_max = _median_mean_min_max(inc_one_edit_samples)
        print("\n[BENCH 2B] Deterministic Synthetic Repo Index Latency (Tree-sitter + SQLite)")
        print(f"  files={len(created_files)} | symbols={synth_symbol_count} | runs={runs}")
        print(f"  cold_full:             median={c_med}ms | mean={c_mean}ms | min={c_min}ms | max={c_max}ms")
        print(f"  incremental_unchanged: median={u_med}ms | mean={u_mean}ms | min={u_min}ms | max={u_max}ms")
        print(
            f"  incremental_1_edit:    median={e_med}ms | mean={e_mean}ms | min={e_min}ms | max={e_max}ms | "
            f"scanned={len(last_edit_res['scanned_files'])} | skipped={len(last_edit_res['skipped_files'])}"
        )
        print(f"  speedup_unchanged={c_med / u_med:.2f}x | speedup_1_edit={c_med / e_med:.2f}x")

        self.assertLessEqual(u_med, c_med)
        self.assertLessEqual(e_med, c_med)

    def test_03_mocked_langgraph_agent_ttft_and_total_latency(self) -> None:
        context_bundle = context_engine.assemble_context(
            workspace_id=self.real_ws_id,
            db_path=self.real_db_path,
            root_path=REPO_ROOT,
            user_query="where is ApiResponse used",
            workspace_state="READY",
            token_budget=2200,
        )
        scenarios = [
            ("read_query", [{"role": "user", "content": "where is ApiResponse used"}]),
            ("edit_query", [{"role": "user", "content": "create demo_bench.py"}]),
        ]
        runs = 10

        with patch.dict(os.environ, {"INTELLEGO_MOCK_LLM": "1"}):
            print("\n[BENCH 3] Mocked LangGraph Agent TTFT & Total Latency (Planner -> Coder -> Reviewer)")
            for name, messages in scenarios:
                # Warmup run (recorded separately as cold_first)
                cold = _run_agent_stream_once(messages, context_bundle, REPO_ROOT)
                meta_samples: List[float] = []
                stage_samples: List[float] = []
                ttft_samples: List[float] = []
                total_samples: List[float] = []
                last_run: Dict[str, Any] = {}

                for _ in range(runs):
                    obs = _run_agent_stream_once(messages, context_bundle, REPO_ROOT)
                    meta_samples.append(obs["meta_ms"])
                    stage_samples.append(obs["first_stage_ms"])
                    ttft_samples.append(obs["ttft_ms"])
                    total_samples.append(obs["total_ms"])
                    last_run = obs

                m_med = round(statistics.median(meta_samples), 3)
                s_med = round(statistics.median(stage_samples), 3)
                t_med, t_mean, t_min, t_max = _median_mean_min_max(ttft_samples)
                tot_med, tot_mean, tot_min, tot_max = _median_mean_min_max(total_samples)

                print(
                    f"  scenario={name} (n={runs}) | cold_ttft={cold['ttft_ms']:.3f}ms | "
                    f"cold_total={cold['total_ms']:.3f}ms"
                )
                print(
                    f"    warm_meta_med={m_med}ms | warm_first_stage_med={s_med}ms | "
                    f"warm_ttft: median={t_med}ms mean={t_mean}ms min={t_min}ms max={t_max}ms"
                )
                print(
                    f"    warm_total: median={tot_med}ms mean={tot_mean}ms min={tot_min}ms max={tot_max}ms | "
                    f"stages={last_run['stages']} | token_chunks={last_run['token_chunks']} | "
                    f"proposed_changes={len(last_run['result'].get('proposed_changes') or [])}"
                )

                self.assertEqual(last_run["stages"], ["planner", "coder", "reviewer"])
                self.assertTrue(last_run["result"].get("approved"))
                self.assertEqual(last_run["result"].get("review_verdict"), "APPROVED")
                self.assertGreaterEqual(t_med, 0.0)
                self.assertLessEqual(t_med, tot_med + 1.0)
                self.assertLess(tot_med, 5000.0)
                if name == "edit_query":
                    self.assertEqual(len(last_run["result"].get("proposed_changes") or []), 1)
                    self.assertFalse(os.path.exists(os.path.join(REPO_ROOT, "demo_bench.py")))
