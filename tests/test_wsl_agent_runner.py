"""Linux-only local sandbox runner tests using inert commands and fixture files."""

import os
import sys
import tempfile
import time
import unittest
from pathlib import Path

from src.aethel.agent_events import AgentEvents


@unittest.skipUnless(sys.platform.startswith("linux"), "Linux runner")
class WslRunnerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        root = Path(__file__).resolve().parents[1]
        sys.path.insert(0, str(root / "integrations" / "hermit"))
        cls.addClassCleanup(sys.path.remove, str(root / "integrations" / "hermit"))

    def test_snapshot_does_not_copy_hidden_or_protected_paths(self):
        from agent_runner import copy_workspace
        from src.aethel.context import ROOT

        with tempfile.TemporaryDirectory(prefix="aethel-snapshot-test-") as temp:
            root = Path(temp)
            source, target = root / "project", root / "snapshot"
            source.mkdir()
            target.mkdir()
            for name in ("hello.py", ".env", "auth.json", "private/expected.json", "benchmarks/task.json"):
                path = source / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text("fixture text", encoding="utf-8")
            (source / "elsewhere.py").symlink_to(root / "external.py")
            (root / "external.py").write_text("outside", encoding="utf-8")
            self.assertEqual(copy_workspace(source, target, lambda: False), 1)
            self.assertEqual([path.name for path in target.iterdir()], ["hello.py"])
            with self.assertRaises(ValueError):
                copy_workspace(ROOT / "benchmarks", target, lambda: False)

    def test_opencode_binary_cache_and_greeting_scope(self):
        from unittest.mock import patch

        from opencode_runner import stage_opencode, stage_turn_workspace
        from src.aethel.context import greeting_prompt

        with tempfile.TemporaryDirectory(prefix="aethel-opencode-test-") as temp:
            root = Path(temp)
            source, work, cache = root / "project", root / "snapshot", root / "cache"
            for directory in (source, work, cache):
                directory.mkdir(mode=0o700)
            binary = root / "opencode"
            binary.write_bytes(b"fixture executable")
            with patch("opencode_runner._safe_private_cache_base", return_value=cache):
                cached, proof, status = stage_opencode(binary, cache)
                self.assertEqual(status, "staged")
                self.assertEqual(stage_opencode(binary, cache, proof), (cached, proof, "verified_hit"))
                cached.chmod(0o700)
                cached.write_bytes(b"tampered fixture")
                cached.chmod(0o500)
                self.assertEqual(stage_opencode(binary, cache, proof)[2], "staged")
                self.assertEqual(cached.read_bytes(), binary.read_bytes())
                extra_link = root / "extra-link"
                os.link(cached, extra_link)
                self.assertEqual(stage_opencode(binary, cache, proof)[2], "staged")
                self.assertNotEqual(cached.stat().st_ino, extra_link.stat().st_ino)
                binary.write_bytes(b"replacement")
                with self.assertRaisesRegex(ValueError, "changed"):
                    stage_opencode(binary, cache, proof)
                link = root / "linked-opencode"
                link.symlink_to(binary)
                with self.assertRaises(OSError):
                    stage_opencode(link, cache)

            (source / "input.txt").write_text("fixture input", encoding="utf-8")
            request = {"workspace": source, "prompt": greeting_prompt("hi")}
            self.assertEqual(stage_turn_workspace(request, work, lambda: False), (0, "empty_greeting"))
            self.assertFalse(list(work.iterdir()))
            # Consecutive conversational turns stay workspace-free even when the
            # controller carries a live native session or an explicit flag.
            request.update(workspace_free=True, native_session="ses_fixture", prompt=greeting_prompt("thanks"))
            self.assertEqual(stage_turn_workspace(request, work, lambda: False), (0, "empty_greeting"))
            self.assertFalse(list(work.iterdir()))
            request.update(prompt="Trace importer validation")
            with self.assertRaisesRegex(ValueError, "workspace-free"):
                stage_turn_workspace(request, work, lambda: False)
            request.update(prompt=greeting_prompt("hi"), native_session=None, workspace_free=False)
            request["prompt"] = greeting_prompt("hi, inspect input.txt")
            self.assertEqual(stage_turn_workspace(request, work, lambda: False), (1, "snapshot"))
            request.update(prompt=greeting_prompt("hi"), native_session="ses_fixture")
            self.assertEqual(stage_turn_workspace(request, work, lambda: False), (1, "snapshot"))
            request.update(workspace="/", native_session=None)
            with self.assertRaises(ValueError):
                stage_turn_workspace(request, work, lambda: False)

    def test_workspace_signature_rejects_same_stat_edit_and_tracks_scope(self):
        from runner_common import workspace_signature
        with tempfile.TemporaryDirectory(prefix="aethel-workspace-digest-") as temp:
            root = Path(temp)
            path = root / "fixture.py"
            path.write_text("x=1")
            original = path.stat()
            before = workspace_signature(root, lambda: False)
            path.write_text("x=2")
            os.utime(path, ns=(original.st_atime_ns, original.st_mtime_ns))
            changed = workspace_signature(root, lambda: False)
            self.assertNotEqual(before, changed)
            (root / "second.py").write_text("y=1")
            self.assertNotEqual(changed, workspace_signature(root, lambda: False))
            (root / "second.py").unlink()
            self.assertEqual(changed, workspace_signature(root, lambda: False))
            path.chmod(0o400)
            self.assertNotEqual(changed, workspace_signature(root, lambda: False))

    def test_native_supervisor_enforces_timeout(self):
        from agent_runner import supervise

        with tempfile.TemporaryDirectory() as temp:
            deadline = time.monotonic() + 0.25
            stop = Path(temp) / "cancel"
            report, outcome = supervise([sys.executable, "-c", "import time; time.sleep(30)"], os.environ,
                                        "fixture", lambda: time.monotonic() >= deadline,
                                        stop, AgentEvents("codex"))
            self.assertEqual(report["status"], "timeout")
            self.assertEqual(outcome, "timed_out")
            self.assertLess(time.monotonic() - deadline, 2)

    def test_cached_runtime_and_isolated_auth_staging(self):
        from unittest.mock import patch

        from antigravity_runner import _provision_isolated_gemini
        from opencode_runner import _provision_opencode_auth
        from runner_common import cached_runtime
        from src.aethel.context import ROOT
        from src.aethel.credential_check import NATIVE_RUNTIME

        archive = ROOT / NATIVE_RUNTIME
        if not archive.is_file():
            self.skipTest(f"native hermit archive missing: {archive}")

        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            rt1 = cached_runtime(archive, base / "fb1")
            rt2 = cached_runtime(archive, base / "fb2")
            self.assertEqual(rt1, rt2)
            self.assertTrue((rt1[0]).is_dir())

            # The owner-private stat manifest must satisfy an unchanged runtime without
            # re-reading every extracted Python file.
            with patch("runner_common._build_runtime_manifest",
                       side_effect=AssertionError("unexpected full runtime rehash")):
                rt3 = cached_runtime(archive, base / "fb3")
            self.assertEqual(rt2, rt3)

            # OpenCode free tier needs zero credentials; non-free fails closed if world-readable or missing
            cli_oc = base / "cli-oc"
            cli_oc.mkdir(mode=0o700)
            self.assertTrue(_provision_opencode_auth(base / "h-oc", cli_oc, "opencode"))
            self.assertFalse(_provision_opencode_auth(base / "h-oc", cli_oc, "nvidia"))

            # Antigravity token staging rejects 0o644 and accepts 0o600
            h_agy, cli_agy = base / "h-agy", base / "cli-agy"
            tok = h_agy / ".gemini" / "antigravity-cli" / "antigravity-oauth-token"
            tok.parent.mkdir(mode=0o700, parents=True)
            cli_agy.mkdir(mode=0o700)
            tok.write_text("dummy-fixture", encoding="utf-8")
            tok.chmod(0o644)
            self.assertFalse(_provision_isolated_gemini(h_agy, cli_agy, Path("/bin/false"), "/usr/bin"))
            tok.chmod(0o600)
            self.assertTrue(_provision_isolated_gemini(h_agy, cli_agy, Path("/bin/false"), "/usr/bin"))
            staged = cli_agy / ".gemini" / "antigravity-cli" / "antigravity-oauth-token"
            self.assertTrue(staged.is_file())
            self.assertEqual(staged.stat().st_mode & 0o777, 0o600)

    def test_adversarial_credential_and_runtime_cache_integrity(self):
        import hashlib
        import shutil
        from antigravity_runner import _provision_isolated_gemini
        from opencode_runner import OPENCODE_KEEP_ENV, READ_ONLY_PERMISSION, _provision_opencode_auth
        from runner_common import cached_runtime
        from src.aethel.context import ROOT
        from src.aethel.credential_check import NATIVE_RUNTIME

        archive = ROOT / NATIVE_RUNTIME
        if not archive.is_file():
            self.skipTest(f"native hermit archive missing: {archive}")

        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            # 1. Symlink & hardlink rejection on credential staging
            h_agy, cli_agy = base / "h-agy", base / "cli-agy"
            real_tok = h_agy / ".gemini" / "antigravity-cli" / "antigravity-oauth-token"
            real_tok.parent.mkdir(mode=0o700, parents=True)
            cli_agy.mkdir(mode=0o700)
            outside = base / "outside-secret"
            outside.write_text("dummy-outside-secret", encoding="utf-8")
            outside.chmod(0o600)
            real_tok.symlink_to(outside)
            self.assertFalse(_provision_isolated_gemini(h_agy, cli_agy, Path("/bin/false"), "/usr/bin"))
            real_tok.unlink()
            os.link(outside, real_tok)
            self.assertFalse(_provision_isolated_gemini(h_agy, cli_agy, Path("/bin/false"), "/usr/bin"))

            h_oc, cli_oc = base / "h-oc", base / "cli-oc"
            oc_dir = h_oc / ".local" / "share" / "opencode"
            oc_dir.mkdir(mode=0o700, parents=True)
            cli_oc.mkdir(mode=0o700)
            (oc_dir / "auth.json").symlink_to(outside)
            self.assertFalse(_provision_opencode_auth(h_oc, cli_oc, "nvidia"))
            (oc_dir / "auth.json").unlink()
            (oc_dir / "auth.json").write_text('{"dummy":"ok"}', encoding="utf-8")
            (oc_dir / "auth.json").chmod(0o600)
            self.assertTrue(_provision_opencode_auth(h_oc, cli_oc, "nvidia"))
            # OpenCode non-free policy disables bash/write/webfetch and auth.json reads
            self.assertEqual(READ_ONLY_PERMISSION["bash"], "deny")
            self.assertEqual(READ_ONLY_PERMISSION["external_directory"], "deny")
            self.assertEqual(READ_ONLY_PERMISSION["read"]["*auth.json*"], "deny")
            self.assertIn("OPENCODE_CONFIG_CONTENT", OPENCODE_KEEP_ENV)

            # 2. cached_runtime refuses symlinked archives and heals tampered cache files via manifest verification
            fake_arc = base / "rt-link.tar"
            fake_arc.symlink_to(archive)
            with self.assertRaises(ValueError):
                cached_runtime(fake_arc, base / "fb-sym")

            rt = cached_runtime(archive, base / "fb-clean")
            cache_root = rt[0].parent.parent
            probe_file = cache_root / "opt" / "hermit" / "hermit" / "__init__.py"
            orig_bytes = probe_file.read_bytes()
            orig_hash = hashlib.sha256(orig_bytes).hexdigest()
            probe_file.chmod(0o600)
            probe_file.write_bytes(orig_bytes + b"\n# tampered\n")
            healed = cached_runtime(archive, base / "fb-heal")
            self.assertEqual(hashlib.sha256((healed[0] / "hermit" / "__init__.py").read_bytes()).hexdigest(), orig_hash)

            # 3. Same-UID bwrap boundary check (host secret dir is hidden even when dummy cli_home is isolated)
            if shutil.which("bwrap") and (rt[0].parent.parent / "opt" / "hermit").is_dir():
                sys.path.insert(0, str(rt[0]))
                try:
                    from hermit.sandbox import Sandbox
                    cli_box = base / "cli-box"
                    cli_box.mkdir(mode=0o700)
                    work = base / "work"
                    work.mkdir(mode=0o700)
                    (cli_box / "dummy.tok").write_text("dummy-token-xyz", encoding="utf-8")
                    (cli_box / "dummy.tok").chmod(0o600)
                    box = Sandbox(network="no-network", enforce="required", env_allow=[], framework=False,
                                  probe_absent=[h_agy, oc_dir, ROOT / ".aethel", ROOT / "benchmarks"])
                    try:
                        # Outside host credential dir is hidden (FileNotFoundError); same-UID child CAN read cli_box if shell not blocked
                        probe_py = (
                            "import json, os; from pathlib import Path; "
                            f"host_vis = Path({str(outside)!r}).exists(); "
                            f"same_uid = Path({str(cli_box / 'dummy.tok')!r}).read_text() if Path({str(cli_box / 'dummy.tok')!r}).exists() else None; "
                            "print(json.dumps({'host_vis': host_vis, 'same_uid_cli_home': bool(same_uid)}))"
                        )
                        args, env = box.wrap([sys.executable, "-c", probe_py], readable=[work], writable=[cli_box],
                                             env={"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8"}, home=cli_box, chdir=work)
                        proc = __import__("subprocess").run(args, env=env, stdin=__import__("subprocess").DEVNULL, capture_output=True, text=True, timeout=20)
                        self.assertEqual(proc.returncode, 0, proc.stderr)
                        res = __import__("json").loads(proc.stdout)
                        self.assertFalse(res["host_vis"])
                        # Explicitly assert why chmod 0600 alone does not isolate same-UID child commands inside cli_home
                        self.assertTrue(res["same_uid_cli_home"])
                    finally:
                        box.close()
                finally:
                    sys.path.remove(str(rt[0]))

    def test_opencode_acp_sandboxed_initialization_and_greeting_workspace_transition(self):
        from opencode_runner import stage_turn_workspace
        from acp_opencode import make_initializer, make_scope, sandbox_env, transport_factory
        from runner_common import cached_runtime, stage_bwrap
        from src.aethel.acp_controller import AcpSessionController
        from src.aethel.backends import linux_location
        from src.aethel.context import ROOT, greeting_prompt
        from src.aethel.credential_check import NATIVE_RUNTIME
        from src.aethel.session_gate import SessionGate

        oc_bin = linux_location("opencode")
        if not oc_bin:
            self.skipTest("opencode Linux binary required")
        with tempfile.TemporaryDirectory(dir="/var/tmp") as temp:
            base = Path(temp)
            work, cli_home, fb = base / "work", base / "cli-home", base / "fb"
            work.mkdir(mode=0o700)
            cli_home.mkdir(mode=0o700)
            bin_dir = stage_bwrap(base / "release")
            if not (bin_dir / "bwrap").is_file():
                self.skipTest("bwrap helper binary required")
            orig_path = os.environ.get("PATH", "")
            os.environ["PATH"] = f"{bin_dir}:{orig_path}"
            rt = [str(p) for p in cached_runtime(ROOT / NATIVE_RUNTIME, fb)]
            sys.path[:0] = rt
            try:
                from hermit.sandbox import Sandbox
                # Verify greeting stages 0 files while repo task stages project snapshot
                c_hi, m_hi = stage_turn_workspace(
                    {"workspace": str(ROOT / "src/aethel"), "prompt": greeting_prompt("hi"), "workspace_free": True},
                    work, lambda: False,
                )
                self.assertEqual((c_hi, m_hi), (0, "empty_greeting"))
                c_repo, m_repo = stage_turn_workspace(
                    {"workspace": str(ROOT / "src/aethel"), "prompt": "Check runtime.py", "workspace_free": False},
                    work, lambda: False,
                )
                self.assertGreater(c_repo, 0)
                self.assertEqual(m_repo, "snapshot")

                # Verify real opencode --pure acp initializes networklessly inside bwrap with zero model turns
                gate = SessionGate.create(base / "ledger", 20, limits={"acting": 1, "editor": 0})
                env = sandbox_env(cli_home, f"{bin_dir}:/usr/bin:/bin")
                scope = make_scope("acp-test", work, "sig-test", "opencode/big-pickle", "policy-test")
                ctrl = AcpSessionController(
                    transport_factory(Sandbox, Path(oc_bin), work, cli_home, env,
                                      probe_absent=[ROOT / ".aethel", ROOT / "benchmarks"]),
                    make_initializer(work),
                    scope=scope, current_scope=lambda: scope, gate=gate, idle_ttl=30.0,
                )
                try:
                    sid = ctrl.ensure_session()
                    self.assertTrue(isinstance(sid, str) and len(sid) > 0)
                    self.assertEqual(gate.counts()["acting"]["issued"], 0)
                finally:
                    ctrl.close()
            finally:
                os.environ["PATH"] = orig_path
                for p in rt:
                    if p in sys.path:
                        sys.path.remove(p)

    def test_opencode_native_log_redaction_and_retry_abort_detection(self):
        from runner_common import stage_verified_executable
        from opencode_runner import _scan_native_logs, detect_retry_abort, is_relevant_native_log_line, redact_native_log_line

        secret_line = (
            b'INFO  2026-12-12T19:53:54 level=ERROR message="stream error" '
            b'Authorization: Bearer supersecret-jwt ?api_key=leakme '
            b'error.error="AI_APICallError: FreeUsageLimitError: Free usage limit reached"'
        )
        redacted = redact_native_log_line(secret_line)
        self.assertNotIn("supersecret-jwt", redacted)
        self.assertNotIn("leakme", redacted)
        self.assertIn("[redacted]", redacted)
        self.assertIn("FreeUsageLimitError", redacted)
        self.assertTrue(is_relevant_native_log_line(secret_line))
        self.assertEqual(
            detect_retry_abort(secret_line),
            ("usage_limit", "rate limited: AI_APICallError: FreeUsageLimitError: Free usage limit reached"),
        )
        self.assertEqual(
            detect_retry_abort(b'level=ERROR message="stream error" error="429 Too Many Requests"'),
            ("usage_limit", "rate limited: 429 Too Many Requests"),
        )
        self.assertEqual(
            detect_retry_abort(b'level=ERROR message="stream error" error.error="503 Service Unavailable"'),
            ("provider_error", "upstream retry aborted: 503 Service Unavailable"),
        )
        for non_retry in (
            b'level=ERROR message="stream error" error.error="400 Bad Request"',
            b'level=INFO message="stream error" error.error="429 FreeUsageLimitError"',
            b'level=WARN message="stream error" error.error="500 Internal Server Error"',
            b'level=ERROR message="tool output" error.error="429 rate_limit 500"',
            b'level=ERROR message="stream error" session.id=ses_429_500_rate_limit messageID=msg_429 run=500rate_limit error.error="Bad Request"',
            b'level=ERROR message="stream error" prompt="HTTP 429 500 rate_limit level=ERROR message=\\"stream error\\" error.error=\\"429\\"" error.error="Invalid input"',
            b'level=DEBUG service=tool tool_output="status=429 500 rate_limit FreeUsageLimitError"',
            b'{"type":"retry","prompt":"429 500 rate_limit"}',
            b'level=ERROR message="stream error" session.id=ses_429 error.error="request_id req42900 failed with 15002"',
        ):
            self.assertIsNone(detect_retry_abort(non_retry), non_retry)

        with tempfile.TemporaryDirectory() as tmp:
            cli_home = Path(tmp) / "cli-home"
            log_dir = cli_home / ".local" / "share" / "opencode" / "log"
            log_dir.mkdir(parents=True)
            (log_dir / "a.log").write_bytes(
                b"loaded inline config\n"
                b"unrelated verbose noise line\n"
                + secret_line + b"\n"
                b"status=429 retry=1 x-api-key=secret99\n"
            )
            outside = Path(tmp) / "outside.log"
            outside.write_text("level=ERROR should_not_be_read\n", encoding="utf-8")
            (log_dir / "z-symlink.log").symlink_to(outside)
            offsets, stages, lines = _scan_native_logs(cli_home, {})
            self.assertIn("config_ready", stages)
            self.assertIn("model_stream_error", stages)
            joined = "\n".join(lines)
            self.assertIn("FreeUsageLimitError", joined)
            self.assertIn("status=429", joined)
            self.assertNotIn("leakme", joined)
            self.assertNotIn("secret99", joined)
            self.assertNotIn("should_not_be_read", joined)
            self.assertEqual(len(offsets), 1)

            fake_bin = Path(tmp) / "agy"
            fake_bin.write_bytes(b"not-1.5.30")
            with self.assertRaises(ValueError):
                stage_verified_executable(fake_bin, Path(tmp), name="agy", expected_sha256="0" * 64)

    def _run_with_fake_opencode_tls(self, base: Path, response_fn):
        import contextlib
        import http.server
        import json
        import socket
        import ssl
        import subprocess
        import threading
        from unittest.mock import patch

        from opencode_runner import stage_opencode
        from runner_common import cached_runtime, stage_bwrap
        from src.aethel.backends import linux_location
        from src.aethel.context import ROOT
        from src.aethel.credential_check import NATIVE_RUNTIME
        from src.aethel.wsl_backends import backend_fingerprint

        oc_bin = linux_location("opencode")
        if not oc_bin:
            self.skipTest("opencode Linux binary required")
        bin_dir = stage_bwrap(base / "bwrap-check")
        if not (bin_dir / "bwrap").is_file():
            self.skipTest("bwrap helper binary required")

        cert = base / "opencode-cert.pem"
        key = base / "opencode-key.pem"
        openssl = subprocess.run(
            [
                "openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes",
                "-keyout", str(key), "-out", str(cert), "-days", "1",
                "-subj", "/CN=opencode.ai", "-addext", "subjectAltName=DNS:opencode.ai",
            ],
            capture_output=True, text=True, timeout=20, check=False,
        )
        if openssl.returncode != 0:
            self.skipTest(f"openssl required: {openssl.stderr}")

        state = {"posts": [], "first_post": threading.Event()}

        class FakeProviderHandler(http.server.BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, format, *args):
                return

            def do_POST(self):
                length = int(self.headers.get("Content-Length") or "0")
                payload = json.loads(self.rfile.read(length)) if length else {}
                state["posts"].append({"path": self.path, "model": payload.get("model"), "time": time.monotonic()})
                state["first_post"].set()
                code, headers, body = response_fn(self.path, len(state["posts"]))
                self.send_response(code)
                for hk, hv in headers.items():
                    self.send_header(hk, hv)
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Connection", "close")
                self.end_headers()
                if body:
                    self.wfile.write(body)
                self.wfile.flush()

        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), FakeProviderHandler)
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.load_cert_chain(str(cert), str(key))
        server.socket = ctx.wrap_socket(server.socket, server_side=True)
        port = server.server_address[1]
        threading.Thread(target=server.serve_forever, daemon=True).start()

        rt = [str(p) for p in cached_runtime(ROOT / NATIVE_RUNTIME, base / "rt")]
        sys.path[:0] = rt
        from hermit.sandbox import AllowlistProxy, Sandbox

        _, exe_meta, _ = stage_opencode(oc_bin, base / "exe")
        fake_proof = {
            "status": "verified",
            "fingerprint": backend_fingerprint("opencode"),
            "kernel": os.uname().release,
            "executable": exe_meta,
            "checks": {"plan_tool_policy": {"ok": True}},
        }
        orig_connect = AllowlistProxy._connect
        orig_wrap = Sandbox.wrap

        def patched_connect(proxy_self, host, target_port):
            if host == "opencode.ai":
                return socket.create_connection(("127.0.0.1", port))
            return orig_connect(proxy_self, host, target_port)

        def patched_wrap(box_self, command, *, readable=(), writable=(), env=None, keep=(), **kwargs):
            return orig_wrap(
                box_self, command,
                readable=[*readable, cert],
                writable=writable,
                env={**(env or {}), "SSL_CERT_FILE": str(cert)},
                keep=[*keep, "SSL_CERT_FILE"],
                **kwargs,
            )

        @contextlib.contextmanager
        def active():
            with patch.object(AllowlistProxy, "_connect", patched_connect), \
                 patch.object(Sandbox, "wrap", patched_wrap), \
                 patch("opencode_runner._validated_opencode_proof", return_value=fake_proof):
                try:
                    yield state
                finally:
                    server.shutdown()
                    server.server_close()
                    for p in rt:
                        if p in sys.path:
                            sys.path.remove(p)

        return active()

    def _drive_acp_turn(self, req: dict, run_dir: Path, before_wait=None, wait_timeout: float = 40.0) -> dict:
        import queue
        import threading
        from unittest.mock import patch

        import opencode_runner

        r_fd, w_fd = os.pipe()
        r_stream = os.fdopen(r_fd, "rb")
        w_stream = os.fdopen(w_fd, "wb")
        reports = queue.Queue()

        def capture_emit(row):
            if isinstance(row, dict) and row.get("kind") == "report":
                reports.put(row["data"])

        stdin_acp = type("StdIn", (), {"buffer": r_stream})()
        srv_err = []

        def run_acp():
            try:
                with patch.object(opencode_runner.sys, "stdin", stdin_acp), \
                     patch("opencode_runner.receipt", return_value=run_dir), \
                     patch("opencode_runner.emit", side_effect=capture_emit):
                    opencode_runner.acp_server_main()
            except BaseException as exc:
                srv_err.append(exc)

        thread = threading.Thread(target=run_acp, daemon=True)
        thread.start()
        try:
            w_stream.write((__import__("json").dumps(req) + "\n").encode("utf-8"))
            w_stream.flush()
            if before_wait is not None:
                before_wait(reports)
            data = reports.get(timeout=wait_timeout)
        finally:
            try:
                w_stream.write(b'{"mode":"close"}\n')
                w_stream.flush()
            except OSError:
                pass
            w_stream.close()
            thread.join(timeout=10)
            r_stream.close()
        self.assertEqual(srv_err, [])
        return data

    def test_muse_test_model_uses_responses_and_aborts_before_retry(self):
        import json
        import uuid
        from unittest.mock import patch

        import opencode_runner as runner

        cases = (
            (429, "FreeUsageLimitError: Free usage limit reached", "usage_limit"),
            (503, "503 Service Unavailable", "provider_error"),
        )
        for code, message, expected_status in cases:
            with self.subTest(status=code), tempfile.TemporaryDirectory(dir="/var/tmp") as temp:
                base = Path(temp)
                workspace, release, receipt = (base / name for name in ("workspace", "runner", "receipt"))
                for directory in (workspace, release, receipt):
                    directory.mkdir(mode=0o700)
                (workspace / "unneeded.txt").write_text("The greeting workspace should be empty.", encoding="utf-8")
                request = {
                    "id": uuid.uuid4().hex, "model": runner.MUSE_TEST_MODEL, "effort": None,
                    "prompt": "Reply with OK", "workspace": str(workspace), "timeout": 45,
                    "allowed_providers": ["opencode"],
                }
                body = json.dumps({"error": {"type": "inert_fixture", "message": message}}).encode()
                with self._run_with_fake_opencode_tls(
                    base, lambda _path, _count: (code, {"Content-Type": "application/json"}, body),
                ) as state, patch.object(runner, "receipt", return_value=receipt), patch.object(runner, "emit"):
                    report = runner.run_in_sandbox(request, release, time.monotonic() + 45)

                self.assertEqual(report["status"], expected_status)
                self.assertTrue(report["native_retry_aborted"])
                self.assertEqual(report["staged_files"], 0)
                self.assertEqual([(row["path"], row["model"]) for row in state["posts"]],
                                 [("/inference/openai/v1/responses", "muse-ember-1.1-free")])
                with self.assertRaisesRegex(ValueError, "standalone greeting fixture"):
                    runner.stage_turn_workspace(dict(request, prompt="Read unneeded.txt"), None, lambda: False)

    def test_opencode_cli_and_acp_abort_on_first_429_and_save_redacted_logs_before_cleanup(self):
        import io
        import json
        import uuid
        from unittest.mock import patch

        import opencode_runner
        from src.aethel.context import ROOT

        body_429 = json.dumps({
            "type": "error",
            "error": {"type": "FreeUsageLimitError", "message": "FreeUsageLimitError: Free usage limit reached"},
        }).encode("utf-8")

        with tempfile.TemporaryDirectory(dir="/var/tmp") as temp:
            base = Path(temp)
            with self._run_with_fake_opencode_tls(
                base,
                lambda _path, _n: (429, {"Content-Type": "application/json", "Retry-After": "3600"}, body_429),
            ) as state:
                # 1. CLI mode via opencode_runner.main()
                cli_run_id = uuid.uuid4().hex
                cli_run_dir = base / f"run-{cli_run_id}"
                cli_run_dir.mkdir(mode=0o700)
                cli_req = {
                    "id": cli_run_id,
                    "prompt": "Reply with ok only.",
                    "model": "opencode/deepseek-v4.1-flash-free",
                    "effort": None,
                    "workspace": str(ROOT / "src" / "aethel"),
                    "timeout": 45,
                    "allowed_providers": ["opencode"],
                }
                cli_emitted = []
                cli_homes = []
                orig_run = opencode_runner.run_in_sandbox

                def track_cli_home(req, root, deadline):
                    cli_homes.append(root / "cli-home")
                    return orig_run(req, root, deadline)

                stdin_fake = type("StdIn", (), {"buffer": io.BytesIO((json.dumps(cli_req) + "\n").encode("utf-8"))})()
                with patch.object(opencode_runner.sys, "argv", ["opencode_runner.py"]), \
                     patch.object(opencode_runner.sys, "stdin", stdin_fake), \
                     patch("opencode_runner.receipt", return_value=cli_run_dir), \
                     patch("opencode_runner.emit", side_effect=cli_emitted.append), \
                     patch("opencode_runner.run_in_sandbox", side_effect=track_cli_home):
                    opencode_runner.main()

                cli_report = json.loads((cli_run_dir / "report.json").read_text(encoding="utf-8"))
                self.assertEqual(len(state["posts"]), 1)
                self.assertEqual(cli_report["status"], "usage_limit")
                self.assertIn("rate limited", cli_report["error"].lower())
                self.assertTrue(cli_report.get("native_retry_aborted"))
                self.assertFalse(cli_homes[0].exists())
                cli_logs = "\n".join(cli_report.get("native_stderr_lines", []) + cli_report.get("native_log_lines", []))
                self.assertIn("FreeUsageLimitError", cli_logs)

                # 2. ACP mode via opencode_runner.acp_server_main()
                state["posts"].clear()
                acp_run_id = uuid.uuid4().hex
                acp_run_dir = base / f"run-{acp_run_id}"
                acp_run_dir.mkdir(mode=0o700)
                acp_req = {
                    "mode": "acp_turn",
                    "id": acp_run_id,
                    "prompt": "Reply with ok only.",
                    "model": "opencode/deepseek-v4.1-flash-free",
                    "effort": None,
                    "workspace": str(ROOT / "src" / "aethel"),
                    "timeout": 45,
                    "allowed_providers": ["opencode"],
                }
                acp_data = self._drive_acp_turn(acp_req, acp_run_dir)

                self.assertEqual(len(state["posts"]), 1)
                self.assertEqual(acp_data["status"], "usage_limit")
                self.assertIn("rate limited", acp_data["error"].lower())
                self.assertTrue(acp_data.get("native_retry_aborted"))
                acp_report = json.loads((acp_run_dir / "report.json").read_text(encoding="utf-8"))
                self.assertEqual(acp_report["status"], "usage_limit")
                acp_logs = "\n".join(acp_report.get("native_stderr_lines", []) + acp_report.get("native_log_lines", []))
                self.assertIn("FreeUsageLimitError", acp_logs)

    def test_opencode_timeout_and_cancel_save_redacted_logs_before_cleanup(self):
        import json
        import threading
        import uuid
        from unittest.mock import patch

        import opencode_runner
        from src.aethel.context import ROOT

        release_server = threading.Event()

        def stall_response(_path, _n):
            release_server.wait(timeout=20)
            return 504, {"Content-Type": "text/plain"}, b"gateway timeout"

        with tempfile.TemporaryDirectory(dir="/var/tmp") as temp:
            base = Path(temp)
            with self._run_with_fake_opencode_tls(base, stall_response) as state:
                try:
                    # 1. CLI timeout saves native logs before cli_home cleanup
                    timeout_run_id = uuid.uuid4().hex
                    timeout_run_dir = base / f"run-{timeout_run_id}"
                    timeout_run_dir.mkdir(mode=0o700)
                    timeout_req = {
                        "id": timeout_run_id,
                        "prompt": "Stall until deadline.",
                        "model": "opencode/deepseek-v4.1-flash-free",
                        "effort": None,
                        "workspace": str(ROOT / "src" / "aethel"),
                        "timeout": 10,
                        "allowed_providers": ["opencode"],
                    }
                    cli_root = base / "cli-timeout-root"
                    cli_root.mkdir(mode=0o700)
                    with patch("opencode_runner.receipt", return_value=timeout_run_dir), \
                         patch("opencode_runner.emit"):
                        res = opencode_runner.run_in_sandbox(timeout_req, cli_root, time.monotonic() + 7)
                    (timeout_run_dir / "report.json").write_text(json.dumps(res, indent=2), encoding="utf-8")
                    self.assertEqual(res["status"], "timeout")
                    self.assertFalse((cli_root / "cli-home").exists())
                    self.assertTrue(res.get("native_log_lines") or res.get("native_stderr_lines"))

                    # 2. ACP cancel via stop_path saves redacted logs into report.json before cleanup
                    state["first_post"].clear()
                    cancel_run_id = uuid.uuid4().hex
                    cancel_run_dir = base / f"run-{cancel_run_id}"
                    cancel_run_dir.mkdir(mode=0o700)
                    real_stop = ROOT / ".aethel" / "turn-control" / cancel_run_id
                    real_stop.parent.mkdir(parents=True, exist_ok=True)
                    self.addCleanup(real_stop.unlink, missing_ok=True)
                    acp_req = {
                        "mode": "acp_turn",
                        "id": cancel_run_id,
                        "prompt": "Wait for cancel.",
                        "model": "opencode/deepseek-v4.1-flash-free",
                        "effort": None,
                        "workspace": str(ROOT / "src" / "aethel"),
                        "timeout": 45,
                        "allowed_providers": ["opencode"],
                    }

                    def trigger_cancel(reports):
                        if not state["first_post"].wait(timeout=35):
                            early = reports.get_nowait() if not reports.empty() else None
                            self.fail(f"ACP turn did not reach fake provider within 35s; early_report={early!r}")
                        real_stop.touch()

                    acp_cancel = self._drive_acp_turn(acp_req, cancel_run_dir, before_wait=trigger_cancel, wait_timeout=25)
                    self.assertEqual(acp_cancel["status"], "cancelled")
                    cancel_report = json.loads((cancel_run_dir / "report.json").read_text(encoding="utf-8"))
                    self.assertTrue(cancel_report.get("native_log_lines") or cancel_report.get("native_stderr_lines"))
                finally:
                    release_server.set()

    def test_opencode_negative_retry_tokens_in_prompt_ids_and_output_complete(self):
        import io
        import json
        import uuid
        from unittest.mock import patch

        import opencode_runner
        from src.aethel.context import ROOT

        sse_body = (
            'data: {"id":"chatcmpl-429-500-rate_limit","object":"chat.completion.chunk","created":1,'
            '"model":"deepseek-v4.1-flash-free","choices":[{"index":0,"delta":{"role":"assistant",'
            '"content":"Observed 429, 500, and rate_limit in tool output and IDs."},"finish_reason":null}]}\n\n'
            'data: {"id":"chatcmpl-429-500-rate_limit","object":"chat.completion.chunk","created":1,'
            '"model":"deepseek-v4.1-flash-free","choices":[{"index":0,"delta":{},"finish_reason":"stop"}],'
            '"usage":{"prompt_tokens":5,"completion_tokens":8,"total_tokens":13}}\n\n'
            'data: [DONE]\n\n'
        ).encode("utf-8")

        with tempfile.TemporaryDirectory(dir="/var/tmp") as temp:
            base = Path(temp)
            with self._run_with_fake_opencode_tls(
                base,
                lambda _path, _n: (200, {"Content-Type": "text/event-stream", "Cache-Control": "no-cache"}, sse_body),
            ) as state:
                run_id = uuid.uuid4().hex
                run_dir = base / f"run-{run_id}"
                run_dir.mkdir(mode=0o700)
                req = {
                    "id": run_id,
                    "prompt": "Mention literal strings 429, 500, rate_limit and tool output ID ses_429_500_rate_limit cleanly.",
                    "model": "opencode/deepseek-v4.1-flash-free",
                    "effort": None,
                    "workspace": str(ROOT / "src" / "aethel"),
                    "timeout": 45,
                    "allowed_providers": ["opencode"],
                }
                stdin_fake = type("StdIn", (), {"buffer": io.BytesIO((json.dumps(req) + "\n").encode("utf-8"))})()
                with patch.object(opencode_runner.sys, "argv", ["opencode_runner.py"]), \
                     patch.object(opencode_runner.sys, "stdin", stdin_fake), \
                     patch("opencode_runner.receipt", return_value=run_dir), \
                     patch("opencode_runner.emit"):
                    opencode_runner.main()

                report = json.loads((run_dir / "report.json").read_text(encoding="utf-8"))
                self.assertEqual(len(state["posts"]), 1)
                self.assertEqual(report["status"], "completed")
                self.assertFalse(report.get("native_retry_aborted"))
                self.assertIn("rate_limit", report.get("answer") or "")



