import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from src.aethel.codex import Codex, environment
from src.aethel.context import CONTEXT_BUDGET, assemble
from src.aethel.registry import Registry, validate_routes
from src.aethel.state import State, redact


class LocalStateTests(unittest.TestCase):
    def setUp(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.state = State(root.name)

    def remember(self, body, project="alpha", status="verified", sensitivity="private"):
        return self.state.put_memory(project, "semantic", body, "fixture", "unit test",
                                     ["sqlite"], status, sensitivity)

    def test_memory_roundtrip_across_cli_processes(self):
        command = [sys.executable, "-m", "src.aethel", "--state", str(self.state.root),
                   "--project", "alpha", "--json", "memory"]
        added = subprocess.check_output(command + ["add", "SQLite persists", "--source", "test",
                                                   "--provenance", "integration fixture"])
        found = subprocess.check_output(command + ["search", "SQLite"])
        self.assertEqual(json.loads(added)["id"], json.loads(found)[0]["id"])

    def test_memory_dedup_delete_and_fts(self):
        entry = self.remember("SQLite FTS indexing")
        self.assertEqual(entry, self.remember("SQLite FTS indexing"))
        self.assertEqual(len(self.state.memory("alpha", 'SQLite " NEAR(')), 1)
        self.assertFalse(self.state.delete_memory("beta", entry))
        self.assertTrue(self.state.delete_memory("alpha", entry))
        self.assertEqual(self.state.memory("alpha", "SQLite"), [])

    def test_expired_entry_is_pruned(self):
        entry = self.remember("Expired SQLite entry")
        with self.state.connect() as db:
            db.execute("UPDATE memory SET expires = '2000-01-01' WHERE id = ?", (entry,))
        self.assertEqual(self.state.memory("alpha", "SQLite"), [])

    def test_context_isolation_budget_and_skill_selection(self):
        self.remember("SQLite project fact")
        self.remember("SQLite other project fact", "beta")
        self.remember("SQLite inference", status="inference")
        self.remember("SQLite restricted fact", sensitivity="restricted")
        task = "Debug this SQLite traceback"
        prompt, sources = assemble(task, self.state, "alpha", {})
        self.assertIn("SQLite project fact", prompt)
        for omitted in ("other project fact", "inference", "restricted fact", "skill-routing.json"):
            self.assertNotIn(omitted, prompt)
        self.assertEqual(sources[0]["skill"], "debugging")
        self.assertLessEqual(len(prompt), CONTEXT_BUDGET)
        with self.assertRaises(ValueError):
            assemble("x" * (CONTEXT_BUDGET + 1), self.state, "alpha", {})

    def test_budget_and_project_scoped_cancel(self):
        with self.state.execution_slot():
            with self.assertRaisesRegex(ValueError, "occupied"):
                with self.state.execution_slot():
                    self.fail("second run entered the slot")
            self.state.start_run("run1", "alpha", {"provider": "codex"})
            self.assertFalse(self.state.cancel("beta", "run1"))
            self.assertTrue(self.state.cancel("alpha", "run1"))
            self.assertTrue(self.state.cancelled("run1"))
        with self.state.execution_slot():
            self.assertEqual(self.state.runs("alpha")[0]["status"], "interrupted")

    def test_redaction(self):
        secret = "example token sk-" + "a" * 24
        self.assertNotIn("a" * 24, redact(secret))
        with self.assertRaises(ValueError):
            self.remember(secret)

    def test_promotion_then_rollback(self):
        registry = Registry(self.state)
        candidate = registry.stage("alpha", {"debugging": ["debug", "debugging", "traceback", "failure", "exception"]})
        self.assertEqual(registry.selected("alpha"), ("seed", {}))
        self.assertEqual(registry.evaluate("alpha", candidate)["improved"], 1)
        registry.deploy("alpha", candidate, "promote")
        self.assertEqual(registry.selected("alpha")[0], candidate)
        self.assertEqual(registry.selected("beta")[0], "seed")
        registry.deploy("alpha", "seed", "rollback")
        self.assertEqual(registry.selected("alpha"), ("seed", {}))

    def test_candidate_rejection_and_integrity(self):
        registry = Registry(self.state)
        candidate = registry.stage("alpha", {"debugging": []})
        self.assertGreater(registry.evaluate("alpha", candidate)["regressed"], 0)
        with self.assertRaises(ValueError):
            registry.deploy("alpha", candidate, "promote")
        self.assertEqual(registry.selected("alpha")[0], "seed")
        with self.assertRaises(ValueError):
            validate_routes({"sandbox": ["disabled"]})
        with self.assertRaises(ValueError):
            validate_routes({"debugging": ["../hooks.py"]})
        with self.state.connect() as db:
            db.execute("UPDATE adapters SET payload = '{}' WHERE id = ?", (candidate,))
        with self.assertRaisesRegex(ValueError, "integrity"):
            registry.export(candidate)


class ProviderUnitTests(unittest.TestCase):
    def execute_fixture(self, snippet, timeout=10, cancelled=lambda: False):
        provider = Codex(sys.executable)
        with patch.object(provider, "auth", return_value="chatgpt"), patch.object(
                provider, "command", return_value=[sys.executable, "-c", snippet]):
            return provider.execute(Path.cwd(), "execution", "fixture", timeout, cancelled)

    def test_permission_and_credential_configuration(self):
        args = Codex("codex").command(Path.cwd(), "execution")
        for required in ('forced_login_method="chatgpt"', "never", "read-only",
                         "--ignore-user-config", "features.hooks=false"):
            self.assertIn(required, args)
        self.assertNotIn("--dangerously-bypass-approvals-and-sandbox", args)
        with patch.dict(os.environ, {"OPENAI_API_KEY": "fixture", "CODEX_API_KEY": "fixture"}):
            self.assertNotIn("OPENAI_API_KEY", environment())
            self.assertNotIn("CODEX_API_KEY", environment())

    def test_timeout_reaps_subprocess(self):
        result = self.execute_fixture("import time; time.sleep(20)", timeout=0.2)
        self.assertEqual(result["status"], "timeout")
        self.assertIsInstance(result["exit_code"], int)

    def test_running_process_cancellation(self):
        calls = iter((False, True))
        result = self.execute_fixture("import time; time.sleep(20)", cancelled=lambda: next(calls, True))
        self.assertEqual(result["status"], "cancelled")
        self.assertEqual(result["sessions"], 1)

    def test_rate_limit_classification(self):
        script = "import sys; sys.stderr.write('usage limit reached'); sys.exit(1)"
        result = self.execute_fixture(script)
        self.assertEqual(result["status"], "usage_limit")
        self.assertNotIn("usage limit reached", json.dumps(result))

    def test_authentication_required_starts_no_session(self):
        provider = Codex(sys.executable)
        with patch.object(provider, "auth", return_value="unsupported"):
            result = provider.execute(Path.cwd(), "execution", "fixture", 10, lambda: False)
        self.assertEqual(result["status"], "authentication_required")
        self.assertEqual(result["sessions"], 0)


if __name__ == "__main__":
    unittest.main()

