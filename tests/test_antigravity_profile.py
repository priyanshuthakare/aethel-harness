import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from src.aethel import backends, wsl_backends
from src.aethel.agent_events import classification
from src.aethel.antigravity_profile import context_only_settings, readiness, settings_sha256
from src.aethel.credential_check import LINUX_ANTIGRAVITY, LINUX_ANTIGRAVITY_SHA256


class AntigravityProfileTests(unittest.TestCase):
    def test_context_candidate_is_deny_only_and_subscription_only(self):
        first = context_only_settings()
        first["permissions"]["allow"].append("command(*)")
        policy = context_only_settings()
        self.assertEqual(policy["agentMode"], "plan")
        self.assertTrue(policy["enableTerminalSandbox"])
        self.assertIs(policy["useG1Credits"], False)
        self.assertEqual(policy["permissions"]["allow"], [])
        self.assertEqual(policy["permissions"]["ask"], [])
        self.assertEqual(set(policy["permissions"]["deny"]), {
            "command(*)", "unsandboxed(*)", "read_file(*)", "write_file(*)",
            "read_url(*)", "execute_url(*)", "mcp(*)",
        })

    def test_protocol_and_auth_metadata_cannot_enable_execution(self):
        metadata = readiness({"checks": {"context_only_probe": {
            "profile_sha256": settings_sha256(), "protocol_version": 1, "acp_help": True,
        }}}, authenticated=True, discovered=True)
        self.assertTrue(metadata["authenticated"])
        self.assertTrue(metadata["native_acp_initialize_verified_offline"])
        for key in ("context_only_security_verified", "read_only_workspace_security_verified",
                    "persistent_transport_verified", "live_execution_verified",
                    "structured_patch_generation_verified"):
            self.assertFalse(metadata[key])

    def test_antigravity_linux_binary_is_pinned_and_rejects_stale_proof(self):
        with tempfile.TemporaryDirectory() as tmp:
            fake_root = Path(tmp)
            proof_path = fake_root / "wsl-antigravity.json"
            fp = wsl_backends.backend_fingerprint("antigravity")
            with patch.object(backends, "ROOT", fake_root), \
                 patch.object(backends.shutil, "which", return_value="/usr/local/bin/agy"):
                self.assertIsNone(backends.linux_location("antigravity"))
                pinned = fake_root / LINUX_ANTIGRAVITY
                pinned.parent.mkdir(parents=True, exist_ok=True)
                pinned.write_bytes(b"pinned-agy")
                self.assertEqual(backends.linux_location("antigravity"), "./" + LINUX_ANTIGRAVITY)

            proof_path.write_text(json.dumps({
                "status": "verified",
                "fingerprint": fp,
                "executable": {"sha256": "0" * 64},
            }), encoding="utf-8")
            with patch.dict(wsl_backends.BACKEND_PROOFS, {"antigravity": proof_path}), \
                 patch.object(wsl_backends, "linux_location", return_value="./" + LINUX_ANTIGRAVITY):
                self.assertFalse(wsl_backends.backend_proof_ready("antigravity"))
                proof_path.write_text(json.dumps({
                    "status": "verified",
                    "fingerprint": fp,
                    "executable": {"sha256": LINUX_ANTIGRAVITY_SHA256},
                }), encoding="utf-8")
                self.assertTrue(wsl_backends.backend_proof_ready("antigravity"))

    def test_usage_limit_classification_matches_rate_limit_variants(self):
        for msg in (
            "AI_APICallError: FreeUsageLimitError: Free usage limit reached",
            "HTTP 429 Too Many Requests; Retry-After: 3600",
            "rate_limit_exceeded",
            "RESOURCE_EXHAUSTED",
        ):
            self.assertEqual(classification(msg), "usage_limit")


