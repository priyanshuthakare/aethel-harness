import argparse
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from src.aethel.cli import dispatch
from src.aethel.experiment_plan import require_probe_evidence


class PilotApprovalTests(unittest.TestCase):
    def test_default_and_mismatched_approval_never_start_the_runner(self):
        args = argparse.Namespace(project="pilot", command="evolve", plan=False, preview=False, preflight=False, rehearse=False,
                                  approve_plan=None)
        with patch("src.aethel.cli.run_hermit_pilot") as run:
            with self.assertRaisesRegex(ValueError, "explicit approval"):
                dispatch(args)
            args.approve_plan = "stale-digest"
            with patch("src.aethel.cli.experiment_plan", return_value={"plan_sha256": "current"}):
                with self.assertRaisesRegex(ValueError, "current plan digest"):
                    dispatch(args)
            run.assert_not_called()

    def test_matching_current_offline_evidence_is_required(self):
        plan = {"plan_sha256": "pilot", "runtime_sha256": {"codex": "hash"}, "session_caps": {"acting": 4, "editor": 4}}
        fixtures = (
            ("exec-check-test", "closed-exec", {
                "exec_configuration": {"configuration": "verified"},
                "closed_exec": {"state": "authentication_required"},
            }),
            ("network-check-test", "egress-check", {
                "native_egress": {"default_ipv4_route": False,
                                  "denied_connect": {"example.invalid:443": 403, "127.0.0.1:443": 403}},
            }),
        )
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            with self.assertRaisesRegex(ValueError, "exec-check"):
                require_probe_evidence(root, plan)
            for name, mode, role in fixtures:
                path = root / name
                path.mkdir()
                (path / "result.json").write_text(json.dumps({
                    "mode": mode, "plan_sha256": "pilot", "model_sessions": 0,
                    "roles": {"acting": role, "editor": role},
                }), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "--rehearse"):
                require_probe_evidence(root, plan)
            rehearsal = root / "pilot-rehearsal-test"
            rehearsal.mkdir()
            (rehearsal / "result.json").write_text(json.dumps({
                "status": "rehearsal_passed", "plan_sha256": "pilot", "model_sessions": 0,
                "completed_role_probes": {"acting": 4, "editor": 4}, "upstream_summary_present": True,
                "fixture_verified": True,
            }), encoding="utf-8")
            require_probe_evidence(root, plan)
            with self.assertRaisesRegex(ValueError, "exec-check"):
                require_probe_evidence(root, dict(plan, plan_sha256="changed"))

