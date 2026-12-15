import json
import tempfile
import unittest
from pathlib import Path

from src.aethel.cli import main
from src.aethel.isolate_status import status_for_backend


class IsolateStatusTests(unittest.TestCase):
    def test_unknown_backend_not_ok(self):
        s = status_for_backend("antigravity")
        self.assertFalse(s["ok"])
        self.assertEqual(s["backend"], "antigravity")
        self.assertIn("reason", s)

    def test_codex_missing_proof_file_not_ok(self):
        s = status_for_backend("codex", proof_path="/nonexistent/wsl-codex.json")
        self.assertFalse(s["ok"])
        self.assertIsNone(s["fingerprint"])

    def test_cli_isolate_status_exits_zero(self):
        with tempfile.TemporaryDirectory() as tmp:
            proof = Path(tmp) / "missing.json"
            code = main(["--json", "isolate-status", "--backend", "codex", "--proof", str(proof)])
            self.assertEqual(code, 0)


class DigestContractTests(unittest.TestCase):
    def test_batch_digest_stable(self):
        from integrations.hermit.project_patch import approval_digest

        fixture = json.loads(
            Path("tests/fixtures/aethel_on_t3/digest_vectors.json").read_text(encoding="utf-8")
        )
        batch = fixture["batch"]
        d1 = approval_digest(batch)
        d2 = approval_digest(json.loads(json.dumps(batch)))
        self.assertEqual(d1, d2)
        self.assertEqual(len(d1), 64)
        self.assertEqual(d1, fixture["digest"])


class CodexLockdownFlagsTests(unittest.TestCase):
    def test_codex_command_keeps_lockdown_flags(self):
        from src.aethel.codex import Codex

        provider = Codex()
        provider.executable = "codex"
        cmd = " ".join(provider.command(Path("."), "execution"))
        for fragment in (
            "mcp_servers={}",
            "features.hooks=false",
            "features.apps=false",
            "features.plugins=false",
            "features.skill_mcp_dependency_install=false",
            "features.multi_agent=false",
            "features.multi_agent_v2=false",
        ):
            self.assertIn(fragment, cmd)


class ContextCliTests(unittest.TestCase):
    def test_context_present_and_search(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "context.db"
            blob = Path(tmp) / "big.txt"
            blob.write_text("error: boom\n" * 5000, encoding="utf-8")
            code = main([
                "--json", "context", "present", "--db", str(db), "--call-id", "c1", "--file", str(blob),
            ])
            self.assertEqual(code, 0)
            code = main(["--json", "context", "search", "--db", str(db), "--query", "boom"])
            self.assertEqual(code, 0)


if __name__ == "__main__":
    unittest.main()
