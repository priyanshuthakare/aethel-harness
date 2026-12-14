import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from src.aethel.context import ROOT, assemble
from src.aethel.sessions import Sessions
from src.aethel.state import State


class DailyTests(unittest.TestCase):
    def test_cli_restart_and_directory_scope(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            other = root / "second project"
            other.mkdir()

            def cli(*args, cwd=root):
                return json.loads(subprocess.check_output(
                    [sys.executable, str(ROOT / "aethel.py"), "--json", "--state", str(root / "state"), *args],
                    cwd=cwd))

            row = cli("sessions", "create", "First request")
            self.assertEqual(Path(row["workspace"]), root.resolve())
            cli("sessions", "rename", row["id"], "Daily work")
            self.assertEqual(cli("sessions", "list")[0]["name"], "Daily work")
            self.assertEqual(cli("resume", row["id"])["original_objective"], "First request")
            self.assertEqual(cli("sessions", "list", cwd=other), [])
            with self.assertRaises(ValueError):
                Sessions(State(root / "state"), "other").rename(row["id"], "stolen")

    def test_recent_context_survives_worker_replacement_and_large_history(self):
        handoff = {"session_id": "s", "original_objective": "objective",
                   "history": [{"metadata": "x" * 10000}, {"backend": "opencode", "reported_progress": "cobalt"}]}
        for active in (True, False):
            prompt, sources = assemble("Explain " + "x" * 5900, None, "p", {}, memory_enabled=False,
                                       handoff=handoff, native_continuation=active)
            self.assertIn("cobalt", prompt)
            self.assertIn("opencode", prompt)
            self.assertLessEqual(len(prompt), 9000)
            self.assertEqual(sources[0]["handoff"], "s")
