import os
import sys
import tempfile
import unittest
from pathlib import Path

from integrations.hermit.acp_stdio import PrivateAcpStdio
from integrations.hermit.project_patch import apply, approval_digest, inspect, prepare


@unittest.skipUnless(os.name == "posix", "POSIX sandbox helpers")
class ImplementationBoundaryTests(unittest.TestCase):
    def test_native_log_evidence_only_current_stages_and_no_links(self):
        from unittest.mock import patch
        from importlib import import_module

        runner_path = Path(__file__).resolve().parents[1] / "integrations/hermit"
        with patch.object(sys, "path", [str(runner_path), *sys.path]):
            take_snapshot = import_module("opencode_runner").native_log_snapshot
        with tempfile.TemporaryDirectory() as directory:
            home = Path(directory)
            logs = home / ".local/share/opencode/log"
            logs.mkdir(parents=True)
            native = logs / "native.log"
            native.write_text("INFO provider initialized\n")
            cursor, stages = take_snapshot(home)
            self.assertEqual(stages, [])
            with native.open("a") as report:
                report.write('INFO message=stream private prompt\n')
                report.write('WARN message="stream error" ETIMEDOUT Authorization: bearer secret\n')
            outside = home / "outside.log"
            outside.write_text("background dependency install failed\n")
            (logs / "symlink.log").symlink_to(outside)
            os.link(outside, logs / "hardlink.log")
            os.mkfifo(logs / "pipe.log")
            _, stages = take_snapshot(home, cursor)
            self.assertEqual(stages, ["model_stream_started", "model_stream_error", "network_timeout"])

    def test_opencode_title_agent_disabled_under_read_only_profile(self):
        import json
        from unittest.mock import patch

        runner_path = Path(__file__).resolve().parents[1] / "integrations/hermit"
        with patch.object(sys, "path", [str(runner_path), *sys.path]):
            from integrations.hermit.acp_opencode import sandbox_env
            from integrations.hermit.opencode_runner import OPENCODE_CONFIG, READ_ONLY_PERMISSION

        env = sandbox_env(Path("/fixture-home"), "/usr/bin")
        self.assertEqual(json.loads(env["OPENCODE_CONFIG_CONTENT"]), OPENCODE_CONFIG)
        self.assertIs(OPENCODE_CONFIG["agent"]["title"]["disable"], True)
        self.assertEqual(OPENCODE_CONFIG["permission"], READ_ONLY_PERMISSION)
        self.assertEqual(READ_ONLY_PERMISSION["bash"], "deny")

    def test_inert_smart_planner_builder_use_shared_budget_and_exact_patch(self):
        import json

        from integrations.hermit.change_workflow import apply_change, stage_change
        from scripts.practical_patch_fixture import BASE, EXPECTED, specification, verify
        from src.aethel.session_gate import AdmissionDenied, SessionGate
        from src.aethel.smart_mode import AUTONOMOUS_MULTI_MODEL_ENABLED

        self.assertFalse(AUTONOMOUS_MULTI_MODEL_ENABLED)
        for planner_outcome in ("completed", "failed", "stale"):
            with self.subTest(planner_outcome=planner_outcome), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                target = root / "settings.json"
                target.write_text(BASE)
                gate = SessionGate.create(root / "ledger", limits={"acting": 2, "editor": 0})
                planner, _ = gate.reserve("acting")
                with self.assertRaises(AdmissionDenied):
                    gate.reserve("acting")
                with self.assertRaises(AdmissionDenied):
                    gate.reserve("editor")
                handoff = json.loads(json.dumps(specification(root)))
                gate.finish(planner, "failed" if planner_outcome == "failed" else "completed")
                if planner_outcome == "failed":
                    self.assertEqual(gate.counts()["acting"], {"limit": 2, "issued": 1, "active": 0})
                    self.assertEqual(target.read_text(), BASE)
                    continue
                if planner_outcome == "stale":
                    target.write_text("{}")
                    with self.assertRaisesRegex(ValueError, "Builder base differs"):
                        stage_change(handoff, base=target.read_text(), replacement=json.dumps(EXPECTED),
                                     source_run="inert-preflight")
                    self.assertEqual(gate.counts()["acting"]["issued"], 1)
                    continue
                builder, _ = gate.reserve("acting")
                proposal = json.dumps(EXPECTED) + "\n"
                self.assertTrue(verify(proposal))
                staged = stage_change(handoff, base=BASE, replacement=proposal, source_run=builder)
                gate.finish(builder, "completed")
                self.assertEqual(target.read_text(), BASE)
                with self.assertRaises(AdmissionDenied):
                    gate.reserve("acting")
                with self.assertRaises(ValueError):
                    apply_change(staged, "wrong", project=handoff["project"], root=root)
                receipt = apply_change(staged, staged["approval"], project=handoff["project"], root=root)
                self.assertTrue(verify(target.read_text()))
                apply(receipt["rollback"], receipt["rollback_approval"], project=handoff["project"], root=root)
                self.assertEqual(target.read_text(), BASE)
                self.assertEqual(gate.counts()["acting"], {"limit": 2, "issued": 2, "active": 0})

    def test_handoff_proposal_approval_local_test_and_rollback(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = root / "example.py"
            target.write_text("answer = 1\n")
            proposal = prepare("sample", root, "example.py", "answer = 1\n", "answer = 2\n", "planner-fixture")
            approval = approval_digest(proposal)
            self.assertIn("+answer = 2", inspect(proposal))
            with self.assertRaises(ValueError):
                apply(proposal, approval, project="another", root=root)
            with self.assertRaises(ValueError):
                apply(proposal, "wrong", project="sample", root=root)
            inverse = apply(proposal, approval, project="sample", root=root)
            self.assertEqual(target.read_text().splitlines(), ["answer = 2"])
            compile(target.read_text(), str(target), "exec")
            with self.assertRaisesRegex(ValueError, "base content"):
                apply(proposal, approval, project="sample", root=root)
            apply(inverse, approval_digest(inverse), project="sample", root=root)
            self.assertEqual(target.read_text(), "answer = 1\n")

    def test_structured_proposal_validation_and_inverse(self):
        from integrations.hermit.change_workflow import stage_change, apply_change
        from integrations.hermit.project_patch import digest
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = root / "data.json"
            base = '{"value":1}'
            target.write_text(base)
            spec = {"project": "fixture", "workspace": str(root), "path": target.name,
                    "requirements": ["set value to two"], "acceptance": ["valid JSON"],
                    "base_sha256": digest(base.encode())}
            staged = stage_change(spec, base=base, replacement='{"value":2}', source_run="builder-fixture")
            with self.assertRaises(ValueError):
                apply_change(staged, "wrong", project="fixture", root=root)
            result = apply_change(staged, staged["approval"], project="fixture", root=root)
            self.assertEqual(result["verification"], "json_parse_passed")
            self.assertEqual(target.read_text(), '{"value":2}')
            apply(result["rollback"], result["rollback_approval"], project="fixture", root=root)
            self.assertEqual(target.read_text(), base)

    def test_actual_stdio_guarded_dispatch_with_inert_worker(self):
        import time
        from integrations.hermit.acp_dispatch import dispatch_private
        from src.aethel.acp_turn import AcpScope
        from src.aethel.session_gate import SessionGate
        code = """
import json, sys
for line in sys.stdin:
    req = json.loads(line)
    result = {"sessionId": "owned"} if req["method"] == "session/new" else {"stopReason": "end_turn"}
    print(json.dumps({"id": req["id"], "result": result}), flush=True)
"""
        with tempfile.TemporaryDirectory() as tmp:
            gate = SessionGate.create(Path(tmp) / "ledger", 5, limits={"acting": 1, "editor": 0})
            scope = AcpScope("fixture", tmp, "test snapshot digest", "test/model", "plan", "policy")
            def initialize(transport, _scope):
                transport.send({"id": 1, "method": "session/new"})
                return transport.receive(2)["result"]["sessionId"]
            result = dispatch_private([sys.executable, "-u", "-c", code], {}, session_id="owned", request_id=2,
                                      prompt="inert", scope=scope, current_scope=lambda: scope,
                                      gate=gate, deadline=time.monotonic() + 3, cancelled=lambda: False,
                                      initialize=initialize)
            self.assertEqual(result["stopReason"], "end_turn")
            self.assertEqual(gate.completed_counts()["acting"], 1)
            self.assertEqual(gate.counts()["acting"]["active"], 0)

    def test_links_and_traversal(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = root / "example.py"
            target.write_text("old")
            with self.assertRaises(ValueError):
                prepare("p", root, "../example.py", "old", "new", "fixture")
            linked = root / "linked.py"
            for link in ("symlink", "hardlink"):
                if link == "symlink":
                    linked.symlink_to(target)
                else:
                    os.link(target, linked)
                proposal = prepare("p", root, "linked.py", "old", "new", "fixture")
                with self.assertRaises((ValueError, OSError)):
                    apply(proposal, approval_digest(proposal), project="p", root=root)
                linked.unlink()
            self.assertEqual(target.read_text(), "old")

    def test_private_stdio_roundtrip_and_reap(self):
        code = "import sys; print(sys.stdin.readline(), end='', flush=True); sys.stdin.read()"
        transport = PrivateAcpStdio([sys.executable, "-u", "-c", code], {})
        try:
            frame = {"jsonrpc": "2.0", "id": 1, "method": "initialize"}
            transport.send(frame)
            self.assertEqual(transport.receive(2), frame)
            self.assertIsNone(transport.receive(.01))
        finally:
            transport.close()
        self.assertIsNotNone(transport.process.poll())

