import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from src.aethel.agent_service import run_turn
from src.aethel.edits import bridge, local_edit, parse_edit, stage
from src.aethel.state import State


class EditTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve() / "demo project"
        self.root.mkdir()
        self.state = State(self.root.parent / "state")
        (self.root / "tests").mkdir()
        (self.root / "price.py").write_bytes(b"def price(n):\n    return n * 2\n")
        (self.root / "prices.json").write_bytes(b'{"unit":2}\n')
        (self.root / "tests/test_price.py").write_text(
            'import unittest, json, pathlib\nfrom price import price\n'
            'class Price(unittest.TestCase):\n'
            '    def test_price(self):\n'
            '        self.assertEqual(price(2), 2 * json.loads(pathlib.Path("prices.json").read_text())["unit"])\n')
        self.paths = ["price.py", "prices.json"]
        self.answer = json.dumps([dict(path=p, before="2", after="3") for p in self.paths])

    def test_unauthorized_provider_and_unrequested_files(self):
        self.assertEqual(parse_edit("/edit price.py prices.json -- change cost"), (self.paths, "change cost"))
        with patch("src.aethel.agent_service.resolve_selection", return_value=("fake", None)), \
             self.assertRaisesRegex(ValueError, "discovery-only"):
            run_turn(self.state, "demo", "change", backend="opencode", edit_paths=self.paths)
        with self.assertRaisesRegex(ValueError, "Unrequested"):
            stage(self.state, "demo", self.root, dict(status="completed", backend="codex", answer=self.answer),
                  {"price.py": "2"})

    @unittest.skipUnless(os.name == "posix" or os.environ.get("AETHEL_TEST_BOUNDARY") == "1", "WSL POSIX patch boundary")
    def test_proposal_apply_test_resume_rollback(self):
        controller = Mock()
        adapter = controller.for_turn.return_value
        adapter.execute.return_value = dict(status="completed", backend="codex", answer=self.answer)
        originals = {p: (self.root / p).read_bytes() for p in self.paths}
        with patch("src.aethel.agent_service.proof_ready", return_value=True):
            result = run_turn(self.state, "demo", "change price", workspace=self.root, backend="codex",
                              persistent_codex=controller, require_persistent=True, edit_paths=self.paths, quiet=True)
        self.assertTrue(controller.for_turn.call_args.kwargs["strict"])
        self.assertIn("prices.json", adapter.execute.call_args.args[2])
        self.assertIn("+    return n * 3", result["review"])
        self.assertEqual(adapter.execute.call_count, 1)

        def command(line):
            return local_edit(State(self.state.root), "demo", self.root, result["aethel_session_id"], line)

        approval = result["review"].splitlines()[-1]
        self.assertEqual(command("/diff"), result["review"])
        with self.assertRaisesRegex(ValueError, "approval"):
            command("/apply wrong")
        (self.root / "prices.json").write_text("{}")
        with self.assertRaisesRegex(ValueError, "changed"):
            command(approval)
        self.assertEqual((self.root / "price.py").read_bytes(), originals["price.py"])
        (self.root / "prices.json").write_bytes(originals["prices.json"])
        rollback = command(approval).splitlines()[-1]
        with self.assertRaises(ValueError):
            command(approval)
        for path in self.paths:
            self.assertEqual((self.root / path).read_bytes(), originals[path].replace(b"2", b"3"))
        subprocess.run([sys.executable, "-B", "-m", "unittest", "discover", "-s", "tests"],
                       cwd=self.root, check=True, capture_output=True, timeout=10)
        if os.environ.get("AETHEL_TEST_BOUNDARY") == "1":
            self.assertIn("unittest exit 0", command("/test"))
        if os.environ.get("AETHEL_TEST_PARTIAL") == "1":
            (self.root / "price.py").write_bytes(originals["price.py"])
        command(rollback)
        for path in self.paths:
            self.assertEqual((self.root / path).read_bytes(), originals[path])
        with self.assertRaises(ValueError):
            command(rollback)

    @unittest.skipUnless(os.name == "posix", "POSIX")
    def test_symlink_rejected(self):
        (self.root / "link.py").symlink_to("price.py")
        with self.assertRaises(ValueError):
            bridge(self.root, "read", paths=["link.py"])
