import asyncio
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

from starlette.testclient import TestClient

# Add engine directory to sys.path
ENGINE_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ENGINE_DIR)

import agent
import context_engine
import database as db
import main
import scanner
import tool_runtime


class _MockStreamResponse:
    def __init__(self, status_code: int, lines=None, body: bytes = b"", headers=None):
        self.status_code = status_code
        self._lines = lines or []
        self._body = body
        self.headers = headers or {}

    async def aread(self) -> bytes:
        return self._body

    async def aiter_lines(self):
        for line in self._lines:
            yield line

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        return False


class IntellegoEngineTestSuite(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._prev_mock_env = os.environ.get("INTELLEGO_MOCK_LLM")
        os.environ["INTELLEGO_MOCK_LLM"] = "1"
        cls._orig_model_name = agent.MODEL_NAME
        cls._orig_api_url = agent.API_URL
        cls._orig_api_key = agent.NEMOTRON_API_KEY
        cls.client = TestClient(main.app, raise_server_exceptions=False)

    @classmethod
    def tearDownClass(cls):
        if cls._prev_mock_env is None:
            os.environ.pop("INTELLEGO_MOCK_LLM", None)
        else:
            os.environ["INTELLEGO_MOCK_LLM"] = cls._prev_mock_env
        agent.MODEL_NAME = cls._orig_model_name
        agent.API_URL = cls._orig_api_url
        agent.NEMOTRON_API_KEY = cls._orig_api_key

    def setUp(self):
        os.environ["INTELLEGO_MOCK_LLM"] = "1"
        # Create a fresh temporary directory for testing workspace operations
        self.test_dir = tempfile.mkdtemp(prefix="intellego_test_ws_")
        # Create a sample python file and js file
        with open(os.path.join(self.test_dir, "calc.py"), "w", encoding="utf-8") as f:
            f.write("""import os
import math
from typing import List

class Calculator:
    def add(self, a: int, b: int) -> int:
        return a + b

def multiply(x: int, y: int) -> int:
    return x * y
""")

        with open(os.path.join(self.test_dir, "index.js"), "w", encoding="utf-8") as f:
            f.write("""import { Calculator } from './calc';

class AppView {
    constructor() {}
}

function renderApp() {
    return true;
}
""")

    def tearDown(self):
        # Close workspace on engine (synchronously stops watcher & clears caches)
        self.client.post("/workspace/close")
        agent.MODEL_NAME = self._orig_model_name
        agent.API_URL = self._orig_api_url
        agent.NEMOTRON_API_KEY = self._orig_api_key
        os.environ["INTELLEGO_MOCK_LLM"] = "1"
        # Clean up temporary directory
        if os.path.exists(self.test_dir):
            shutil.rmtree(self.test_dir, ignore_errors=True)

    # 1. Health Endpoint
    def test_01_health_check(self):
        resp = self.client.get("/health")
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertTrue(data.get("success"))
        self.assertEqual(data.get("specVersion"), "spec-v1.0.0")
        self.assertEqual(data.get("data", {}).get("status"), "ok")

    # 2. Workspace Open - Path Validation
    def test_02_workspace_open_validation(self):
        # Non-existent path
        resp = self.client.post("/workspace/open", json={"path": os.path.join(self.test_dir, "does_not_exist")})
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertFalse(data.get("success"))
        self.assertEqual(data.get("error", {}).get("code"), "PATH_NOT_FOUND")

        # Empty path
        resp = self.client.post("/workspace/open", json={"path": ""})
        data = resp.json()
        self.assertFalse(data.get("success"))
        self.assertEqual(data.get("error", {}).get("code"), "EMPTY_PATH")

        # File instead of directory
        file_path = os.path.join(self.test_dir, "calc.py")
        resp = self.client.post("/workspace/open", json={"path": file_path})
        data = resp.json()
        self.assertFalse(data.get("success"))
        self.assertEqual(data.get("error", {}).get("code"), "NOT_A_DIRECTORY")

    # 3. Workspace Open & Status Life-Cycle
    def test_03_workspace_open_and_status(self):
        # Initial status before open
        status_resp = self.client.get("/workspace/status")
        self.assertEqual(status_resp.status_code, 200)
        self.assertIsNone(status_resp.json().get("data", {}).get("id"))

        # Open valid workspace
        open_resp = self.client.post("/workspace/open", json={"path": self.test_dir})
        self.assertEqual(open_resp.status_code, 200)
        open_data = open_resp.json()
        self.assertTrue(open_data.get("success"))
        ws_id = open_data.get("data", {}).get("id")
        self.assertIsNotNone(ws_id)
        self.assertEqual(open_data.get("data", {}).get("state"), "READY")

        # Status after open
        status_resp = self.client.get("/workspace/status")
        status_data = status_resp.json()
        self.assertTrue(status_data.get("success"))
        self.assertEqual(status_data.get("data", {}).get("id"), ws_id)
        self.assertEqual(status_data.get("data", {}).get("state"), "READY")

    # 4. AST Indexing and Knowledge Graph Persistence
    def test_04_workspace_indexing_and_symbols(self):
        self.client.post("/workspace/open", json={"path": self.test_dir})
        index_resp = self.client.post("/workspace/index")
        self.assertEqual(index_resp.status_code, 200)
        index_data = index_resp.json()
        self.assertTrue(index_data.get("success"))
        self.assertGreater(index_data.get("data", {}).get("symbolCount", 0), 0)

        # Query persisted symbols
        sym_resp = self.client.get("/workspace/symbols")
        self.assertEqual(sym_resp.status_code, 200)
        sym_data = sym_resp.json()
        self.assertTrue(sym_data.get("success"))
        symbols = sym_data.get("data", {}).get("symbols", [])
        self.assertGreater(len(symbols), 0)

        # Check extracted classes and functions
        names = [s["name"] for s in symbols]
        self.assertIn("Calculator", names)
        self.assertIn("multiply", names)
        self.assertIn("AppView", names)
        self.assertIn("renderApp", names)

    # 5. Tool Runtime: Edit Preview and Gated Apply
    def test_05_edit_preview_and_apply(self):
        self.client.post("/workspace/open", json={"path": self.test_dir})

        # Request edit preview for calc.py
        new_content = """import os
import math

class Calculator:
    def add(self, a: int, b: int) -> int:
        return a + b

    def subtract(self, a: int, b: int) -> int:
        return a - b
"""
        preview_resp = self.client.post("/edit/preview", json={
            "filePath": "calc.py",
            "proposedContent": new_content,
            "operation": "replace"
        })
        self.assertEqual(preview_resp.status_code, 200)
        prev_data = preview_resp.json()
        self.assertTrue(prev_data.get("success"))
        preview_id = prev_data.get("data", {}).get("id")
        diff_text = prev_data.get("data", {}).get("diff")

        self.assertIsNotNone(preview_id)
        self.assertIn("+    def subtract", diff_text)
        self.assertTrue(prev_data.get("data", {}).get("requiresApproval"))

        # Verify disk has NOT changed before apply (diff-before-apply discipline)
        with open(os.path.join(self.test_dir, "calc.py"), "r", encoding="utf-8") as f:
            disk_content = f.read()
        self.assertNotIn("subtract", disk_content)

        # Apply edit with preview_id
        apply_resp = self.client.post("/edit/apply", json={"previewId": preview_id})
        self.assertEqual(apply_resp.status_code, 200)
        apply_data = apply_resp.json()
        self.assertTrue(apply_data.get("success"))

        # Verify disk HAS changed after apply
        with open(os.path.join(self.test_dir, "calc.py"), "r", encoding="utf-8") as f:
            disk_content_after = f.read()
        self.assertIn("def subtract", disk_content_after)

        # Verify applying the same preview_id again fails (cannot re-apply expired/consumed preview)
        second_apply = self.client.post("/edit/apply", json={"previewId": preview_id})
        self.assertFalse(second_apply.json().get("success"))

    # 6. Tool Runtime: Path Traversal Prevention
    def test_06_path_traversal_rejection(self):
        self.client.post("/workspace/open", json={"path": self.test_dir})

        # Attempt to target outside workspace (e.g. ../../secret.txt)
        preview_resp = self.client.post("/edit/preview", json={
            "filePath": "../../secret.txt",
            "proposedContent": "malicious content",
            "operation": "replace"
        })
        self.assertEqual(preview_resp.status_code, 200)
        prev_data = preview_resp.json()
        self.assertFalse(prev_data.get("success"))
        self.assertEqual(prev_data.get("error", {}).get("code"), "PREVIEW_ERROR")
        self.assertIn("Path traversal", prev_data.get("error", {}).get("detail"))

    # 7. Chat Streaming via Chunked HTTP
    def test_07_http_chat_stream(self):
        self.client.post("/workspace/open", json={"path": self.test_dir})

        resp = self.client.post("/chat/stream", json={"message": "create test_math.py"})
        self.assertEqual(resp.status_code, 200)
        self.assertIn("text/plain", resp.headers["content-type"])
        body = resp.text
        self.assertGreater(len(body), 0)
        # Should contain mock demo response or model reasoning
        self.assertTrue("test_math.py" in body or "Mock Demo Mode" in body)

    # 8. Chat Streaming via WebSocket
    def test_08_websocket_chat_stream(self):
        self.client.post("/workspace/open", json={"path": self.test_dir})

        with self.client.websocket_connect("/chat/stream") as ws:
            ws.send_json({"message": "Hello Intellego"})
            chunks = []
            try:
                while True:
                    chunk = ws.receive_text()
                    chunks.append(chunk)
            except Exception:
                pass
            full_msg = "".join(chunks)
            self.assertGreater(len(full_msg), 0)

    # 9. Session History Persistence
    def test_09_session_history(self):
        self.client.post("/workspace/open", json={"path": self.test_dir})

        # Send a message through HTTP stream
        self.client.post("/chat/stream", json={"message": "First test query"})

        # Query history
        hist_resp = self.client.get("/session/history")
        self.assertEqual(hist_resp.status_code, 200)
        hist_data = hist_resp.json()
        self.assertTrue(hist_data.get("success"))
        messages = hist_data.get("data", {}).get("messages", [])
        self.assertGreaterEqual(len(messages), 2)  # 1 user + 1 assistant
        roles = [m["role"] for m in messages]
        self.assertIn("user", roles)
        self.assertIn("assistant", roles)

    # 10. Git Status and Commit Operations
    def test_10_git_status_and_commit(self):
        self.client.post("/workspace/open", json={"path": self.test_dir})

        # Initialize git repo in test dir
        subprocess.run(["git", "init"], cwd=self.test_dir, capture_output=True, check=True)
        subprocess.run(["git", "config", "user.name", "Intellego Test"], cwd=self.test_dir, capture_output=True, check=True)
        subprocess.run(["git", "config", "user.email", "test@intellego.ai"], cwd=self.test_dir, capture_output=True, check=True)

        # Check git status (should show untracked files)
        status_resp = self.client.get("/git/status")
        self.assertEqual(status_resp.status_code, 200)
        status_data = status_resp.json()
        self.assertTrue(status_data.get("success"))
        self.assertEqual(status_data.get("data", {}).get("status"), "tracked")
        changes = status_data.get("data", {}).get("changes", [])
        self.assertGreater(len(changes), 0)

        # Commit changes
        commit_resp = self.client.post("/git/commit", json={"message": "initial test commit"})
        self.assertEqual(commit_resp.status_code, 200)
        commit_data = commit_resp.json()
        self.assertTrue(commit_data.get("success"))

        # Check git status again (working tree clean)
        clean_status = self.client.get("/git/status")
        clean_changes = clean_status.json().get("data", {}).get("changes", [])
        self.assertEqual(len(clean_changes), 0)

    # 11. Config Endpoint
    def test_11_config_endpoints(self):
        resp = self.client.get("/config")
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertTrue(data.get("success"))
        self.assertIn("modelName", data.get("data", {}))

        # Update config
        update_resp = self.client.post("/config", json={"modelName": "nvidia/nemotron-3.5-test"})
        self.assertEqual(update_resp.status_code, 200)
        self.assertEqual(update_resp.json().get("data", {}).get("modelName"), "nvidia/nemotron-3.5-test")

    # 12. Directory path preview rejection
    def test_12_directory_path_preview_rejection(self):
        self.client.post("/workspace/open", json={"path": self.test_dir})
        sub_dir = os.path.join(self.test_dir, "subdir")
        os.makedirs(sub_dir, exist_ok=True)
        # Attempt preview on directory
        resp = self.client.post("/edit/preview", json={
            "filePath": "subdir",
            "proposedContent": "not allowed",
            "operation": "replace"
        })
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertFalse(data.get("success"))
        self.assertEqual(data.get("error", {}).get("code"), "PREVIEW_ERROR")
        self.assertIn("directory", data.get("error", {}).get("detail", "").lower())

    # 13. Preview expiration enforcement
    def test_13_preview_expiration(self):
        from datetime import datetime, timedelta, timezone
        self.client.post("/workspace/open", json={"path": self.test_dir})
        prev_resp = self.client.post("/edit/preview", json={
            "filePath": "calc.py",
            "proposedContent": "# expired",
            "operation": "replace"
        })
        pid = prev_resp.json().get("data", {}).get("id")
        self.assertIsNotNone(pid)
        # Manually backdate expiration in pending_previews
        tool_runtime.pending_previews[pid]["expires_at"] = datetime.now(timezone.utc) - timedelta(seconds=10)

        apply_resp = self.client.post("/edit/apply", json={"previewId": pid})
        data = apply_resp.json()
        self.assertFalse(data.get("success"))
        self.assertEqual(data.get("error", {}).get("code"), "PREVIEW_EXPIRED")

    # 14. Symbols filtering by kind and query
    def test_14_symbols_query_and_kind_filter(self):
        self.client.post("/workspace/open", json={"path": self.test_dir})
        self.client.post("/workspace/index")

        # Kind filter = function
        fn_resp = self.client.get("/workspace/symbols?kind=function")
        fn_data = fn_resp.json()
        self.assertTrue(fn_data.get("success"))
        for sym in fn_data.get("data", {}).get("symbols", []):
            self.assertEqual(sym.get("kind"), "function")

        # Query filter = Calc
        query_resp = self.client.get("/workspace/symbols?query=Calc")
        query_data = query_resp.json()
        self.assertTrue(query_data.get("success"))
        symbols = query_data.get("data", {}).get("symbols", [])
        self.assertGreaterEqual(len(symbols), 1)
        self.assertTrue(any("calc" in s["name"].lower() or "calc" in s["filePath"].lower() for s in symbols))

    # 15. Git commit on clean tree returns NOTHING_TO_COMMIT
    def test_15_git_commit_clean_tree(self):
        self.client.post("/workspace/open", json={"path": self.test_dir})
        subprocess.run(["git", "init"], cwd=self.test_dir, capture_output=True, check=True)
        subprocess.run(["git", "config", "user.name", "Intellego Test"], cwd=self.test_dir, capture_output=True, check=True)
        subprocess.run(["git", "config", "user.email", "test@intellego.ai"], cwd=self.test_dir, capture_output=True, check=True)
        # Initial commit
        self.client.post("/git/commit", json={"message": "initial commit"})
        # Second commit with nothing staged/changed
        clean_resp = self.client.post("/git/commit", json={"message": "empty commit"})
        data = clean_resp.json()
        self.assertFalse(data.get("success"))
        self.assertEqual(data.get("error", {}).get("code"), "NOTHING_TO_COMMIT")

    # 16. Workspace close clears pending previews
    def test_16_workspace_close_clears_previews(self):
        self.client.post("/workspace/open", json={"path": self.test_dir})
        prev_resp = self.client.post("/edit/preview", json={
            "filePath": "calc.py",
            "proposedContent": "# preview to clear",
            "operation": "replace"
        })
        pid = prev_resp.json().get("data", {}).get("id")
        self.assertIn(pid, tool_runtime.pending_previews)

        self.client.post("/workspace/close")
        self.assertNotIn(pid, tool_runtime.pending_previews)

    # 17. Absence of demo_cli.py and no silent '.' auto-open
    def test_17_no_demo_cli_and_no_silent_auto_open(self):
        self.assertFalse(
            os.path.exists(os.path.join(ENGINE_DIR, "demo_cli.py")),
            "demo_cli.py violates GEMINI.md §6 and must remain deleted",
        )
        self.client.post("/workspace/close")

        # HTTP endpoints must reject cleanly with NO_ACTIVE_WORKSPACE
        for method, path, kwargs in [
            ("post", "/edit/preview", {"json": {"filePath": "x.py", "proposedContent": "1"}}),
            ("post", "/chat/stream", {"json": {"message": "hello"}}),
            ("get", "/memory", {}),
            ("post", "/memory", {"json": {"key": "k", "category": "c", "value": "v"}}),
            ("post", "/tool/search", {"json": {"query": "hello"}}),
            ("post", "/session/clear", {"json": {}}),
            ("post", "/workspace/index", {}),
            ("get", "/git/status", {}),
            ("post", "/git/commit", {"json": {"message": "x"}}),
        ]:
            resp = getattr(self.client, method)(path, **kwargs)
            payload = resp.json()
            self.assertFalse(payload.get("success"), f"Expected failure on {path}")
            self.assertEqual(payload.get("specVersion"), "spec-v1.0.0")
            self.assertEqual(payload.get("error", {}).get("code"), "NO_ACTIVE_WORKSPACE")

        # WebSocket /chat/stream must return typed error frame NO_ACTIVE_WORKSPACE
        with self.client.websocket_connect("/chat/stream") as ws:
            ws.send_json({"message": "hello without workspace"})
            frame = ws.receive_json()
            self.assertEqual(frame.get("type"), "error")
            self.assertEqual(frame.get("error", {}).get("code"), "NO_ACTIVE_WORKSPACE")

    # 18. Tree-sitter Python/JS/TS/TSX AST extraction & cross-file dependsOn edges
    def test_18_treesitter_ast_extraction_and_depends_on(self):
        os.makedirs(os.path.join(self.test_dir, "pkg"), exist_ok=True)
        with open(os.path.join(self.test_dir, "pkg", "math_utils.py"), "w", encoding="utf-8") as f:
            f.write("""API_VERSION = 1

async def compute_sum(a: int, b: int) -> int:
    return a + b
""")
        with open(os.path.join(self.test_dir, "pkg", "runner.py"), "w", encoding="utf-8") as f:
            f.write("""from pkg.math_utils import compute_sum

class Runner:
    async def run(self):
        return await compute_sum(2, 3)
""")
        with open(os.path.join(self.test_dir, "types.ts"), "w", encoding="utf-8") as f:
            f.write("""export interface UserProfile {
    name: string;
}

export const formatGreeting = (name: string): string => `Hi ${name}`;
""")
        with open(os.path.join(self.test_dir, "Widget.tsx"), "w", encoding="utf-8") as f:
            f.write("""import { formatGreeting } from './types';

export function Widget() {
    return formatGreeting('Intellego');
}
""")
        # Broken file to verify parser resilience
        with open(os.path.join(self.test_dir, "broken.py"), "w", encoding="utf-8") as f:
            f.write("""def valid_before_error():
    return 1

def broken_syntax(:
    pass
""")

        symbols = scanner.scan_workspace(self.test_dir)
        by_id = {s["id"]: s for s in symbols}

        self.assertIn("pkg/math_utils.py::API_VERSION", by_id)
        self.assertEqual(by_id["pkg/math_utils.py::API_VERSION"]["kind"], "variable")
        self.assertIn("pkg/math_utils.py::compute_sum", by_id)
        self.assertEqual(by_id["pkg/math_utils.py::compute_sum"]["kind"], "function")
        self.assertIn("pkg/runner.py::Runner", by_id)
        self.assertIn("pkg/runner.py::run", by_id)
        self.assertIn("types.ts::UserProfile", by_id)
        self.assertIn("types.ts::formatGreeting", by_id)
        self.assertEqual(by_id["types.ts::formatGreeting"]["kind"], "function")
        self.assertIn("Widget.tsx::Widget", by_id)
        self.assertIn("broken.py::valid_before_error", by_id)

        # Verify cross-file depends_on / dependsOn edges
        run_deps = by_id["pkg/runner.py::run"]["dependsOn"]
        self.assertIn("pkg/math_utils.py::compute_sum", run_deps)

        widget_deps = by_id["Widget.tsx::Widget"]["dependsOn"]
        self.assertIn("types.ts::formatGreeting", widget_deps)

    # 19. SHA-256 incremental indexing
    def test_19_sha256_incremental_indexing(self):
        open_resp = self.client.post("/workspace/open", json={"path": self.test_dir}).json()
        ws_id = open_resp["data"]["id"]
        self.client.post("/workspace/index")

        db_path = os.path.join(self.test_dir, ".intellego", "workspace.db")
        conn = db.get_connection(db_path)
        try:
            hashes_initial = db.get_file_hashes(conn, ws_id)
            symbols_initial = db.get_symbols(conn, ws_id)
        finally:
            conn.close()

        self.assertIn("calc.py", hashes_initial)
        self.assertIn("index.js", hashes_initial)

        # No changes -> 0 scanned files
        no_change = scanner.scan_workspace_incremental(
            self.test_dir, hashes_initial, existing_symbols=symbols_initial
        )
        self.assertEqual(no_change["scanned_files"], [])
        self.assertEqual(no_change["removed_files"], [])
        self.assertIn("calc.py", no_change["skipped_files"])

        # Modify calc.py, add extra.py, remove index.js
        with open(os.path.join(self.test_dir, "calc.py"), "w", encoding="utf-8") as f:
            f.write("""def divide(a: int, b: int) -> float:
    return a / b
""")
        with open(os.path.join(self.test_dir, "extra.py"), "w", encoding="utf-8") as f:
            f.write("""def extra_fn():
    return 42
""")
        os.remove(os.path.join(self.test_dir, "index.js"))

        delta = scanner.scan_workspace_incremental(
            self.test_dir, hashes_initial, existing_symbols=symbols_initial
        )
        self.assertEqual(sorted(delta["scanned_files"]), ["calc.py", "extra.py"])
        self.assertEqual(delta["removed_files"], ["index.js"])

        conn = db.get_connection(db_path)
        try:
            db.save_symbols_incremental(
                conn,
                ws_id,
                delta["symbols_by_file"],
                delta["removed_files"],
                delta["updated_hashes"],
                root_path=self.test_dir,
            )
            # Clean stale removed file hash record if updated_hashes only has active files
            remaining_hashes = db.get_file_hashes(conn, ws_id)
            remaining_symbols = db.get_symbols(conn, ws_id)
        finally:
            conn.close()

        self.assertNotIn("index.js", remaining_hashes)
        self.assertIn("extra.py", remaining_hashes)
        sym_names = [s["name"] for s in remaining_symbols]
        self.assertIn("divide", sym_names)
        self.assertIn("extra_fn", sym_names)
        self.assertNotIn("AppView", sym_names)

    # 20. Watchdog incremental RE-INDEXING & clean stop
    def test_20_watchdog_reindexing_and_clean_stop(self):
        # Test WorkspaceWatcher ignore filter & debounce directly
        events = []
        watcher = scanner.WorkspaceWatcher(
            self.test_dir,
            on_files_changed=lambda paths: events.append(paths),
            debounce_seconds=0.15,
        )
        watcher.start()
        try:
            self.assertTrue(watcher.is_running)
            ignored_dir = os.path.join(self.test_dir, "node_modules")
            os.makedirs(ignored_dir, exist_ok=True)
            with open(os.path.join(ignored_dir, "lib.js"), "w", encoding="utf-8") as f:
                f.write("export const x = 1;")
            with open(os.path.join(self.test_dir, "watched_mod.py"), "w", encoding="utf-8") as f:
                f.write("def watched_fn():\n    return 99\n")

            deadline = time.time() + 3.0
            while time.time() < deadline and not events:
                time.sleep(0.05)

            flattened = [p for batch in events for p in batch]
            self.assertIn("watched_mod.py", flattened)
            self.assertFalse(any("node_modules" in p for p in flattened))
        finally:
            watcher.stop(timeout=3.0)
        self.assertFalse(watcher.is_running)

        # Test main.py wired watcher updates SQLite symbols on file save & stops cleanly on close
        self.client.post("/workspace/open", json={"path": self.test_dir})
        self.client.post("/workspace/index")
        self.assertIsNotNone(main._active_watcher)
        self.assertTrue(main._active_watcher.is_running)

        initial_indexed_at = (
            self.client.get("/workspace/status").json().get("data", {}).get("lastIndexedAt")
        )

        with open(os.path.join(self.test_dir, "live_added.py"), "w", encoding="utf-8") as f:
            f.write("def live_added_symbol():\n    return 'ok'\n")

        # Poll in-memory /workspace/status (no SQLite I/O that could reset Win32 watcher batching)
        deadline = time.time() + 5.0
        reindexed = False
        while time.time() < deadline:
            st = self.client.get("/workspace/status").json().get("data", {})
            if st.get("lastIndexedAt") != initial_indexed_at and st.get("state") == "READY":
                reindexed = True
                break
            time.sleep(0.1)

        self.assertTrue(reindexed, "Watcher should trigger incremental re-index and return READY")
        syms = self.client.get("/workspace/symbols?query=live_added_symbol").json()["data"]["symbols"]
        found = any(s["name"] == "live_added_symbol" for s in syms)
        self.assertTrue(found, "Watcher should incrementally index live_added_symbol")

        self.client.post("/workspace/close")
        self.assertIsNone(main._active_watcher)

    # 21. Context Engine retrieval, 1-hop dependencies, memory, git, LKG fallback & token budget
    def test_21_context_engine_retrieval_lkg_and_budget(self):
        with open(os.path.join(self.test_dir, "consumer.py"), "w", encoding="utf-8") as f:
            f.write("""from calc import multiply

def compute_area(w: int, h: int) -> int:
    return multiply(w, h)
""")

        subprocess.run(["git", "init"], cwd=self.test_dir, capture_output=True, check=True)
        subprocess.run(["git", "config", "user.name", "Intellego Test"], cwd=self.test_dir, capture_output=True, check=True)
        subprocess.run(["git", "config", "user.email", "test@intellego.ai"], cwd=self.test_dir, capture_output=True, check=True)
        subprocess.run(["git", "add", "."], cwd=self.test_dir, capture_output=True, check=True)
        subprocess.run(["git", "commit", "-m", "feat: add consumer"], cwd=self.test_dir, capture_output=True, check=True)

        open_data = self.client.post("/workspace/open", json={"path": self.test_dir}).json()["data"]
        ws_id = open_data["id"]
        self.client.post("/workspace/index")
        self.client.post("/memory", json={
            "key": "coding_style",
            "category": "convention",
            "value": "Use explicit type hints everywhere"
        })

        db_path = os.path.join(self.test_dir, ".intellego", "workspace.db")
        bundle = context_engine.assemble_context(
            ws_id,
            db_path,
            self.test_dir,
            "How does compute_area work?",
            workspace_state="READY",
            token_budget=2200,
        )
        self.assertFalse(bundle["degraded"])
        self.assertEqual(bundle["source"], "graph")
        self.assertLessEqual(bundle["estimated_tokens"], 2200)
        self.assertGreater(bundle["baseline_tokens"], 0)
        sym_names = [s["name"] for s in bundle["matched_symbols"]]
        self.assertIn("compute_area", sym_names)
        self.assertIn("multiply", sym_names)  # 1-hop dependency
        self.assertTrue(any("Use explicit type hints everywhere" in m["value"] for m in bundle["memory_items"]))
        self.assertTrue(any("feat: add consumer" in c for c in bundle["git_commits"]))

        # LKG fallback during RE-INDEXING
        lkg = context_engine.assemble_context(
            ws_id,
            db_path,
            self.test_dir,
            "Different query during reindex",
            workspace_state="RE-INDEXING",
            token_budget=2200,
        )
        self.assertTrue(lkg["degraded"])
        self.assertEqual(lkg["source"], "last_known_good")
        self.assertIn("compute_area", lkg["context_text"])

        # Tight token budget check
        tight = context_engine.assemble_context(
            ws_id,
            db_path,
            self.test_dir,
            "How does compute_area work?",
            workspace_state="READY",
            token_budget=60,
        )
        self.assertLessEqual(tight["estimated_tokens"], 60)

    # 22. Search workspace & path-escape rejection
    def test_22_search_workspace_and_path_escape_rejection(self):
        self.client.post("/workspace/open", json={"path": self.test_dir})

        ok_resp = self.client.post("/tool/search", json={"query": "Calculator", "maxResults": 10}).json()
        self.assertTrue(ok_resp["success"])
        self.assertEqual(ok_resp["specVersion"], "spec-v1.0.0")
        results = ok_resp["data"]["results"]
        self.assertTrue(any(r["filePath"] == "calc.py" for r in results))

        # Path traversal rejected via API and directly
        bad_resp = self.client.post("/tool/search", json={"query": "Calculator", "subpath": "../../etc"}).json()
        self.assertFalse(bad_resp["success"])
        self.assertEqual(bad_resp["error"]["code"], "SEARCH_REJECTED")
        self.assertIn("Path traversal", bad_resp["error"]["detail"])

        with self.assertRaises(ValueError):
            tool_runtime.search_workspace(self.test_dir, "   ")
        with self.assertRaises(ValueError):
            tool_runtime.search_workspace(self.test_dir, "calc", subpath="../outside")

        # read_file_slice bounds & containment
        slice_data = tool_runtime.read_file_slice(self.test_dir, "calc.py", start_line=1, end_line=5)
        self.assertEqual(slice_data["filePath"], "calc.py")
        self.assertIn("import os", slice_data["content"])
        with self.assertRaises(ValueError):
            tool_runtime.read_file_slice(self.test_dir, "../../secret.txt")

    # 23. LangGraph 3-stage StateGraph execution & typed WS frames -> Diff Preview -> Apply
    def test_23_langgraph_three_stage_and_typed_ws_frames(self):
        self.client.post("/workspace/open", json={"path": self.test_dir})
        self.client.post("/workspace/index")

        # Direct stream_agent_run verification
        async def _collect():
            events = []
            async for ev in agent.stream_agent_run(
                [{"role": "user", "content": "create langgraph_demo.py"}],
                {"context_text": "Workspace files: calc.py", "matched_symbols": [], "memory_items": [], "git_commits": []},
                root_path=self.test_dir,
            ):
                events.append(ev)
            return events

        events = asyncio.run(_collect())
        stages = [e["stage"] for e in events if e.get("type") == "stage"]
        tokens = [e["token"] for e in events if e.get("type") == "token"]
        results = [e for e in events if e.get("type") == "result"]

        self.assertEqual(stages, ["planner", "coder", "reviewer"])
        self.assertGreater(len(tokens), 0)
        token_text = "".join(tokens)
        self.assertNotIn("<proposed_change", token_text)
        self.assertEqual(len(results), 1)
        self.assertTrue(results[0]["approved"])
        self.assertEqual(results[0]["proposed_changes"][0]["filePath"], "langgraph_demo.py")

        # WebSocket typed frames end-to-end
        frames = []
        with self.client.websocket_connect("/chat/stream") as ws:
            ws.send_json({"message": "create ws_generated.py"})
            while True:
                try:
                    frames.append(ws.receive_json())
                except Exception:
                    break

        ws_stages = [f["stage"] for f in frames if f.get("type") == "stage"]
        ws_tokens = [f["token"] for f in frames if f.get("type") == "token"]
        ws_previews = [f for f in frames if f.get("type") == "previews"]

        self.assertEqual(ws_stages, ["planner", "coder", "reviewer"])
        self.assertGreater(len(ws_tokens), 0)
        self.assertNotIn("<proposed_change", "".join(ws_tokens))
        self.assertNotIn("__INTELLEGO_PREVIEW_JSON__", "".join(ws_tokens))
        self.assertEqual(len(ws_previews), 1)
        preview_obj = ws_previews[0]["previews"][0]
        self.assertEqual(preview_obj["filePath"], "ws_generated.py")

        # File must NOT exist before explicit apply
        target_disk_path = os.path.join(self.test_dir, "ws_generated.py")
        self.assertFalse(os.path.exists(target_disk_path))

        apply_res = self.client.post("/edit/apply", json={"previewId": preview_obj["id"]}).json()
        self.assertTrue(apply_res["success"])
        self.assertTrue(os.path.exists(target_disk_path))

    # 24. Reviewer containment, secret redaction & revision cap (max 1 revision)
    def test_24_reviewer_containment_and_revision_cap(self):
        async def _run_unsafe():
            return await agent.AGENT_GRAPH.ainvoke({
                "messages": [{"role": "user", "content": "create ../../outside_escape.py"}],
                "user_query": "create ../../outside_escape.py",
                "context_text": "",
                "context_meta": {},
                "root_path": self.test_dir,
                "plan": "",
                "code_draft": "",
                "review_verdict": "",
                "review_feedback": "",
                "revision_count": 0,
                "approved": False,
                "final_response": "",
                "proposed_changes": [],
            })

        res = asyncio.run(_run_unsafe())
        self.assertTrue(res["approved"])
        self.assertEqual(res["revision_count"], 1)
        self.assertEqual(res["proposed_changes"], [])

        # Even if Coder stubbornly leaks a key & bad path on revision, Reviewer caps at 1 and sanitizes
        with patch.object(
            agent,
            "coder_node",
            side_effect=lambda state, config=None: {
                "code_draft": (
                    "Key is nvapi-abcdefghijklmnop1234\n"
                    '<proposed_change file="../../evil.py">bad</proposed_change>'
                ),
                "proposed_changes": [{"filePath": "../../evil.py", "content": "bad"}],
            },
        ):
            async def _run_stubborn():
                g = agent.build_agent_graph()
                return await g.ainvoke({
                    "messages": [{"role": "user", "content": "write ../../evil.py"}],
                    "user_query": "write ../../evil.py",
                    "context_text": "",
                    "context_meta": {},
                    "root_path": self.test_dir,
                    "plan": "",
                    "code_draft": "",
                    "review_verdict": "",
                    "review_feedback": "",
                    "revision_count": 0,
                    "approved": False,
                    "final_response": "",
                    "proposed_changes": [],
                })

            stubborn_res = asyncio.run(_run_stubborn())
            self.assertTrue(stubborn_res["approved"])
            self.assertEqual(stubborn_res["revision_count"], 1)
            self.assertEqual(stubborn_res["proposed_changes"], [])
            self.assertNotIn("nvapi-abcdefghijklmnop1234", stubborn_res["final_response"])
            self.assertIn("[REDACTED_API_KEY]", stubborn_res["final_response"])

    # 25. Live Nemotron retry backoff & chat_template_kwargs 400 fallback (mocked HTTP)
    def test_25_live_nemotron_retry_and_400_fallback(self):
        os.environ["INTELLEGO_MOCK_LLM"] = "0"
        agent.NEMOTRON_API_KEY = "nvapi-unit-test-secret-00001111"

        call_payloads = []
        sleep_delays = []

        class FakeAsyncClient:
            def __init__(self, *args, **kwargs):
                pass

            async def __aenter__(self):
                return self

            async def __aexit__(self, exc_type, exc, tb):
                return False

            def stream(self, method, url, headers=None, json=None):
                call_payloads.append(dict(json or {}))
                idx = len(call_payloads)
                if idx == 1:
                    # 400 rejecting chat_template_kwargs -> immediate fallback without it
                    return _MockStreamResponse(
                        400,
                        body=b'{"detail":"Unknown field chat_template_kwargs"}',
                    )
                if idx == 2:
                    # 429 rate limit -> exponential backoff retry
                    return _MockStreamResponse(429, body=b"rate limited")
                if idx == 3:
                    # 503 transient server error -> exponential backoff retry
                    return _MockStreamResponse(503, body=b"upstream busy")
                return _MockStreamResponse(
                    200,
                    lines=[
                        'data: {"choices":[{"delta":{"content":"APPROVED"}}]}',
                        "data: [DONE]",
                    ],
                )

        async def fake_sleep(delay):
            sleep_delays.append(delay)

        with patch("agent.httpx.AsyncClient", FakeAsyncClient), patch("agent.asyncio.sleep", fake_sleep):
            text = asyncio.run(agent._call_nemotron_chat([{"role": "user", "content": "hi"}]))

        self.assertEqual(text, "APPROVED")
        self.assertIn("chat_template_kwargs", call_payloads[0])
        self.assertNotIn("chat_template_kwargs", call_payloads[1])
        self.assertEqual(len(sleep_delays), 2)
        self.assertEqual(sleep_delays, [agent.RETRY_BACKOFF_BASE, agent.RETRY_BACKOFF_BASE * 2])

        # Verify exhausted retries raise structured NemotronAPIError without leaking key
        class AlwaysFailClient:
            def __init__(self, *args, **kwargs):
                pass

            async def __aenter__(self):
                return self

            async def __aexit__(self, exc_type, exc, tb):
                return False

            def stream(self, method, url, headers=None, json=None):
                return _MockStreamResponse(503, body=b"still down")

        with patch("agent.httpx.AsyncClient", AlwaysFailClient), patch("agent.asyncio.sleep", fake_sleep):
            with self.assertRaises(agent.NemotronAPIError) as ctx:
                asyncio.run(agent._call_nemotron_chat([{"role": "user", "content": "hi"}]))
        self.assertEqual(ctx.exception.code, "NEMOTRON_SERVER_ERROR")
        self.assertNotIn("nvapi-unit-test-secret", ctx.exception.detail)

    # 26. SQLite PRAGMAs, spec-v1.0.0 versioning, memory CRUD, session clear & safe /config
    def test_26_sqlite_pragmas_versioning_memory_and_session_clear(self):
        self.client.post("/workspace/open", json={"path": self.test_dir})
        db_path = os.path.join(self.test_dir, ".intellego", "workspace.db")

        conn = db.get_connection(db_path)
        try:
            jm = conn.execute("PRAGMA journal_mode;").fetchone()[0]
            fk = conn.execute("PRAGMA foreign_keys;").fetchone()[0]
            bt = conn.execute("PRAGMA busy_timeout;").fetchone()[0]
            sv = db.get_schema_version(conn)
        finally:
            conn.close()

        self.assertEqual(str(jm).lower(), "wal")
        self.assertEqual(fk, 1)
        self.assertEqual(bt, 5000)
        self.assertEqual(sv, "spec-v1.0.0")

        # Memory POST + GET + update + empty key rejection
        mem_set = self.client.post("/memory", json={
            "key": "framework",
            "category": "stack",
            "value": "FastAPI + LangGraph"
        }).json()
        self.assertTrue(mem_set["success"])
        self.assertEqual(mem_set["specVersion"], "spec-v1.0.0")

        mem_get = self.client.get("/memory").json()
        self.assertTrue(mem_get["success"])
        self.assertEqual(mem_get["data"]["items"][0]["value"], "FastAPI + LangGraph")

        bad_mem = self.client.post("/memory", json={"key": "   ", "category": "stack", "value": "x"}).json()
        self.assertFalse(bad_mem["success"])
        self.assertEqual(bad_mem["error"]["code"], "INVALID_MEMORY_KEY")

        # Session chat + clear
        self.client.post("/chat/stream", json={"message": "hello history"})
        hist_before = self.client.get("/session/history").json()["data"]["messages"]
        self.assertGreaterEqual(len(hist_before), 2)

        clr = self.client.post("/session/clear", json={}).json()
        self.assertTrue(clr["success"])
        self.assertGreaterEqual(clr["data"]["clearedCount"], 2)
        hist_after = self.client.get("/session/history").json()["data"]["messages"]
        self.assertEqual(hist_after, [])

        # Config never leaks NEMOTRON_API_KEY
        agent.NEMOTRON_API_KEY = "nvapi-secret-do-not-leak-99999"
        cfg = self.client.get("/config").json()
        self.assertTrue(cfg["success"])
        self.assertEqual(cfg["specVersion"], "spec-v1.0.0")
        self.assertEqual(cfg["data"]["host"], "127.0.0.1")
        self.assertEqual(cfg["data"]["specVersion"], "spec-v1.0.0")
        self.assertTrue(cfg["data"]["hasApiKey"])
        self.assertNotIn("nvapi-secret-do-not-leak", json.dumps(cfg))

    # 27. Loopback-only host guardrail check
    def test_27_loopback_only_guardrail(self):
        with open(os.path.join(ENGINE_DIR, "main.py"), "r", encoding="utf-8") as f:
            main_src = f.read()
        self.assertIn('host="127.0.0.1"', main_src)
        self.assertNotIn('host="0.0.0.0"', main_src)

    # 28. GET /git/diff and .intellego/ exclusion
    def test_28_git_diff_and_intellego_exclusion(self):
        self.client.post("/workspace/open", json={"path": self.test_dir})
        subprocess.run(["git", "init"], cwd=self.test_dir, capture_output=True, check=True)
        subprocess.run(["git", "config", "user.name", "Intellego Test"], cwd=self.test_dir, capture_output=True, check=True)
        subprocess.run(["git", "config", "user.email", "test@intellego.ai"], cwd=self.test_dir, capture_output=True, check=True)
        self.client.post("/git/commit", json={"message": "initial commit"})

        # Modify calc.py and mutate .intellego/workspace.db
        calc_path = os.path.join(self.test_dir, "calc.py")
        with open(calc_path, "a", encoding="utf-8") as f:
            f.write("\n# extra line added\n")

        db_path = os.path.join(self.test_dir, ".intellego", "workspace.db")
        os.makedirs(os.path.dirname(db_path), exist_ok=True)
        with open(db_path, "wb") as f:
            f.write(b"dummy db binary payload")

        # GET /git/status must NOT contain .intellego
        st_resp = self.client.get("/git/status")
        self.assertEqual(st_resp.status_code, 200)
        st_data = st_resp.json()
        self.assertTrue(st_data["success"])
        files_in_status = [c["file"] for c in st_data["data"]["changes"]]
        for f_name in files_in_status:
            self.assertFalse(f_name.startswith(".intellego"), f"Found .intellego in status: {f_name}")
        self.assertIn("calc.py", files_in_status)

        # GET /git/diff must contain calc.py diff and NOT contain .intellego
        diff_resp = self.client.get("/git/diff")
        self.assertEqual(diff_resp.status_code, 200)
        diff_data = diff_resp.json()
        self.assertTrue(diff_data["success"])
        self.assertEqual(diff_data["specVersion"], "spec-v1.0.0")
        self.assertTrue(diff_data["data"]["isGit"])
        self.assertIn("calc.py", diff_data["data"]["files"])
        self.assertIn("+# extra line added", diff_data["data"]["diff"])
        self.assertNotIn("workspace.db", diff_data["data"]["diff"])

        # Commit changes and verify .intellego was not staged
        commit_resp = self.client.post("/git/commit", json={"message": "update calc.py"})
        self.assertTrue(commit_resp.json()["success"])

        # Verify git does not have .intellego tracked
        ls_res = subprocess.run(["git", "ls-files", ".intellego"], cwd=self.test_dir, capture_output=True, text=True)
        self.assertEqual(ls_res.stdout.strip(), "")

    # 29. Insert preview & apply with line and anchor
    def test_29_edit_preview_and_apply_insert_operation(self):
        self.client.post("/workspace/open", json={"path": self.test_dir})
        calc_path = os.path.join(self.test_dir, "calc.py")

        # Test insert at line 5
        insert_code = "    # inserted at line 5\n"
        prev_res = self.client.post("/edit/preview", json={
            "filePath": "calc.py",
            "proposedContent": insert_code,
            "operation": "insert",
            "line": 5
        }).json()
        self.assertTrue(prev_res["success"])
        self.assertEqual(prev_res["data"]["operation"], "insert")
        diff_text = prev_res["data"]["diff"]
        self.assertIn("+    # inserted at line 5", diff_text)

        # Apply edit
        pid = prev_res["data"]["id"]
        apply_res = self.client.post("/edit/apply", json={"previewId": pid}).json()
        self.assertTrue(apply_res["success"])

        with open(calc_path, "r", encoding="utf-8") as f:
            new_lines = f.readlines()
        self.assertIn("    # inserted at line 5\n", new_lines)
        self.assertTrue(any("class Calculator" in line for line in new_lines))

        # Test insert after anchor "def multiply"
        anchor_code = "    # helper hook after multiply\n"
        anchor_prev = self.client.post("/edit/preview", json={
            "filePath": "calc.py",
            "proposedContent": anchor_code,
            "operation": "insert",
            "anchor": "def multiply"
        }).json()
        self.assertTrue(anchor_prev["success"])
        anchor_pid = anchor_prev["data"]["id"]
        apply_anchor = self.client.post("/edit/apply", json={"previewId": anchor_pid}).json()
        self.assertTrue(apply_anchor["success"])

        with open(calc_path, "r", encoding="utf-8") as f:
            content_after = f.read()
        self.assertIn("# helper hook after multiply", content_after)
        self.assertTrue(content_after.index("def multiply") < content_after.index("# helper hook after multiply"))

    # 30. Operation validation and 422 envelope
    def test_30_operation_validation_and_422_envelope(self):
        self.client.post("/workspace/open", json={"path": self.test_dir})
        # Invalid operation
        resp = self.client.post("/edit/preview", json={
            "filePath": "calc.py",
            "proposedContent": "foo",
            "operation": "unsupported_op"
        })
        self.assertEqual(resp.status_code, 422)
        data = resp.json()
        self.assertFalse(data["success"])
        self.assertEqual(data["specVersion"], "spec-v1.0.0")
        self.assertEqual(data["error"]["code"], "VALIDATION_ERROR")
        self.assertIn("Invalid operation", data["error"]["detail"])

    # 31. Uncaught exception 500 envelope
    def test_31_unhandled_exception_500_envelope(self):
        self.client.post("/workspace/open", json={"path": self.test_dir})
        with patch("main.tool_runtime.search_workspace", side_effect=RuntimeError("Simulated server crash")):
            resp = self.client.post("/tool/search", json={"query": "test"})
            self.assertEqual(resp.status_code, 500)
            data = resp.json()
            self.assertFalse(data["success"])
            self.assertEqual(data["specVersion"], "spec-v1.0.0")
            self.assertEqual(data["error"]["code"], "INTERNAL_SERVER_ERROR")
            self.assertIn("Simulated server crash", data["error"]["detail"])

    # 32. Context meta preservation, WebSocket meta frame & Coder existing file context
    def test_32_context_meta_and_coder_existing_file_context(self):
        self.client.post("/workspace/open", json={"path": self.test_dir})

        # Connect WebSocket and verify meta frame with savings_pct, estimated_tokens, baseline_tokens
        frames = []
        with self.client.websocket_connect("/chat/stream") as ws:
            ws.send_json({"message": "update calc.py to add subtract"})
            while True:
                try:
                    frames.append(ws.receive_json())
                except Exception:
                    break

        meta_frames = [f for f in frames if f.get("type") == "meta"]
        self.assertEqual(len(meta_frames), 1)
        cm = meta_frames[0]["context_meta"]
        self.assertIn("savings_pct", cm)
        self.assertIn("estimated_tokens", cm)
        self.assertIn("baseline_tokens", cm)

        # Verify Coder node read existing calc.py via read_file_slice and preserved Calculator
        previews = [f for f in frames if f.get("type") == "previews"]
        self.assertEqual(len(previews), 1)
        calc_preview = previews[0]["previews"][0]
        self.assertEqual(calc_preview["filePath"], "calc.py")
        self.assertIn("class Calculator", calc_preview["proposed_content"])
        self.assertIn("def subtract", calc_preview["proposed_content"])

    # 33. Open workspace clears pending previews
    def test_33_open_workspace_clears_previews(self):
        self.client.post("/workspace/open", json={"path": self.test_dir})
        prev_resp = self.client.post("/edit/preview", json={
            "filePath": "calc.py",
            "proposedContent": "# temp preview",
            "operation": "replace"
        }).json()
        pid = prev_resp["data"]["id"]
        self.assertIn(pid, tool_runtime.pending_previews)

        # Reopen workspace
        self.client.post("/workspace/open", json={"path": self.test_dir})
        self.assertNotIn(pid, tool_runtime.pending_previews)
        self.assertEqual(len(tool_runtime.pending_previews), 0)

    # 34. GET /workspace/graph contract: non-code files, strict import/path-scoped resolution, granularity
    def test_34_workspace_graph_contract_non_code_and_scoped_edges(self):
        os.makedirs(os.path.join(self.test_dir, "docs"), exist_ok=True)
        os.makedirs(os.path.join(self.test_dir, "sub"), exist_ok=True)

        with open(os.path.join(self.test_dir, "README.md"), "w", encoding="utf-8") as f:
            f.write("# Project\nSee [Spec](docs/SPEC.md) and [Web](https://example.com).\n")
        with open(os.path.join(self.test_dir, "docs", "SPEC.md"), "w", encoding="utf-8") as f:
            f.write("# Specification\nStandalone doc target.\n")
        with open(os.path.join(self.test_dir, "package.json"), "w", encoding="utf-8") as f:
            f.write('{"name": "demo", "main": "index.js"}\n')
        with open(os.path.join(self.test_dir, "styles.css"), "w", encoding="utf-8") as f:
            f.write("body { color: black; }\n")
        with open(os.path.join(self.test_dir, "app.css"), "w", encoding="utf-8") as f:
            f.write("@import './styles.css';\n")
        with open(os.path.join(self.test_dir, "empty.py"), "w", encoding="utf-8") as f:
            f.write("")

        # Two isolated files sharing identical symbol names WITHOUT importing each other
        with open(os.path.join(self.test_dir, "isolated_a.py"), "w", encoding="utf-8") as f:
            f.write("SHARED_CONFIG = 1\n\ndef shared_helper():\n    return 10\n")
        with open(os.path.join(self.test_dir, "isolated_b.py"), "w", encoding="utf-8") as f:
            f.write("def run_isolated():\n    return shared_helper() + SHARED_CONFIG\n")

        # Same-directory Python import + aliased qualified attribute call
        with open(os.path.join(self.test_dir, "sub", "db_mod.py"), "w", encoding="utf-8") as f:
            f.write("def init_store():\n    return True\n")
        with open(os.path.join(self.test_dir, "sub", "server.py"), "w", encoding="utf-8") as f:
            f.write("import db_mod as db\n\ndef start():\n    return db.init_store()\n")

        self.client.post("/workspace/open", json={"path": self.test_dir})
        self.client.post("/workspace/index")

        resp = self.client.get("/workspace/graph")
        self.assertEqual(resp.status_code, 200)
        payload = resp.json()
        self.assertTrue(payload["success"])
        self.assertEqual(payload["specVersion"], "spec-v1.0.0")

        data = payload["data"]
        self.assertEqual(data["granularity"], "file")
        nodes_by_id = {n["id"]: n for n in data["nodes"]}
        edges = data["edges"]
        edge_pairs = {(e["source"], e["target"]) for e in edges}

        # Non-code and empty files must be present with accurate fileType
        self.assertIn("file::README.md", nodes_by_id)
        self.assertEqual(nodes_by_id["file::README.md"]["fileType"], "doc")
        self.assertIn("file::docs/SPEC.md", nodes_by_id)
        self.assertIn("file::package.json", nodes_by_id)
        self.assertEqual(nodes_by_id["file::package.json"]["fileType"], "config")
        self.assertIn("file::styles.css", nodes_by_id)
        self.assertEqual(nodes_by_id["file::styles.css"]["fileType"], "style")
        self.assertIn("file::app.css", nodes_by_id)
        self.assertIn("file::empty.py", nodes_by_id)
        self.assertEqual(nodes_by_id["file::empty.py"]["fileType"], "code")

        # Referential integrity & zero self-loops
        for e in edges:
            self.assertIn(e["source"], nodes_by_id)
            self.assertIn(e["target"], nodes_by_id)
            self.assertNotEqual(e["source"], e["target"])

        # Expected path/import-scoped edges
        self.assertIn(("file::index.js", "file::calc.py"), edge_pairs)
        self.assertIn(("file::README.md", "file::docs/SPEC.md"), edge_pairs)
        self.assertIn(("file::package.json", "file::index.js"), edge_pairs)
        self.assertIn(("file::app.css", "file::styles.css"), edge_pairs)
        self.assertIn(("file::sub/server.py", "file::sub/db_mod.py"), edge_pairs)

        # Must NOT create bogus edge via naive global name matching
        self.assertNotIn(("file::isolated_b.py", "file::isolated_a.py"), edge_pairs)
        self.assertNotIn(("file::isolated_a.py", "file::isolated_b.py"), edge_pairs)

        # Symbol-level resolved edge from aliased module call
        sym_edge_pairs = {(e["source"], e["target"]) for e in data["symbolEdges"]}
        self.assertIn(("sub/server.py::start", "sub/db_mod.py::init_store"), sym_edge_pairs)
        self.assertNotIn(("isolated_b.py::run_isolated", "isolated_a.py::shared_helper"), sym_edge_pairs)

        # Granularity=symbol and includeNonCode=false
        sym_graph = self.client.get("/workspace/graph?granularity=symbol").json()
        self.assertTrue(sym_graph["success"])
        self.assertEqual(sym_graph["data"]["granularity"], "symbol")
        sym_nodes_map = {n["id"]: n for n in sym_graph["data"]["nodes"]}
        self.assertIn("sub/server.py::start", sym_nodes_map)
        self.assertIn("file::empty.py", sym_nodes_map)
        self.assertEqual(sym_nodes_map["file::empty.py"]["degree"], 0)
        self.assertIn("styles.css::file", sym_nodes_map)
        self.assertGreaterEqual(sym_nodes_map["styles.css::file"]["inDegree"], 1)

        code_only = self.client.get("/workspace/graph?includeNonCode=false").json()
        code_ids = {n["id"] for n in code_only["data"]["nodes"]}
        self.assertNotIn("file::README.md", code_ids)
        self.assertIn("file::calc.py", code_ids)

        # Invalid granularity returns structured error
        bad = self.client.get("/workspace/graph?granularity=invalid").json()
        self.assertFalse(bad["success"])
        self.assertEqual(bad["error"]["code"], "INVALID_GRANULARITY")

        # Closed workspace returns clean empty graph
        self.client.post("/workspace/close")
        empty_resp = self.client.get("/workspace/graph").json()
        self.assertTrue(empty_resp["success"])
        self.assertEqual(empty_resp["data"]["nodes"], [])
        self.assertEqual(empty_resp["data"]["edges"], [])

    # 35. Graph (x, y) layout persistence & warm-start across incremental and full re-index
    def test_35_graph_layout_persistence_and_warm_start(self):
        open_data = self.client.post("/workspace/open", json={"path": self.test_dir}).json()["data"]
        ws_id = open_data["id"]
        self.client.post("/workspace/index")

        # Save persisted coordinates
        save_resp = self.client.post("/workspace/graph/layout", json={
            "positions": [
                {"id": "file::calc.py", "x": 142.5, "y": -88.25},
                {"id": "file::index.js", "x": -64.0, "y": 91.0},
                {"id": "calc.py::Calculator", "x": 150.0, "y": -70.0},
            ]
        }).json()
        self.assertTrue(save_resp["success"])
        self.assertEqual(save_resp["data"]["savedCount"], 3)

        g1 = self.client.get("/workspace/graph").json()["data"]
        self.assertTrue(g1["stats"]["hasPersistedLayout"])
        n1 = {n["id"]: n for n in g1["nodes"]}
        self.assertAlmostEqual(n1["file::calc.py"]["x"], 142.5)
        self.assertAlmostEqual(n1["file::calc.py"]["y"], -88.25)
        self.assertAlmostEqual(n1["file::index.js"]["x"], -64.0)

        # Modify calc.py, add new_mod.py, remove index.js -> incremental re-index
        with open(os.path.join(self.test_dir, "calc.py"), "a", encoding="utf-8") as f:
            f.write("\ndef square(n: int) -> int:\n    return n * n\n")
        with open(os.path.join(self.test_dir, "new_mod.py"), "w", encoding="utf-8") as f:
            f.write("from calc import square\n\ndef area(s: int) -> int:\n    return square(s)\n")
        os.remove(os.path.join(self.test_dir, "index.js"))

        db_path = os.path.join(self.test_dir, ".intellego", "workspace.db")
        conn = db.get_connection(db_path)
        try:
            hashes = db.get_file_hashes(conn, ws_id)
            syms = db.get_symbols(conn, ws_id)
            delta = scanner.scan_workspace_incremental(self.test_dir, hashes, existing_symbols=syms)
            db.save_symbols_incremental(
                conn, ws_id, delta["symbols_by_file"], delta["removed_files"], delta["updated_hashes"], root_path=self.test_dir
            )
            saved_after_inc = db.get_graph_layout(conn, ws_id)
        finally:
            conn.close()

        # Surviving node keeps coordinates; removed file pruned
        self.assertIn("file::calc.py", saved_after_inc)
        self.assertNotIn("file::index.js", saved_after_inc)

        g2 = self.client.get("/workspace/graph").json()["data"]
        n2 = {n["id"]: n for n in g2["nodes"]}
        self.assertAlmostEqual(n2["file::calc.py"]["x"], 142.5)
        self.assertAlmostEqual(n2["file::calc.py"]["y"], -88.25)
        self.assertIsNone(n2["file::new_mod.py"]["x"])
        self.assertIsNone(n2["file::new_mod.py"]["y"])

        # Full POST /workspace/index also preserves surviving node coordinates
        self.client.post("/workspace/index")
        g3 = self.client.get("/workspace/graph").json()["data"]
        n3 = {n["id"]: n for n in g3["nodes"]}
        self.assertAlmostEqual(n3["file::calc.py"]["x"], 142.5)
        self.assertAlmostEqual(n3["file::calc.py"]["y"], -88.25)

        # Layout save when workspace closed returns NO_ACTIVE_WORKSPACE
        self.client.post("/workspace/close")
        closed_save = self.client.post("/workspace/graph/layout", json={"positions": [{"id": "file::calc.py", "x": 1, "y": 2}]}).json()
        self.assertFalse(closed_save["success"])
        self.assertEqual(closed_save["error"]["code"], "NO_ACTIVE_WORKSPACE")

    # 36. Graph edge-resolution & layout-safety regressions (pkg submodules, entrypoints, default exports, SQL LIKE, ws mismatch)
    def test_36_graph_edge_resolution_regressions_and_layout_safety(self):
        os.makedirs(os.path.join(self.test_dir, "pkg"), exist_ok=True)
        with open(os.path.join(self.test_dir, "pkg", "__init__.py"), "w", encoding="utf-8") as f:
            f.write('PKG_VERSION = "1.0"\n')
        with open(os.path.join(self.test_dir, "pkg", "utils.py"), "w", encoding="utf-8") as f:
            f.write("def unrelated_first():\n    return 0\n\ndef compute():\n    return 42\n")
        with open(os.path.join(self.test_dir, "pkg", "runner.py"), "w", encoding="utf-8") as f:
            f.write("from . import utils\n\ndef run():\n    return utils.compute()\n")
        with open(os.path.join(self.test_dir, "app_entry.py"), "w", encoding="utf-8") as f:
            f.write("from pkg import utils\n\ndef entry():\n    return utils.compute()\n")
        with open(os.path.join(self.test_dir, "dups.py"), "w", encoding="utf-8") as f:
            f.write("from pkg import utils\nclass A:\n    def run(self): return 1\nclass B:\n    def run(self): return utils.compute()\n")
        with open(os.path.join(self.test_dir, "polyfill.js"), "w", encoding="utf-8") as f:
            f.write('console.log("init");\n')
        with open(os.path.join(self.test_dir, "Comp.jsx"), "w", encoding="utf-8") as f:
            f.write("function privateHelper() { return 1; }\nexport default function RealComponent() { return privateHelper(); }\n")
        with open(os.path.join(self.test_dir, "main.jsx"), "w", encoding="utf-8") as f:
            f.write('import "./polyfill";\nimport AliasedComp from "./Comp";\nAliasedComp();\n')
        with open(os.path.join(self.test_dir, "index.html"), "w", encoding="utf-8") as f:
            f.write('<script type="module" src="/main.jsx"></script>\n')
        with open(os.path.join(self.test_dir, "a_b.py"), "w", encoding="utf-8") as f:
            f.write("def f1():\n    return 1\n")
        with open(os.path.join(self.test_dir, "axb.py"), "w", encoding="utf-8") as f:
            f.write("def f2():\n    return 2\n\ndef f3():\n    return 3\n")

        open_data = self.client.post("/workspace/open", json={"path": self.test_dir}).json()["data"]
        ws_id = open_data["id"]
        self.client.post("/workspace/index")

        g = self.client.get("/workspace/graph").json()["data"]
        edge_pairs = {(e["source"], e["target"]) for e in g["edges"]}
        sym_edges = {(e["source"], e["target"]) for e in g["symbolEdges"]}

        # Python `from pkg import utils` / `from . import utils` resolve to pkg/utils.py::compute, NOT pkg/__init__.py
        self.assertIn(("file::app_entry.py", "file::pkg/utils.py"), edge_pairs)
        self.assertNotIn(("file::app_entry.py", "file::pkg/__init__.py"), edge_pairs)
        self.assertIn(("file::pkg/runner.py", "file::pkg/utils.py"), edge_pairs)
        self.assertNotIn(("file::pkg/runner.py", "file::pkg/__init__.py"), edge_pairs)
        self.assertIn(("app_entry.py::entry", "pkg/utils.py::compute"), sym_edges)
        self.assertNotIn(("app_entry.py::entry", "pkg/utils.py::unrelated_first"), sym_edges)
        self.assertIn(("pkg/runner.py::run", "pkg/utils.py::compute"), sym_edges)

        # Duplicate method names preserve references for #2
        self.assertIn(("dups.py::run#2", "pkg/utils.py::compute"), sym_edges)

        # HTML -> import-only entrypoint -> side-effect-only module & aliased default export
        self.assertIn(("file::index.html", "file::main.jsx"), edge_pairs)
        self.assertIn(("file::main.jsx", "file::polyfill.js"), edge_pairs)
        self.assertIn(("file::main.jsx", "file::Comp.jsx"), edge_pairs)
        self.assertIn(("main.jsx::import::./Comp", "Comp.jsx::RealComponent"), sym_edges)

        # Granularity=symbol: imported zero-symbol file (polyfill.js) must have accurate inDegree/degree and not be counted as an orphan
        for url in ("/workspace/graph?granularity=symbol", "/workspace/graph?granularity=symbol&includeNonCode=false"):
            sym_g = self.client.get(url).json()["data"]
            sym_nodes_by_id = {n["id"]: n for n in sym_g["nodes"]}
            self.assertIn("file::polyfill.js", sym_nodes_by_id)
            polyfill_node = sym_nodes_by_id["file::polyfill.js"]
            self.assertGreaterEqual(polyfill_node["inDegree"], 1)
            self.assertEqual(polyfill_node["degree"], polyfill_node["inDegree"] + polyfill_node["outDegree"])
            self.assertGreater(polyfill_node["degree"], 0)
            orphan_ids = {n["id"] for n in sym_g["nodes"] if n["degree"] == 0}
            self.assertNotIn("file::polyfill.js", orphan_ids)
            self.assertEqual(sym_g["stats"]["orphanCount"], len(orphan_ids))

        # Workspace mismatch guard on layout save
        mismatch = self.client.post("/workspace/graph/layout", json={
            "workspaceId": "wrong-workspace-id",
            "positions": [{"id": "file::axb.py", "x": 1, "y": 2}]
        }).json()
        self.assertFalse(mismatch["success"])
        self.assertEqual(mismatch["error"]["code"], "WORKSPACE_MISMATCH")

        # SQLite incremental deletion of a_b.py must NOT wipe axb.py::f2 (LIKE '_' wildcard bug)
        ok_save = self.client.post("/workspace/graph/layout", json={
            "workspaceId": ws_id,
            "positions": [
                {"id": "file::a_b.py", "x": 1, "y": 2},
                {"id": "a_b.py::f1", "x": 3, "y": 4},
                {"id": "file::axb.py", "x": 10, "y": 20},
                {"id": "axb.py::f2", "x": 30, "y": 40},
                {"id": "axb.py::f3", "x": 50, "y": 60},
            ]
        }).json()
        self.assertTrue(ok_save["success"])

        os.remove(os.path.join(self.test_dir, "a_b.py"))
        with open(os.path.join(self.test_dir, "axb.py"), "w", encoding="utf-8") as f:
            f.write("def f2():\n    return 2\n")

        db_path = os.path.join(self.test_dir, ".intellego", "workspace.db")
        conn = db.get_connection(db_path)
        try:
            hashes = db.get_file_hashes(conn, ws_id)
            syms = db.get_symbols(conn, ws_id)
            delta = scanner.scan_workspace_incremental(self.test_dir, hashes, existing_symbols=syms)
            db.save_symbols_incremental(
                conn, ws_id, delta["symbols_by_file"], delta["removed_files"], delta["updated_hashes"], root_path=self.test_dir
            )
            saved_after = db.get_graph_layout(conn, ws_id)
        finally:
            conn.close()

        self.assertNotIn("file::a_b.py", saved_after)
        self.assertNotIn("a_b.py::f1", saved_after)
        self.assertIn("file::axb.py", saved_after)
        self.assertIn("axb.py::f2", saved_after)
        self.assertNotIn("axb.py::f3", saved_after)

    # 37. Phase 10 read-only git introspection: /git/branches, /git/log, /git/blame + workspace jail
    def test_37_git_readonly_branches_log_blame(self):
        # Closed workspace must return NO_ACTIVE_WORKSPACE on all three endpoints
        self.client.post("/workspace/close")
        for url in ("/git/branches", "/git/log?limit=5", "/git/blame?path=calc.py"):
            resp = self.client.get(url)
            body = resp.json()
            self.assertFalse(body["success"])
            self.assertEqual(body["error"]["code"], "NO_ACTIVE_WORKSPACE")
            self.assertEqual(body["specVersion"], "spec-v1.0.0")

        # Open non-git workspace: graceful isGit=False responses
        self.client.post("/workspace/open", json={"path": self.test_dir})
        br_nogit = self.client.get("/git/branches").json()
        self.assertTrue(br_nogit["success"])
        self.assertFalse(br_nogit["data"]["isGit"])
        self.assertEqual(br_nogit["data"]["branches"], [])
        self.assertEqual(br_nogit["specVersion"], "spec-v1.0.0")

        log_nogit = self.client.get("/git/log").json()
        self.assertTrue(log_nogit["success"])
        self.assertFalse(log_nogit["data"]["isGit"])
        self.assertEqual(log_nogit["data"]["commits"], [])

        # Initialize git repo and create 2 commits + a second local branch (no checkout mutation via API)
        subprocess.run(["git", "init", "-b", "main"], cwd=self.test_dir, capture_output=True, check=True)
        subprocess.run(["git", "config", "user.name", "Intellego Test"], cwd=self.test_dir, capture_output=True, check=True)
        subprocess.run(["git", "config", "user.email", "test@intellego.ai"], cwd=self.test_dir, capture_output=True, check=True)

        calc_path = os.path.join(self.test_dir, "calc.py")
        with open(calc_path, "w", encoding="utf-8") as f:
            f.write("def add(a, b):\n    return a + b\n")
        self.client.post("/git/commit", json={"message": "first commit"})

        with open(calc_path, "a", encoding="utf-8") as f:
            f.write("\ndef sub(a, b):\n    return a - b\n")
        self.client.post("/git/commit", json={"message": "second commit|with pipe"})

        subprocess.run(["git", "branch", "feature/readonly"], cwd=self.test_dir, capture_output=True, check=True)

        # GET /git/branches
        br_resp = self.client.get("/git/branches")
        self.assertEqual(br_resp.status_code, 200)
        br_data = br_resp.json()
        self.assertTrue(br_data["success"])
        self.assertEqual(br_data["specVersion"], "spec-v1.0.0")
        self.assertTrue(br_data["data"]["isGit"])
        self.assertEqual(br_data["data"]["current"], "main")
        self.assertFalse(br_data["data"]["detached"])
        self.assertIn("main", br_data["data"]["branches"])
        self.assertIn("feature/readonly", br_data["data"]["branches"])

        # GET /git/log?limit=1 and default limit
        log_one = self.client.get("/git/log?limit=1").json()
        self.assertTrue(log_one["success"])
        self.assertEqual(log_one["specVersion"], "spec-v1.0.0")
        self.assertEqual(len(log_one["data"]["commits"]), 1)
        c0 = log_one["data"]["commits"][0]
        for key in ("hash", "shortHash", "author", "date", "subject"):
            self.assertIn(key, c0)
        self.assertEqual(c0["author"], "Intellego Test")
        self.assertEqual(c0["subject"], "second commit|with pipe")
        self.assertEqual(len(c0["hash"]), 40)

        log_all = self.client.get("/git/log?limit=20").json()
        self.assertEqual(len(log_all["data"]["commits"]), 2)
        self.assertEqual(log_all["data"]["commits"][1]["subject"], "first commit")

        # GET /git/blame?path=calc.py
        blame_resp = self.client.get("/git/blame", params={"path": "calc.py"})
        self.assertEqual(blame_resp.status_code, 200)
        blame_data = blame_resp.json()
        self.assertTrue(blame_data["success"])
        self.assertEqual(blame_data["specVersion"], "spec-v1.0.0")
        self.assertEqual(blame_data["data"]["path"], "calc.py")
        lines = blame_data["data"]["lines"]
        self.assertGreaterEqual(len(lines), 4)
        self.assertEqual(lines[0]["line"], 1)
        self.assertEqual(lines[0]["author"], "Intellego Test")
        self.assertIn("def add(a, b):", lines[0]["content"])
        self.assertEqual(lines[0]["summary"], "first commit")
        self.assertEqual(lines[-1]["summary"], "second commit|with pipe")

        # Traversal outside workspace MUST return 403
        outside_file = os.path.join(os.path.dirname(self.test_dir), "outside_secret.txt")
        with open(outside_file, "w", encoding="utf-8") as f:
            f.write("secret\n")
        try:
            trav_rel = self.client.get("/git/blame", params={"path": "../outside_secret.txt"})
            self.assertEqual(trav_rel.status_code, 403)
            self.assertFalse(trav_rel.json()["success"])
            self.assertEqual(trav_rel.json()["error"]["code"], "PATH_TRAVERSAL_DENIED")

            trav_abs = self.client.get("/git/blame", params={"path": outside_file})
            self.assertEqual(trav_abs.status_code, 403)
            self.assertFalse(trav_abs.json()["success"])
        finally:
            if os.path.exists(outside_file):
                os.remove(outside_file)

        # Missing path param -> 400; missing in-workspace file -> 404
        missing_param = self.client.get("/git/blame")
        self.assertEqual(missing_param.status_code, 400)
        missing_file = self.client.get("/git/blame", params={"path": "does_not_exist.py"})
        self.assertEqual(missing_file.status_code, 404)

    # 38. Phase 10 approval-gated git mutations & preview-gated docs generation
    def test_38_git_gated_mutations_and_docs_preview(self):
        self.client.post("/workspace/open", json={"path": self.test_dir})
        subprocess.run(["git", "init", "-b", "main"], cwd=self.test_dir, capture_output=True, check=True)
        subprocess.run(["git", "config", "user.name", "Intellego Test"], cwd=self.test_dir, capture_output=True, check=True)
        subprocess.run(["git", "config", "user.email", "test@intellego.ai"], cwd=self.test_dir, capture_output=True, check=True)

        calc_path = os.path.join(self.test_dir, "calc.py")
        with open(calc_path, "w", encoding="utf-8") as f:
            f.write("def add(a, b):\n    return a + b\n")
        self.client.post("/git/commit", json={"message": "initial commit"})
        self.client.post("/workspace/index")

        # 1. Approval gate: approved=false / omitted MUST return 400 APPROVAL_REQUIRED
        for path, payload in (
            ("/git/branch/create", {"name": "feat/test"}),
            ("/git/branch/create", {"name": "feat/test", "approved": False}),
            ("/git/checkout", {"branch": "main", "approved": False}),
            ("/git/stash", {"message": "wip", "approved": False}),
            ("/git/stash/pop", {"ref": "stash@{0}", "approved": False}),
        ):
            r = self.client.post(path, json=payload)
            self.assertEqual(r.status_code, 400, f"Expected 400 for {path} with {payload}")
            body = r.json()
            self.assertFalse(body["success"])
            self.assertEqual(body["error"]["code"], "APPROVAL_REQUIRED")
            self.assertEqual(body["specVersion"], "spec-v1.0.0")

        # 2. Branch name validation rejects unsafe names
        for bad_name in ("-evil", "a..b", "bad name", "foo;rm -rf /", "a@{1}", "x.lock"):
            r = self.client.post("/git/branch/create", json={"name": bad_name, "approved": True})
            self.assertEqual(r.status_code, 400, f"Expected 400 for branch '{bad_name}'")
            self.assertEqual(r.json()["error"]["code"], "INVALID_BRANCH_NAME")

        # 3. Approved branch create + checkout
        c_res = self.client.post("/git/branch/create", json={"name": "feat/wave2", "approved": True})
        self.assertEqual(c_res.status_code, 200)
        self.assertTrue(c_res.json()["success"])
        self.assertEqual(self.client.get("/git/branches").json()["data"]["current"], "main")

        co_res = self.client.post("/git/checkout", json={"branch": "feat/wave2", "approved": True})
        self.assertEqual(co_res.status_code, 200)
        self.assertEqual(self.client.get("/git/branches").json()["data"]["current"], "feat/wave2")

        # Missing branch checkout -> 404
        co_missing = self.client.post("/git/checkout", json={"branch": "nope/missing", "approved": True})
        self.assertEqual(co_missing.status_code, 404)

        # 4. Stash push, list, pop (invalid ref rejected)
        with open(calc_path, "a", encoding="utf-8") as f:
            f.write("\n# stashed line\n")
        st_res = self.client.post("/git/stash", json={"message": "save calc", "approved": True})
        self.assertEqual(st_res.status_code, 200)
        self.assertTrue(st_res.json()["success"])

        st_list = self.client.get("/git/stashes").json()
        self.assertTrue(st_list["success"])
        self.assertEqual(st_list["specVersion"], "spec-v1.0.0")
        self.assertEqual(len(st_list["data"]["stashes"]), 1)
        self.assertIn("save calc", st_list["data"]["stashes"][0]["message"])

        bad_pop = self.client.post("/git/stash/pop", json={"ref": "--drop", "approved": True})
        self.assertEqual(bad_pop.status_code, 400)
        self.assertEqual(bad_pop.json()["error"]["code"], "INVALID_STASH_REF")

        pop_res = self.client.post("/git/stash/pop", json={"ref": "stash@{0}", "approved": True})
        self.assertEqual(pop_res.status_code, 200)
        with open(calc_path, "r", encoding="utf-8") as f:
            self.assertIn("# stashed line", f.read())

        # 5. POST /docs/generate creates preview ONLY — never writes to disk before /edit/apply
        readme_path = os.path.join(self.test_dir, "README.md")
        self.assertFalse(os.path.exists(readme_path))
        bad_doc = self.client.post("/docs/generate", json={"target": "../evil.md"})
        self.assertEqual(bad_doc.status_code, 400)
        self.assertEqual(bad_doc.json()["error"]["code"], "INVALID_DOC_TARGET")

        doc_resp = self.client.post("/docs/generate", json={"target": "README.md"})
        self.assertEqual(doc_resp.status_code, 200)
        doc_body = doc_resp.json()
        self.assertTrue(doc_body["success"])
        self.assertEqual(doc_body["specVersion"], "spec-v1.0.0")
        preview_id = doc_body["data"]["previewId"]
        self.assertTrue(preview_id)
        self.assertTrue(doc_body["data"]["requiresApproval"])
        self.assertIn("Python", doc_body["data"]["proposed_content"])
        self.assertIn("feat/wave2", doc_body["data"]["proposed_content"])
        # Disk must still NOT contain README.md until explicit apply
        self.assertFalse(os.path.exists(readme_path))

        # Explicit apply writes README.md
        apply_res = self.client.post("/edit/apply", json={"previewId": preview_id}).json()
        self.assertTrue(apply_res["success"])
        self.assertTrue(os.path.exists(readme_path))


def _make_hs256_jwt(header: dict, claims: dict, secret: str) -> str:
    import base64
    import hashlib
    import hmac

    def _b64u(raw: bytes) -> str:
        return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")

    h_seg = _b64u(json.dumps(header, separators=(",", ":")).encode("utf-8"))
    p_seg = _b64u(json.dumps(claims, separators=(",", ":")).encode("utf-8"))
    signing_in = f"{h_seg}.{p_seg}".encode("ascii")
    if header.get("alg") == "none":
        sig = ""
    else:
        sig = _b64u(hmac.new(secret.encode("utf-8"), signing_in, hashlib.sha256).digest())
    return f"{h_seg}.{p_seg}.{sig}"


class IntellegoV2V3TestSuite(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import v2_v3

        cls.v2_v3 = v2_v3
        cls._prev_mock = os.environ.get("INTELLEGO_MOCK_LLM")
        os.environ["INTELLEGO_MOCK_LLM"] = "1"
        cls._orig_provider = agent.ACTIVE_PROVIDER
        cls._orig_model = agent.MODEL_NAME
        cls._orig_url = agent.API_URL
        cls._orig_key = agent.NEMOTRON_API_KEY
        cls.client = TestClient(main.app, raise_server_exceptions=False)

    @classmethod
    def tearDownClass(cls):
        if cls._prev_mock is None:
            os.environ.pop("INTELLEGO_MOCK_LLM", None)
        else:
            os.environ["INTELLEGO_MOCK_LLM"] = cls._prev_mock
        agent.ACTIVE_PROVIDER = cls._orig_provider
        agent.MODEL_NAME = cls._orig_model
        agent.API_URL = cls._orig_url
        agent.NEMOTRON_API_KEY = cls._orig_key
        cls.v2_v3.RUNTIME_PROVIDER_KEYS.clear()

    def setUp(self):
        os.environ["INTELLEGO_MOCK_LLM"] = "1"
        agent.ACTIVE_PROVIDER = "nemotron"
        agent.MODEL_NAME = self._orig_model
        agent.API_URL = self._orig_url
        agent.NEMOTRON_API_KEY = self._orig_key
        self.v2_v3.RUNTIME_PROVIDER_KEYS.clear()

        self.test_dir = tempfile.mkdtemp(prefix="intellego_v2v3_ws_")
        with open(os.path.join(self.test_dir, "calc.py"), "w", encoding="utf-8") as f:
            f.write(
                "class Calculator:\n"
                "    def add(self, a: int, b: int) -> int:\n"
                "        return a + b\n\n"
                "def multiply(x: int, y: int) -> int:\n"
                "    return x * y\n\n"
                "def unused_orphan_helper() -> str:\n"
                "    return 'never_called'\n"
            )
        with open(os.path.join(self.test_dir, "consumer.py"), "w", encoding="utf-8") as f:
            f.write(
                "from calc import Calculator, multiply\n\n"
                "def compute_total(a: int, b: int) -> int:\n"
                "    c = Calculator()\n"
                "    return c.add(a, multiply(a, b))\n"
            )

    def tearDown(self):
        self.client.post("/workspace/close")
        agent.ACTIVE_PROVIDER = "nemotron"
        agent.MODEL_NAME = self._orig_model
        agent.API_URL = self._orig_url
        agent.NEMOTRON_API_KEY = self._orig_key
        self.v2_v3.RUNTIME_PROVIDER_KEYS.clear()
        os.environ["INTELLEGO_MOCK_LLM"] = "1"
        if os.path.exists(self.test_dir):
            shutil.rmtree(self.test_dir, ignore_errors=True)

    def _collect_ws_chat(self, payload: dict) -> list:
        frames = []
        with self.client.websocket_connect("/chat/stream") as ws:
            ws.send_json(payload)
            while True:
                try:
                    frames.append(ws.receive_json())
                except Exception:
                    break
        return frames

    def test_39_v2_multi_agent_runtime_and_skills_system(self):
        self.client.post("/workspace/open", json={"path": self.test_dir})
        self.client.post("/workspace/index")

        ag_res = self.client.get("/agents").json()
        self.assertTrue(ag_res["success"])
        agent_ids = [a["id"] for a in ag_res["data"]["agents"]]
        self.assertEqual(
            agent_ids,
            ["planner", "architect", "debugger", "security_auditor", "tester", "documenter", "coder", "reviewer"],
        )

        sk_res = self.client.get("/skills").json()
        self.assertTrue(sk_res["success"])
        slashes = {s["slash"] for s in sk_res["data"]["skills"]}
        for expected in ("/architect", "/reviewer", "/security", "/tester", "/debugger", "/documenter", "/explain", "/commit"):
            self.assertIn(expected, slashes)

        # /architect routes through planner -> architect -> coder -> reviewer
        arch_frames = self._collect_ws_chat({"message": "/architect review calc boundaries"})
        arch_stages = [f["stage"] for f in arch_frames if f.get("type") == "stage"]
        self.assertEqual(arch_stages, ["planner", "architect", "coder", "reviewer"])
        arch_text = "".join(f.get("token", "") for f in arch_frames if f.get("type") == "token")
        self.assertIn("Architect Blueprint", arch_text)

        # /tester calc.py generates a preview for tests/test_calc.py without touching disk
        test_frames = self._collect_ws_chat({"message": "/tester calc.py"})
        test_stages = [f["stage"] for f in test_frames if f.get("type") == "stage"]
        self.assertEqual(test_stages, ["planner", "tester", "coder", "reviewer"])
        prev_frames = [f for f in test_frames if f.get("type") == "previews"]
        self.assertEqual(len(prev_frames), 1)
        self.assertEqual(prev_frames[0]["previews"][0]["filePath"], "tests/test_calc.py")
        self.assertFalse(os.path.exists(os.path.join(self.test_dir, "tests", "test_calc.py")))

        # Full Multi-Agent Swarm mode with bug keyword traverses all 7 active nodes
        full_frames = self._collect_ws_chat({"message": "trace bug in compute_total", "agentMode": "full"})
        full_stages = [f["stage"] for f in full_frames if f.get("type") == "stage"]
        self.assertEqual(
            full_stages,
            ["planner", "architect", "debugger", "security_auditor", "tester", "documenter", "coder", "reviewer"],
        )

    def test_40_v2_security_analysis_and_secret_redaction(self):
        self.client.post("/workspace/open", json={"path": self.test_dir})
        vuln_path = os.path.join(self.test_dir, "vuln_sample.py")
        fake_secret = "sk-ant-" + ("A1b2C3d4E5" * 3)
        with open(vuln_path, "w", encoding="utf-8") as f:
            f.write(
                "import pickle\nimport subprocess\n\n"
                f'LEAKED = "{fake_secret}"\n'
                "def bad_sql(cursor, uid):\n"
                '    cursor.execute(f"SELECT * FROM users WHERE id = {uid}")\n'
                "def bad_cmd(arg):\n"
                "    subprocess.run(arg, shell=True)\n"
                "    eval(arg)\n"
                "    pickle.loads(b'123')\n"
            )

        scan_resp = self.client.post("/security/scan", json={})
        self.assertEqual(scan_resp.status_code, 200)
        body = scan_resp.json()
        self.assertTrue(body["success"])
        categories = {f["category"] for f in body["data"]["findings"]}
        for cat in ("hardcoded-secret", "sql-injection", "command-injection", "code-injection", "insecure-deserialization"):
            self.assertIn(cat, categories)
        # Ensure raw leaked key never appears in returned scan JSON
        self.assertNotIn(fake_secret, json.dumps(body))

        # Path traversal subpath must return 403 PATH_TRAVERSAL_DENIED
        esc = self.client.post("/security/scan", json={"subpath": "../../outside"})
        self.assertEqual(esc.status_code, 403)
        self.assertEqual(esc.json()["error"]["code"], "PATH_TRAVERSAL_DENIED")

    def test_41_v2_testing_automation_preview_gate_and_env_scrubbing(self):
        self.client.post("/workspace/open", json={"path": self.test_dir})
        self.client.post("/workspace/index")

        gen_resp = self.client.post("/testing/generate", json={"targetFile": "calc.py"}).json()
        self.assertTrue(gen_resp["success"])
        self.assertEqual(gen_resp["data"]["testFile"], "tests/test_calc.py")
        pid = gen_resp["data"]["preview"]["id"]
        disk_test = os.path.join(self.test_dir, "tests", "test_calc.py")
        self.assertFalse(os.path.exists(disk_test))

        # Apply preview to create real test file
        self.assertTrue(self.client.post("/edit/apply", json={"previewId": pid}).json()["success"])
        self.assertTrue(os.path.exists(disk_test))

        # Unapproved test run rejected
        unapp = self.client.post("/testing/run", json={"runner": "unittest", "approved": False})
        self.assertEqual(unapp.status_code, 400)
        self.assertEqual(unapp.json()["error"]["code"], "APPROVAL_REQUIRED")

        # Option-flag injection and path traversal rejected
        flag_inj = self.client.post("/testing/run", json={"runner": "unittest", "target": "--verbose", "approved": True})
        self.assertEqual(flag_inj.status_code, 400)
        trav = self.client.post("/testing/run", json={"runner": "unittest", "target": "../outside.py", "approved": True})
        self.assertEqual(trav.status_code, 403)

        # Plant env-exfiltration probe test to prove API keys are scrubbed from child process
        probe_path = os.path.join(self.test_dir, "test_env_probe.py")
        with open(probe_path, "w", encoding="utf-8") as f:
            f.write(
                "import os, unittest\n"
                "class Probe(unittest.TestCase):\n"
                "    def test_no_leaked_keys(self):\n"
                "        self.assertIsNone(os.environ.get('NEMOTRON_API_KEY'))\n"
                "        self.assertIsNone(os.environ.get('OPENAI_API_KEY'))\n"
            )
        prev_oai = os.environ.get("OPENAI_API_KEY")
        os.environ["OPENAI_API_KEY"] = "sk-proj-supersecretkey1234567890"
        try:
            run_res = self.client.post(
                "/testing/run",
                json={"runner": "unittest", "target": "test_env_probe.py", "approved": True},
            ).json()
            self.assertTrue(run_res["success"])
            self.assertTrue(run_res["data"]["passed"], run_res["data"]["output"])
        finally:
            if prev_oai is None:
                os.environ.pop("OPENAI_API_KEY", None)
            else:
                os.environ["OPENAI_API_KEY"] = prev_oai

    def test_42_v2_multifile_refactoring_rename_extract_and_dead_code(self):
        self.client.post("/workspace/open", json={"path": self.test_dir})
        self.client.post("/workspace/index")

        # Invalid identifier / keyword rename rejected
        for bad_new in ("123invalid", "class", "Calculator"):
            bad = self.client.post(
                "/refactor/preview",
                json={"operation": "rename_symbol", "oldName": "Calculator", "newName": bad_new},
            )
            self.assertEqual(bad.status_code, 400)

        # Dead-code scan finds unused_orphan_helper but NOT Calculator or multiply
        dead_res = self.client.post("/refactor/preview", json={"operation": "dead_code_scan"}).json()
        self.assertTrue(dead_res["success"])
        dead_names = {c["name"] for c in dead_res["data"]["candidates"]}
        self.assertIn("unused_orphan_helper", dead_names)
        self.assertNotIn("Calculator", dead_names)
        self.assertNotIn("multiply", dead_names)

        # Multi-file rename_symbol across calc.py + consumer.py (preview-only)
        ren_res = self.client.post(
            "/refactor/preview",
            json={"operation": "rename_symbol", "oldName": "Calculator", "newName": "MathEngine"},
        ).json()
        self.assertTrue(ren_res["success"])
        self.assertEqual(ren_res["data"]["affectedFileCount"], 2)
        with open(os.path.join(self.test_dir, "calc.py"), "r", encoding="utf-8") as f:
            self.assertIn("class Calculator:", f.read())
        for prev in ren_res["data"]["previews"]:
            self.assertTrue(self.client.post("/edit/apply", json={"previewId": prev["id"]}).json()["success"])
        with open(os.path.join(self.test_dir, "consumer.py"), "r", encoding="utf-8") as f:
            self.assertIn("MathEngine", f.read())

        # Extract module: move multiply from calc.py -> math_ops.py
        ext_res = self.client.post(
            "/refactor/preview",
            json={
                "operation": "extract_module",
                "sourceFile": "calc.py",
                "targetFile": "math_ops.py",
                "symbolName": "multiply",
            },
        ).json()
        self.assertTrue(ext_res["success"])
        self.assertEqual(ext_res["data"]["affectedFileCount"], 2)
        self.assertFalse(os.path.exists(os.path.join(self.test_dir, "math_ops.py")))
        for prev in ext_res["data"]["previews"]:
            self.assertTrue(self.client.post("/edit/apply", json={"previewId": prev["id"]}).json()["success"])
        self.assertTrue(os.path.exists(os.path.join(self.test_dir, "math_ops.py")))
        with open(os.path.join(self.test_dir, "calc.py"), "r", encoding="utf-8") as f:
            self.assertIn("from math_ops import multiply", f.read())

    def test_43_v2_plugin_sdk_empty_repo_scaffold_and_advanced_docs(self):
        self.client.post("/workspace/open", json={"path": self.test_dir})
        self.client.post("/workspace/index")

        # Reject ReDoS regex and built-in skill override
        redos_resp = self.client.post(
            "/plugins/register",
            json={
                "manifest": {
                    "id": "evil-redos",
                    "name": "Evil ReDoS",
                    "version": "1.0.0",
                    "securityRules": [{"pattern": "(a+)+$", "severity": "high"}],
                }
            },
        )
        self.assertEqual(redos_resp.status_code, 400)

        override_resp = self.client.post(
            "/plugins/register",
            json={
                "manifest": {
                    "id": "override-attempt",
                    "name": "Override",
                    "version": "1.0.0",
                    "skills": [{"slash": "/security", "agent": "security_auditor"}],
                }
            },
        )
        self.assertEqual(override_resp.status_code, 400)

        # Register valid plugin with custom skill + custom security rule
        reg_resp = self.client.post(
            "/plugins/register",
            json={
                "manifest": {
                    "id": "acme-rules",
                    "name": "Acme Policy Kit",
                    "version": "1.2.0",
                    "skills": [{"slash": "/perf", "name": "Perf Audit", "agent": "architect"}],
                    "securityRules": [
                        {
                            "id": "ACME-001",
                            "pattern": "FORBIDDEN_LEGACY_CALL\\(",
                            "severity": "high",
                            "category": "legacy-api",
                            "cwe": "CWE-477",
                        }
                    ],
                }
            },
        )
        self.assertEqual(reg_resp.status_code, 200)
        self.assertIn("/perf", {s["slash"] for s in self.client.get("/skills").json()["data"]["skills"]})

        with open(os.path.join(self.test_dir, "legacy.py"), "w", encoding="utf-8") as f:
            f.write("FORBIDDEN_LEGACY_CALL()\n")
        sc = self.client.post("/security/scan", json={"subpath": "legacy.py"}).json()
        self.assertTrue(any(f["ruleId"] == "ACME-001" for f in sc["data"]["findings"]))

        self.assertTrue(self.client.delete("/plugins/acme-rules").json()["success"])

        # Advanced docs: API_SPEC.md, DIAGRAMS.md, MIGRATION_GUIDE.md (preview-only)
        with open(os.path.join(self.test_dir, "api.py"), "w", encoding="utf-8") as f:
            f.write('from fastapi import FastAPI\napp = FastAPI()\n@app.get("/items")\ndef items():\n    return []\n')
        self.client.post("/workspace/index")

        for doc_target, expected_snippet in (
            ("API_SPEC.md", "/items"),
            ("DIAGRAMS.md", "flowchart LR"),
            ("MIGRATION_GUIDE.md", "Upgrade Checklist"),
        ):
            d_res = self.client.post("/docs/generate", json={"target": doc_target}).json()
            self.assertTrue(d_res["success"])
            self.assertIn(expected_snippet, d_res["data"]["proposed_content"])
            self.assertFalse(os.path.exists(os.path.join(self.test_dir, doc_target)))

        # Empty-repo project generation (preview-only)
        empty_dir = tempfile.mkdtemp(prefix="intellego_empty_repo_")
        try:
            self.client.post("/workspace/open", json={"path": empty_dir})
            gen = self.client.post(
                "/project/generate",
                json={"template": "python-fastapi", "projectName": " BillingAPI "},
            ).json()
            self.assertTrue(gen["success"])
            self.assertTrue(gen["data"]["isEmptyRepo"])
            self.assertGreaterEqual(gen["data"]["fileCount"], 5)
            self.assertFalse(os.path.exists(os.path.join(empty_dir, "src", "app.py")))
        finally:
            self.client.post("/workspace/close")
            shutil.rmtree(empty_dir, ignore_errors=True)

    def test_44_v3_multi_provider_llm_adapters_and_secret_safety(self):
        prov_res = self.client.get("/providers").json()
        self.assertTrue(prov_res["success"])
        prov_ids = {p["id"] for p in prov_res["data"]["providers"]}
        self.assertEqual(prov_ids, {"nemotron", "openai", "anthropic", "google", "ollama"})

        bad_cfg = self.client.post("/config", json={"provider": "unknown-llm"})
        self.assertEqual(bad_cfg.status_code, 400)
        self.assertEqual(bad_cfg.json()["error"]["code"], "INVALID_PROVIDER")

        # Configure Anthropic key and verify it NEVER leaks in GET /config or GET /providers
        fake_ant_key = "sk-ant-secret-provider-test-999999"
        cfg_ant = self.client.post(
            "/config",
            json={"provider": "anthropic", "apiKey": fake_ant_key},
        ).json()
        self.assertTrue(cfg_ant["success"])
        self.assertEqual(cfg_ant["data"]["provider"], "anthropic")
        self.assertTrue(cfg_ant["data"]["hasApiKey"])
        self.assertNotIn(fake_ant_key, json.dumps(self.client.get("/config").json()))
        self.assertNotIn(fake_ant_key, json.dumps(self.client.get("/providers").json()))

        # Test OpenAI, Anthropic, Google, and Ollama wire formats via mocked AsyncClient
        captured_calls = []

        class _FakeJsonResp:
            def __init__(self, status_code: int, payload: dict):
                self.status_code = status_code
                self._payload = payload
                self.text = json.dumps(payload)

            def json(self):
                return self._payload

        class _FakeProviderClient:
            def __init__(self, *args, **kwargs):
                pass

            async def __aenter__(self):
                return self

            async def __aexit__(self, exc_type, exc, tb):
                return False

            async def post(self, url, headers=None, json=None):
                captured_calls.append({"url": url, "headers": dict(headers or {}), "json": dict(json or {})})
                if "anthropic" in url:
                    return _FakeJsonResp(200, {"content": [{"type": "text", "text": "Anthropic OK"}]})
                if "generativelanguage" in url:
                    return _FakeJsonResp(200, {"candidates": [{"content": {"parts": [{"text": "Gemini OK"}]}}]})
                return _FakeJsonResp(200, {"choices": [{"message": {"content": "OpenAI/Ollama OK"}}]})

        msgs = [
            {"role": "system", "content": "System rule"},
            {"role": "user", "content": "Ping"},
        ]
        with patch("agent.httpx.AsyncClient", _FakeProviderClient):
            # Anthropic
            out_ant = asyncio.run(agent._call_active_llm_chat(msgs))
            self.assertEqual(out_ant, "Anthropic OK")
            self.assertEqual(captured_calls[-1]["headers"]["x-api-key"], fake_ant_key)
            self.assertEqual(captured_calls[-1]["json"]["system"], "System rule")

            # Google Gemini (key must be in x-goog-api-key header, NEVER in URL)
            self.client.post("/config", json={"provider": "google", "apiKey": "AIzaSyFakeGoogleKey1234567890"})
            out_goog = asyncio.run(agent._call_active_llm_chat(msgs))
            self.assertEqual(out_goog, "Gemini OK")
            self.assertNotIn("AIzaSy", captured_calls[-1]["url"])
            self.assertEqual(captured_calls[-1]["headers"]["x-goog-api-key"], "AIzaSyFakeGoogleKey1234567890")

            # Ollama (keyless loopback)
            self.client.post("/config", json={"provider": "ollama"})
            out_oll = asyncio.run(agent._call_active_llm_chat(msgs))
            self.assertEqual(out_oll, "OpenAI/Ollama OK")
            self.assertIn("127.0.0.1:11434", captured_calls[-1]["url"])

    def test_45_v3_team_memory_sync_integrity_conflicts_and_ssrf(self):
        self.client.post("/workspace/open", json={"path": self.test_dir})
        self.client.post("/memory", json={"key": "arch_style", "category": "architecture", "value": "hexagonal"})

        exp = self.client.get("/memory/sync/export?signingSecret=team-hmac-secret").json()
        self.assertTrue(exp["success"])
        bundle = exp["data"]
        self.assertEqual(bundle["itemCount"], 1)
        self.assertIn("hmacSha256", bundle)

        # Unapproved import rejected
        unapp = self.client.post("/memory/sync/import", json={"bundle": bundle, "approved": False})
        self.assertEqual(unapp.status_code, 400)
        self.assertEqual(unapp.json()["error"]["code"], "APPROVAL_REQUIRED")

        # Tampered bundle rejected
        tampered = json.loads(json.dumps(bundle))
        tampered["items"][0]["value"] = "corrupted"
        bad_imp = self.client.post(
            "/memory/sync/import",
            json={"bundle": tampered, "signingSecret": "team-hmac-secret", "approved": True},
        )
        self.assertEqual(bad_imp.status_code, 400)
        self.assertEqual(bad_imp.json()["error"]["code"], "SYNC_INTEGRITY_ERROR")

        # Valid signed import into second workspace
        second_ws = tempfile.mkdtemp(prefix="intellego_sync_ws2_")
        try:
            self.client.post("/workspace/open", json={"path": second_ws})
            ok_imp = self.client.post(
                "/memory/sync/import",
                json={"bundle": bundle, "signingSecret": "team-hmac-secret", "approved": True},
            ).json()
            self.assertTrue(ok_imp["success"])
            self.assertEqual(ok_imp["data"]["importedCount"], 1)
            mem_items = self.client.get("/memory").json()["data"]["items"]
            self.assertEqual(mem_items[0]["value"], "hexagonal")

            # SSRF guard blocks metadata IP, private LAN IP, non-HTTPS remote URL, and file://
            for unsafe_url in (
                "http://169.254.169.254/latest/meta-data/",
                "https://192.168.1.50/sync",
                "http://example.com/insecure",
                "file:///etc/passwd",
            ):
                ssrf = self.client.post(
                    "/memory/sync/push",
                    json={"endpointUrl": unsafe_url, "approved": True},
                )
                self.assertEqual(ssrf.status_code, 400, f"Expected 400 SSRF block for {unsafe_url}")
                self.assertEqual(ssrf.json()["error"]["code"], "UNSAFE_SYNC_URL")
        finally:
            self.client.post("/workspace/close")
            shutil.rmtree(second_ws, ignore_errors=True)

    def test_46_v3_enterprise_governance_rbac_sso_jwt_and_audit_chain(self):
        self.client.post("/workspace/open", json={"path": self.test_dir})
        sso_secret = "enterprise-oidc-hs256-secret-key"
        now_ts = int(time.time())

        # 1. Reject alg=none attack & expired token
        none_tok = _make_hs256_jwt({"alg": "none", "typ": "JWT"}, {"sub": "attacker", "role": "admin"}, sso_secret)
        r_none = self.client.post("/governance/sso/verify", json={"token": none_tok, "secret": sso_secret})
        self.assertEqual(r_none.status_code, 401)

        exp_tok = _make_hs256_jwt(
            {"alg": "HS256", "typ": "JWT"},
            {"sub": "bob@corp", "role": "admin", "exp": now_ts - 60},
            sso_secret,
        )
        r_exp = self.client.post("/governance/sso/verify", json={"token": exp_tok, "secret": sso_secret})
        self.assertEqual(r_exp.status_code, 401)

        # 2. Activate viewer seat via valid SSO JWT -> blocks apply, commit, test run, and policy escalation
        viewer_tok = _make_hs256_jwt(
            {"alg": "HS256", "typ": "JWT"},
            {"sub": "auditor@corp", "role": "viewer", "iss": "https://sso.corp", "exp": now_ts + 600},
            sso_secret,
        )
        r_view = self.client.post(
            "/governance/sso/verify",
            json={"token": viewer_tok, "secret": sso_secret, "expectedIssuer": "https://sso.corp"},
        )
        self.assertEqual(r_view.status_code, 200)
        self.assertEqual(r_view.json()["data"]["role"], "viewer")

        prev = self.client.post(
            "/edit/preview",
            json={"filePath": "calc.py", "proposedContent": "# viewer preview", "operation": "modify"},
        ).json()
        self.assertTrue(prev["success"])  # Preview allowed for viewer
        apply_denied = self.client.post("/edit/apply", json={"previewId": prev["data"]["id"]})
        self.assertEqual(apply_denied.status_code, 403)
        self.assertEqual(apply_denied.json()["error"]["code"], "GOVERNANCE_ROLE_DENIED")

        escalate_denied = self.client.post("/governance/policy", json={"activeRole": "admin"})
        self.assertEqual(escalate_denied.status_code, 403)

        # 3. Re-authenticate as admin via SSO, configure protectedGlobs, switch to developer
        admin_tok = _make_hs256_jwt(
            {"alg": "HS256", "typ": "JWT"},
            {"sub": "lead@corp", "role": "admin", "exp": now_ts + 600},
            sso_secret,
        )
        self.assertEqual(
            self.client.post("/governance/sso/verify", json={"token": admin_tok, "secret": sso_secret}).status_code,
            200,
        )
        pol_res = self.client.post(
            "/governance/policy",
            json={
                "activeRole": "developer",
                "activeActor": "dev@corp",
                "protectedGlobs": ["*.lock"],
                "ssoIssuer": "https://sso.corp",
            },
        )
        self.assertEqual(pol_res.status_code, 200)

        # Policy-pinned ssoIssuer cannot be bypassed by caller supplying forged expectedIssuer
        forged_iss_tok = _make_hs256_jwt(
            {"alg": "HS256", "typ": "JWT"},
            {"sub": "mallory@evil", "role": "admin", "iss": "https://evil.idp", "exp": now_ts + 600},
            sso_secret,
        )
        r_forged = self.client.post(
            "/governance/sso/verify",
            json={"token": forged_iss_tok, "secret": sso_secret, "expectedIssuer": "https://evil.idp"},
        )
        self.assertEqual(r_forged.status_code, 401)

        lock_prev = self.client.post(
            "/edit/preview",
            json={"filePath": "deps.lock", "proposedContent": "locked", "operation": "create"},
        ).json()
        lock_apply = self.client.post("/edit/apply", json={"previewId": lock_prev["data"]["id"]})
        self.assertEqual(lock_apply.status_code, 403)
        self.assertEqual(lock_apply.json()["error"]["code"], "GOVERNANCE_PROTECTED_PATH")

        # 4. Verify SHA-256 hash-chained audit trail & tamper detection
        audit = self.client.get("/governance/audit").json()
        self.assertTrue(audit["success"])
        self.assertTrue(audit["data"]["chainValid"])
        self.assertGreaterEqual(audit["data"]["total"], 3)

        db_path = os.path.join(self.test_dir, ".intellego", "workspace.db")
        conn = db.get_connection(db_path)
        try:
            conn.execute("UPDATE audit_logs SET detail = 'TAMPERED' WHERE seq = 1")
            conn.commit()
        finally:
            conn.close()
        tampered_audit = self.client.get("/governance/audit").json()
        self.assertFalse(tampered_audit["data"]["chainValid"])

    def test_47_v3_analytics_cicd_integrations_ide_bridge_and_live_collab(self):
        # Introduce a 2-file cycle (cycle_a.py <-> cycle_b.py) to test cycle detection in analytics
        with open(os.path.join(self.test_dir, "cycle_a.py"), "w", encoding="utf-8") as f:
            f.write("from cycle_b import fn_b\ndef fn_a():\n    return fn_b()\n")
        with open(os.path.join(self.test_dir, "cycle_b.py"), "w", encoding="utf-8") as f:
            f.write("from cycle_a import fn_a\ndef fn_b():\n    return fn_a()\n")

        self.client.post("/workspace/open", json={"path": self.test_dir})
        self.client.post("/workspace/index")

        an = self.client.get("/analytics/dashboard").json()
        self.assertTrue(an["success"])
        self.assertGreaterEqual(an["data"]["totals"]["files"], 4)
        self.assertGreaterEqual(an["data"]["totals"]["circularDependencyCount"], 1)

        # CI/CD GitHub Actions workflow preview (never writes directly to disk)
        cicd = self.client.post("/cicd/workflow/preview").json()
        self.assertTrue(cicd["success"])
        self.assertEqual(cicd["data"]["workflowPath"], ".github/workflows/intellego-ci.yml")
        self.assertFalse(os.path.exists(os.path.join(self.test_dir, ".github", "workflows", "intellego-ci.yml")))

        # Integration payloads for Jira, Linear, Slack, GitHub
        for provider in ("jira", "linear", "slack", "github"):
            pl = self.client.post(
                "/integrations/payload",
                json={"provider": provider, "title": "Audit", "summary": "Clean", "includeSecurityFindings": True},
            ).json()
            self.assertTrue(pl["success"], f"Failed payload build for {provider}")

        # IDE Loopback Bridge & Companion artifacts on disk
        ide_meta = self.client.get("/ide/companions").json()
        self.assertTrue(ide_meta["success"])
        self.assertTrue(ide_meta["data"]["loopbackOnly"])
        repo_root = os.path.dirname(ENGINE_DIR)
        for rel_artifact in (
            "extensions/vscode/package.json",
            "extensions/vscode/extension.js",
            "extensions/neovim/intellego.lua",
            "extensions/jetbrains/META-INF/plugin.xml",
        ):
            self.assertTrue(os.path.isfile(os.path.join(repo_root, rel_artifact)), f"Missing {rel_artifact}")

        ide_ctx = self.client.post(
            "/ide/context",
            json={"filePath": "calc.py", "symbolName": "multiply", "line": 5},
        ).json()
        self.assertTrue(ide_ctx["success"])
        self.assertEqual(ide_ctx["data"]["focusedSymbol"]["name"], "multiply")
        caller_names = {c["name"] for c in ide_ctx["data"]["callers"]}
        self.assertIn("compute_total", caller_names)

        # Live Collaboration WebSocket presence + SQLite review annotations
        with self.client.websocket_connect("/collab/room") as ws_collab:
            ws_collab.send_json({"displayName": "Alice", "role": "maintainer"})
            joined_frame = ws_collab.receive_json()
            self.assertEqual(joined_frame["type"], "presence")
            self.assertEqual(joined_frame["event"], "joined")

            ws_collab.send_json({"type": "cursor", "activeFile": "calc.py", "cursorLine": 3})
            cursor_frame = ws_collab.receive_json()
            self.assertEqual(cursor_frame["type"], "cursor")
            self.assertEqual(cursor_frame["peer"]["cursorLine"], 3)

            ann_res = self.client.post(
                "/collab/annotations",
                json={"author": "Alice", "targetPath": "calc.py", "line": 3, "content": "LGTM!"},
            ).json()
            self.assertTrue(ann_res["success"])
            ann_broadcast = ws_collab.receive_json()
            self.assertEqual(ann_broadcast["type"], "annotation_added")

            res_ok = self.client.post(
                "/collab/annotations/resolve",
                json={"annotationId": ann_res["data"]["id"], "resolved": True},
            ).json()
            self.assertTrue(res_ok["success"])

            # Path traversal outside workspace must return 403 PATH_TRAVERSAL_DENIED
            trav_ann = self.client.post(
                "/collab/annotations",
                json={"author": "Alice", "targetPath": "../outside.py", "line": 1, "content": "bad"},
            )
            self.assertEqual(trav_ann.status_code, 403)
            self.assertEqual(trav_ann.json()["error"]["code"], "PATH_TRAVERSAL_DENIED")

        st = self.client.get("/collab/state?targetPath=calc.py").json()
        self.assertTrue(st["success"])
        self.assertEqual(st["data"]["peers"], [])  # Peer left cleanly on WS close
        self.assertEqual(len(st["data"]["annotations"]), 1)
        self.assertTrue(st["data"]["annotations"][0]["resolved"])


if __name__ == "__main__":
    unittest.main()
