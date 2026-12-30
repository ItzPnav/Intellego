import base64
import concurrent.futures
import hashlib
import hmac
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from datetime import datetime, timedelta, timezone

from starlette.testclient import TestClient

ENGINE_DIR = os.path.dirname(os.path.abspath(__file__))
if ENGINE_DIR not in sys.path:
    sys.path.insert(0, ENGINE_DIR)

import agent
import context_engine
import database as db
import main
import tool_runtime
import v2_v3


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _make_jwt(header: dict, payload: dict, secret: str) -> str:
    h_seg = _b64url_encode(json.dumps(header, separators=(",", ":")).encode("utf-8"))
    p_seg = _b64url_encode(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    signing_input = f"{h_seg}.{p_seg}".encode("ascii")
    sig = hmac.new(secret.encode("utf-8"), signing_input, hashlib.sha256).digest()
    return f"{h_seg}.{p_seg}.{_b64url_encode(sig)}"


ADVERSARIAL_PATHS = [
    "../outside_secret.txt",
    "..\\outside_secret.txt",
    "%2e%2e/outside_secret.txt",
    "%2e%2e%2foutside_secret.txt",
    "\\\\server\\share\\secret.txt",
    "D:\\outside\\secret.txt",
    "calc.py\x00.txt",
    "calc.py%00.txt",
]

SSRF_URLS = [
    "http://169.254.169.254/latest/meta-data/",
    "http://0.0.0.0:8000/health",
    "file:///etc/passwd",
    "ftp://evil.example.com/payload",
    "gopher://127.0.0.1:6379/_INFO",
    "http://example.com/insecure",
    "https://192.168.1.50/hook",
]


class IntellegoSecurityAndChaosTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._prev_mock = os.environ.get("INTELLEGO_MOCK_LLM")
        os.environ["INTELLEGO_MOCK_LLM"] = "1"
        cls._orig_provider = agent.ACTIVE_PROVIDER
        cls._orig_model = agent.MODEL_NAME
        cls._orig_api_url = agent.API_URL
        cls._orig_api_key = agent.NEMOTRON_API_KEY
        cls.client = TestClient(main.app, raise_server_exceptions=False)

    @classmethod
    def tearDownClass(cls):
        if cls._prev_mock is None:
            os.environ.pop("INTELLEGO_MOCK_LLM", None)
        else:
            os.environ["INTELLEGO_MOCK_LLM"] = cls._prev_mock
        agent.ACTIVE_PROVIDER = cls._orig_provider
        agent.MODEL_NAME = cls._orig_model
        agent.API_URL = cls._orig_api_url
        agent.NEMOTRON_API_KEY = cls._orig_api_key

    def setUp(self):
        self.test_dir = tempfile.mkdtemp(prefix="intellego_sec_chaos_")
        self.calc_path = os.path.join(self.test_dir, "calc.py")
        with open(self.calc_path, "w", encoding="utf-8") as f:
            f.write("def add(a, b):\n    return a + b\n\ndef mul(a, b):\n    return a * b\n")
        subprocess.run(["git", "init", "-b", "main"], cwd=self.test_dir, capture_output=True, check=True)
        subprocess.run(["git", "config", "user.name", "Sec Test"], cwd=self.test_dir, capture_output=True, check=True)
        subprocess.run(["git", "config", "user.email", "sec@intellego.local"], cwd=self.test_dir, capture_output=True, check=True)
        subprocess.run(["git", "add", "."], cwd=self.test_dir, capture_output=True, check=True)
        subprocess.run(["git", "commit", "-m", "init"], cwd=self.test_dir, capture_output=True, check=True)

        open_res = self.client.post("/workspace/open", json={"path": self.test_dir}).json()
        self.assertTrue(open_res["success"])
        self.ws_id = open_res["data"]["id"]
        self.db_path = os.path.join(self.test_dir, ".intellego", "workspace.db")
        idx_res = self.client.post("/workspace/index").json()
        self.assertTrue(idx_res["success"])

    def tearDown(self):
        self.client.post("/workspace/close")
        agent.ACTIVE_PROVIDER = self._orig_provider
        agent.MODEL_NAME = self._orig_model
        agent.API_URL = self._orig_api_url
        agent.NEMOTRON_API_KEY = self._orig_api_key
        tool_runtime.clear_previews()
        context_engine.clear_cache()
        shutil.rmtree(self.test_dir, ignore_errors=True)

    # ------------------------------------------------------------------
    # 1. Adversarial Path Traversal & Encoding Fuzzing
    # ------------------------------------------------------------------

    def test_01_edit_preview_blocks_all_adversarial_paths(self):
        for bad in ADVERSARIAL_PATHS:
            resp = self.client.post(
                "/edit/preview",
                json={"filePath": bad, "proposedContent": "pwn", "operation": "create"},
            )
            body = resp.json()
            self.assertFalse(body["success"], f"edit/preview allowed {bad!r}")
            self.assertEqual(body["error"]["code"], "PREVIEW_ERROR")

    def test_02_edit_apply_rejects_traversal_and_forged_preview_ids(self):
        for forged_id in ("", "   ", "../evil", "00000000-0000-0000-0000-000000000000", "calc.py\x00id"):
            resp = self.client.post("/edit/apply", json={"previewId": forged_id})
            self.assertFalse(resp.json()["success"], f"edit/apply accepted {forged_id!r}")

    def test_03_git_blame_blocks_all_adversarial_paths(self):
        for bad in ADVERSARIAL_PATHS:
            resp = self.client.get("/git/blame", params={"path": bad})
            self.assertIn(resp.status_code, (400, 403), f"git/blame status={resp.status_code} for {bad!r}")
            self.assertFalse(resp.json()["success"])

    def test_04_git_diff_never_leaks_outside_or_intellego(self):
        with open(os.path.join(self.test_dir, ".intellego", "secret.tmp"), "w", encoding="utf-8") as f:
            f.write("internal-db-secret")
        resp = self.client.get("/git/diff")
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertTrue(body["success"])
        self.assertNotIn("internal-db-secret", body["data"]["diff"])
        self.assertNotIn(".intellego", " ".join(body["data"]["files"]))

    def test_05_tool_search_blocks_adversarial_subpaths(self):
        for bad in ADVERSARIAL_PATHS:
            resp = self.client.post("/tool/search", json={"query": "def", "subpath": bad})
            self.assertFalse(resp.json()["success"], f"tool/search allowed subpath {bad!r}")

    def test_06_collab_annotations_blocks_adversarial_paths(self):
        for bad in ADVERSARIAL_PATHS:
            resp = self.client.post(
                "/collab/annotations",
                json={"author": "Mallory", "targetPath": bad, "line": 1, "content": "xss"},
            )
            self.assertEqual(resp.status_code, 403, f"collab/annotations status={resp.status_code} for {bad!r}")
            self.assertFalse(resp.json()["success"])

    def test_07_refactor_preview_blocks_adversarial_paths(self):
        for bad in ADVERSARIAL_PATHS:
            resp = self.client.post(
                "/refactor/preview",
                json={
                    "operation": "move_symbol",
                    "sourceFile": bad,
                    "targetFile": "calc.py",
                    "symbolName": "add",
                },
            )
            self.assertIn(resp.status_code, (400, 403), f"refactor/preview status={resp.status_code} for {bad!r}")
            self.assertFalse(resp.json()["success"])

    def test_08_testing_generate_blocks_adversarial_paths(self):
        for bad in ADVERSARIAL_PATHS:
            resp = self.client.post("/testing/generate", json={"targetFile": bad})
            self.assertIn(resp.status_code, (400, 403, 404), f"testing/generate status={resp.status_code} for {bad!r}")
            self.assertFalse(resp.json()["success"])

    def test_09_project_generate_rejects_unknown_or_traversal_templates(self):
        for bad in ("../evil", "python-fastapi/../../x", "shell-drop", "calc.py\x00.txt"):
            resp = self.client.post("/project/generate", json={"template": bad})
            self.assertEqual(resp.status_code, 400, f"project/generate accepted {bad!r}")
            self.assertFalse(resp.json()["success"])
        # Empty string safely falls back to preview-only default without writing to disk
        empty_resp = self.client.post("/project/generate", json={"template": ""})
        self.assertEqual(empty_resp.status_code, 200)
        self.assertTrue(empty_resp.json()["success"])
        self.assertGreater(empty_resp.json()["data"]["fileCount"], 0)

    def test_10_docs_generate_rejects_traversal_and_unknown_targets(self):
        for bad in ("../README.md", "..\\ARCHITECTURE.md", "API_SPEC.md\x00.txt", "evil.md", "/etc/passwd"):
            resp = self.client.post("/docs/generate", json={"target": bad})
            self.assertEqual(resp.status_code, 400, f"docs/generate accepted {bad!r}")
            self.assertEqual(resp.json()["error"]["code"], "INVALID_DOC_TARGET")

    # ------------------------------------------------------------------
    # 2. SSRF & Scheme / Host Blocklist
    # ------------------------------------------------------------------

    def test_11_integrations_dispatch_blocks_ssrf_urls(self):
        for bad_url in SSRF_URLS:
            resp = self.client.post(
                "/integrations/dispatch",
                json={
                    "provider": "slack",
                    "webhookUrl": bad_url,
                    "title": "Test",
                    "summary": "SSRF probe",
                    "approved": True,
                },
            )
            self.assertEqual(resp.status_code, 400, f"integrations/dispatch allowed {bad_url}")
            self.assertEqual(resp.json()["error"]["code"], "WEBHOOK_DISPATCH_REJECTED")

    def test_12_memory_sync_push_and_pull_block_ssrf_urls(self):
        for endpoint in ("/memory/sync/push", "/memory/sync/pull"):
            for bad_url in SSRF_URLS:
                resp = self.client.post(endpoint, json={"endpointUrl": bad_url, "approved": True})
                self.assertEqual(resp.status_code, 400, f"{endpoint} allowed {bad_url}")
                self.assertEqual(resp.json()["error"]["code"], "UNSAFE_SYNC_URL")

    def test_13_config_rejects_ssrf_provider_api_base(self):
        orig_url = agent.API_URL
        for bad_url in SSRF_URLS:
            resp = self.client.post("/config", json={"provider": "ollama", "apiBase": bad_url})
            self.assertEqual(resp.status_code, 400, f"/config allowed apiBase={bad_url}")
            self.assertEqual(resp.json()["error"]["code"], "UNSAFE_PROVIDER_URL")
            self.assertEqual(agent.API_URL, orig_url)

    def test_14_config_allows_valid_loopback_ollama_url(self):
        resp = self.client.post(
            "/config",
            json={"provider": "ollama", "apiBase": "http://127.0.0.1:11434/v1/chat/completions"},
        )
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(resp.json()["success"])

    # ------------------------------------------------------------------
    # 3. 16-Thread SQLite WAL Concurrency & Context Fallback Stress
    # ------------------------------------------------------------------

    def test_15_16_thread_sqlite_wal_concurrency_and_hash_chain_integrity(self):
        errors = []
        stop_err_lock = threading.Lock()
        barrier = threading.Barrier(16)

        def record_err(label, exc):
            with stop_err_lock:
                errors.append(f"{label}: {type(exc).__name__}: {exc}")

        def worker(idx: int):
            try:
                barrier.wait(timeout=5.0)
                conn = db.get_connection(self.db_path)
                try:
                    kind = idx % 4
                    if kind == 0:
                        for _ in range(6):
                            syms = db.get_symbols(conn, self.ws_id)
                            assert len(syms) >= 2
                    elif kind == 1:
                        sid = f"chaos-sess-{idx}"
                        db.create_session(conn, sid, self.ws_id, datetime.now(timezone.utc).isoformat())
                        for j in range(5):
                            db.save_message(
                                conn,
                                f"m-{idx}-{j}",
                                sid,
                                "user" if j % 2 == 0 else "assistant",
                                f"msg {j}",
                                datetime.now(timezone.utc).isoformat(),
                            )
                    elif kind == 2:
                        for j in range(5):
                            db.save_graph_layout(
                                conn,
                                self.ws_id,
                                [{"id": "file::calc.py", "x": float(idx * 10 + j), "y": float(j)}],
                            )
                    else:
                        for j in range(5):
                            db.append_audit_log(
                                conn,
                                self.ws_id,
                                "chaos_op",
                                f"target-{idx}-{j}",
                                f"iter={j}",
                            )
                finally:
                    conn.close()
            except Exception as exc:
                record_err(f"worker-{idx}", exc)

        with concurrent.futures.ThreadPoolExecutor(max_workers=16) as pool:
            futs = [pool.submit(worker, i) for i in range(16)]
            for fut in futs:
                fut.result(timeout=30.0)

        self.assertEqual(errors, [], f"Concurrency errors: {errors}")

        conn = db.get_connection(self.db_path)
        try:
            audit = db.get_audit_logs(conn, self.ws_id, limit=200)
            self.assertTrue(audit["chainValid"], "SHA-256 audit hash chain broke under 16-thread stress!")
            self.assertGreaterEqual(audit["total"], 20)
        finally:
            conn.close()

    def test_16_context_engine_serves_last_known_good_during_reindexing(self):
        good = context_engine.assemble_context(
            workspace_id=self.ws_id,
            db_path=self.db_path,
            root_path=self.test_dir,
            user_query="where is add used",
            workspace_state="READY",
        )
        self.assertGreater(len(good.get("matched_symbols", [])), 0)

        fallback = context_engine.assemble_context(
            workspace_id=self.ws_id,
            db_path=self.db_path,
            root_path=self.test_dir,
            user_query="where is add used",
            workspace_state="RE-INDEXING",
        )
        self.assertTrue(fallback.get("is_stale_fallback") or len(fallback.get("matched_symbols", [])) > 0)

    def test_17_wal_audit_chain_detects_single_bit_tamper(self):
        conn = db.get_connection(self.db_path)
        try:
            db.append_audit_log(conn, self.ws_id, "step_1", "a.py", "clean")
            db.append_audit_log(conn, self.ws_id, "step_2", "b.py", "clean")
            self.assertTrue(db.get_audit_logs(conn, self.ws_id)["chainValid"])
            conn.execute("UPDATE audit_logs SET detail = 'altered' WHERE action = 'step_1'")
            conn.commit()
            self.assertFalse(db.get_audit_logs(conn, self.ws_id)["chainValid"])
        finally:
            conn.close()

    # ------------------------------------------------------------------
    # 4. Preview Gate, Signed Memory Bundle, SSO JWT & RBAC Matrix
    # ------------------------------------------------------------------

    def test_18_preview_gate_rejects_expired_and_double_apply_replay(self):
        prev = self.client.post(
            "/edit/preview",
            json={"filePath": "note.txt", "proposedContent": "v1\n", "operation": "create"},
        ).json()
        pid = prev["data"]["id"]

        # Expire preview artificially
        tool_runtime.pending_previews[pid]["expires_at"] = datetime.now(timezone.utc) - timedelta(seconds=10)
        exp_res = self.client.post("/edit/apply", json={"previewId": pid}).json()
        self.assertFalse(exp_res["success"])
        self.assertEqual(exp_res["error"]["code"], "PREVIEW_EXPIRED")

        # Valid preview applies once, second apply (replay) rejected
        prev2 = self.client.post(
            "/edit/preview",
            json={"filePath": "note.txt", "proposedContent": "v2\n", "operation": "create"},
        ).json()
        pid2 = prev2["data"]["id"]
        first = self.client.post("/edit/apply", json={"previewId": pid2}).json()
        self.assertTrue(first["success"])
        replay = self.client.post("/edit/apply", json={"previewId": pid2}).json()
        self.assertFalse(replay["success"])
        self.assertIn(replay["error"]["code"], ("PREVIEW_EXPIRED", "APPLY_REJECTED"))

    def test_19_preview_tampered_target_path_never_overwrites_disk_on_reject(self):
        bad = self.client.post(
            "/edit/preview",
            json={"filePath": "../escape.txt", "proposedContent": "nope", "operation": "create"},
        ).json()
        self.assertFalse(bad["success"])
        self.assertFalse(os.path.exists(os.path.join(os.path.dirname(self.test_dir), "escape.txt")))

    def test_20_signed_memory_bundle_rejects_tamper_and_wrong_secret(self):
        self.client.post("/memory", json={"key": "arch", "category": "design", "value": "clean"})
        bundle = self.client.get("/memory/sync/export", params={"signingSecret": "sec-A"}).json()["data"]

        # Wrong secret rejected
        wrong = self.client.post(
            "/memory/sync/import",
            json={"bundle": bundle, "signingSecret": "sec-B", "approved": True},
        )
        self.assertEqual(wrong.status_code, 400)
        self.assertEqual(wrong.json()["error"]["code"], "SYNC_INTEGRITY_ERROR")

        # Tampered sha/items rejected
        tampered = json.loads(json.dumps(bundle))
        tampered["items"][0]["value"] = "evil"
        bad = self.client.post(
            "/memory/sync/import",
            json={"bundle": tampered, "signingSecret": "sec-A", "approved": True},
        )
        self.assertEqual(bad.status_code, 400)
        self.assertEqual(bad.json()["error"]["code"], "SYNC_INTEGRITY_ERROR")

    def test_21_sso_jwt_rejects_alg_none_expired_forged_and_wrong_secret(self):
        secret = "valid-sso-secret-123"
        now = int(time.time())
        bad_tokens = [
            _make_jwt({"alg": "none", "typ": "JWT"}, {"sub": "a", "role": "admin"}, secret),
            _make_jwt({"alg": "HS256", "typ": "JWT"}, {"sub": "a", "role": "admin", "exp": now - 10}, secret),
            _make_jwt({"alg": "HS256", "typ": "JWT"}, {"sub": "a", "role": "admin", "exp": now + 300}, "wrong-secret"),
            "not.a.jwt",
            "a.b",
        ]
        for tok in bad_tokens:
            r = self.client.post("/governance/sso/verify", json={"token": tok, "secret": secret})
            self.assertEqual(r.status_code, 401, f"SSO accepted invalid token: {tok[:24]}")
            self.assertEqual(r.json()["error"]["code"], "SSO_VERIFICATION_FAILED")

    def test_22_rbac_full_role_matrix(self):
        sso_secret = "rbac-matrix-secret"
        now = int(time.time())

        def switch_role(role: str):
            tok = _make_jwt(
                {"alg": "HS256", "typ": "JWT"},
                {"sub": f"{role}@corp", "role": role, "exp": now + 600},
                sso_secret,
            )
            r = self.client.post("/governance/sso/verify", json={"token": tok, "secret": sso_secret})
            self.assertEqual(r.status_code, 200)

        # Viewer: cannot apply, commit, register plugin, manage policy, or sync memory
        switch_role("viewer")
        prev = self.client.post(
            "/edit/preview",
            json={"filePath": "v.txt", "proposedContent": "x", "operation": "create"},
        ).json()
        self.assertTrue(prev["success"])
        self.assertEqual(self.client.post("/edit/apply", json={"previewId": prev["data"]["id"]}).status_code, 403)
        self.assertEqual(self.client.post("/git/commit", json={"message": "nope"}).status_code, 403)
        self.assertEqual(self.client.post("/governance/policy", json={"activeRole": "admin"}).status_code, 403)
        self.assertEqual(
            self.client.post(
                "/plugins/register",
                json={"manifest": {"id": "p.one", "name": "One", "version": "1.0.0"}},
            ).status_code,
            403,
        )

        # Developer: cannot escalate policy to admin, cannot manage plugins
        switch_role("developer")
        self.assertEqual(self.client.post("/governance/policy", json={"activeRole": "admin"}).status_code, 403)
        self.assertEqual(
            self.client.post(
                "/plugins/register",
                json={"manifest": {"id": "p.dev", "name": "Dev", "version": "1.0.0"}},
            ).status_code,
            403,
        )

        # Maintainer: cannot escalate policy to admin, CAN register plugin
        switch_role("maintainer")
        self.assertEqual(self.client.post("/governance/policy", json={"activeRole": "admin"}).status_code, 403)
        plug_ok = self.client.post(
            "/plugins/register",
            json={"manifest": {"id": "p.maint", "name": "Maint", "version": "1.0.0"}},
        )
        self.assertEqual(plug_ok.status_code, 200)

        # Admin: CAN update policy
        switch_role("admin")
        pol_ok = self.client.post(
            "/governance/policy",
            json={"activeRole": "admin", "activeActor": "root@corp", "protectedGlobs": []},
        )
        self.assertEqual(pol_ok.status_code, 200)

    # ------------------------------------------------------------------
    # 5. WS /chat/stream Chaos Safety & All 7 Slash Skills
    # ------------------------------------------------------------------

    def test_23_ws_chat_stream_malformed_json_does_not_crash(self):
        with self.client.websocket_connect("/chat/stream") as ws:
            ws.send_text("{this is not valid json")
            msg = ws.receive_json()
            self.assertEqual(msg["type"], "error")
        self.assertEqual(self.client.get("/health").status_code, 200)

    def test_24_ws_chat_stream_empty_and_oversized_payload(self):
        for payload in ({"message": ""}, {"message": "x" * 200_000}):
            with self.client.websocket_connect("/chat/stream") as ws:
                ws.send_json(payload)
                frames = []
                while True:
                    try:
                        frames.append(ws.receive_json())
                    except Exception:
                        break
                self.assertTrue(len(frames) > 0)
        self.assertEqual(self.client.get("/health").status_code, 200)

    def test_25_ws_chat_stream_mid_stream_disconnect_safety(self):
        with self.client.websocket_connect("/chat/stream") as ws:
            ws.send_json({"message": "explain calc.py"})
            ws.receive_json()  # read first frame then abruptly disconnect
        self.assertEqual(self.client.get("/health").status_code, 200)

    def test_26_all_7_slash_skills_parse_and_route(self):
        required_skills = [
            "/architect",
            "/reviewer",
            "/security",
            "/tester",
            "/debugger",
            "/explain",
            "/commit",
        ]
        all_slashes = {s["slash"] for s in v2_v3.get_all_skills(root_path=self.test_dir)}
        for cmd in required_skills:
            self.assertIn(cmd, all_slashes, f"Missing slash skill {cmd}")
            parsed = v2_v3.parse_skill_invocation(f"{cmd} calc.py", root_path=self.test_dir)
            self.assertTrue(parsed["invoked"], f"{cmd} did not invoke")
            self.assertEqual(parsed["skill"]["slash"], cmd)
            self.assertGreater(len(parsed["specialists"]), 0)

    def test_27_all_7_slash_skills_stream_over_ws_mock_llm(self):
        for cmd in ("/architect", "/reviewer", "/security", "/tester", "/debugger", "/explain", "/commit"):
            with self.client.websocket_connect("/chat/stream") as ws:
                ws.send_json({"message": f"{cmd} calc.py"})
                saw_token_or_stage = False
                while True:
                    try:
                        frame = ws.receive_json()
                    except Exception:
                        break
                    if frame.get("type") == "error":
                        self.fail(f"WS error on {cmd}: {frame}")
                    if frame.get("type") in ("stage", "token"):
                        saw_token_or_stage = True
                self.assertTrue(saw_token_or_stage, f"No stage/token received for {cmd}")

    def test_28_api_response_envelope_and_spec_version_preserved(self):
        for method, path, kwargs in (
            ("get", "/health", {}),
            ("get", "/providers", {}),
            ("get", "/agents", {}),
            ("get", "/skills", {}),
            ("get", "/git/branches", {}),
            ("get", "/git/stashes", {}),
            ("get", "/analytics/dashboard", {}),
            ("get", "/governance/audit", {}),
        ):
            resp = getattr(self.client, method)(path, **kwargs)
            self.assertEqual(resp.status_code, 200, f"{method.upper()} {path} -> {resp.status_code}")
            body = resp.json()
            self.assertIn("success", body)
            self.assertIn("message", body)
            self.assertEqual(body.get("specVersion"), db.SPEC_VERSION)


if __name__ == "__main__":
    unittest.main()
