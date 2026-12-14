import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import setup_beta
from src.aethel import beta, wsl_target
from src.aethel.agent_service import resolve_selection, settings
from src.aethel.state import State


class Beta(unittest.TestCase):
    def test_target_validation(self):
        self.assertEqual(wsl_target.validated("Linux-Test", "owner")["user"], "owner")
        for name in ("root", "--exec", "../guest", "0"):
            with self.assertRaises(ValueError):
                wsl_target.validated(user=name)
        with self.assertRaises(ValueError):
            wsl_target.validated("-d untrusted")

    def test_wrong_archive_stops_before_extraction(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(setup_beta, "release_ok", return_value=False):
            archive = Path(tmp) / "fake.tgz"
            archive.write_bytes(b"not the pinned package")
            with self.assertRaisesRegex(ValueError, "SHA-256"):
                setup_beta.stage_codex(archive, Path(tmp))

    def test_doctor_reports_identity_drift_and_sign_in(self):
        info = dict(uid=1234, user="owner", home="/home/owner", kernel="test")
        with tempfile.TemporaryDirectory() as tmp, patch.object(beta, "linux_info", return_value=info), \
             patch.object(beta, "release_ok", return_value=True), patch.object(beta, "proof_ready", return_value=True), \
             patch.object(beta, "check_linux_auth", return_value={"status": "interactive_chatgpt_login_required"}), \
             patch.object(beta, "PROOF", Path(tmp) / "proof"):
            beta.PROOF.write_text(json.dumps({"identity": dict(info, uid=999)}))
            report = beta.doctor()
            self.assertFalse(report["ready"])
            self.assertTrue({"WSL ChatGPT login", "Codex isolation"} <= {
                c["check"] for c in report["checks"] if not c["ok"] and c["fix"]})

    def test_opencode_not_released_even_with_provider_configured(self):
        with tempfile.TemporaryDirectory() as tmp, patch("src.aethel.agent_service._backend_ready", return_value=True):
            config = settings(State(tmp))
            config.update(enabled=["opencode"], allowed_opencode_providers=["opencode"])
            with self.assertRaisesRegex(ValueError, "not ready for daily"):
                resolve_selection(config, "opencode", "opencode/big-pickle", None)

    def test_no_login_never_shows_ready_even_with_proof(self):
        from src.aethel.backends import NativeCLI

        with patch("src.aethel.wsl_codex.proof_ready", return_value=True), \
             patch.object(NativeCLI, "version", return_value="0.177.1"), \
             patch("src.aethel.backends.provider_cache.put_cached_status", return_value={"checked_at": 1}):
            report = NativeCLI("codex").diagnostics(config={}, wsl_auth_hint={"status": "interactive_chatgpt_login_required"})
            self.assertFalse(report["live_enabled"])
            self.assertIn("connect codex --wsl", report["remediation"])
