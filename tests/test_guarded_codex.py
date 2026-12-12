import json
import tempfile
import unittest
from pathlib import Path

from integrations.hermit.guarded_codex import protected_exec, stock_exec


class GuardedCodexTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.work = self.root / "work"
        self.home = self.root / "home"
        self.work.mkdir()
        self.home.mkdir()
        self.model = "gpt-6.2-sol"
        self.args = [
            "exec", "--json", "--skip-git-repo-check", "-C", str(self.work),
            "-s", "workspace-write", "-o", str(self.home / "last_message.txt"), "-m", self.model,
        ]

    def check(self, args, role="acting"):
        return stock_exec(args + ["dummy task"], role, self.root, self.home, self.model)[0]

    def test_stock_role_shapes(self):
        trust = f"projects={{{json.dumps(str(self.work))} = {{trust_level = \"trusted\"}}}}"
        self.assertEqual(self.check(self.args + ["-c", trust]), self.work)
        editor = ["danger-full-access" if word == "workspace-write" else word for word in self.args]
        self.assertEqual(self.check(editor, "editor"), self.work)

    def test_forbidden_flags_and_config(self):
        for flags in (
            ["--dangerously-bypass-hook-trust"],
            ["--dangerously-bypass-approvals-and-sandbox"],
            ["--enable", "multi_agent"],
            ["-c", 'model_provider="api"'],
            ["--add-dir", str(self.home)],
        ):
            with self.subTest(flags=flags), self.assertRaises(ValueError):
                self.check(self.args + flags)

    def test_unexpected_output_or_model_is_rejected(self):
        for current, modified in (
            (str(self.home / "last_message.txt"), str(self.work / "output.txt")),
            (self.model, "other-model"),
        ):
            with self.subTest(current=current), self.assertRaises(ValueError):
                self.check([modified if word == current else word for word in self.args])

    def test_protected_exec_rebuilds_security_flags(self):
        command = protected_exec(Path("codex"), self.work, self.home, self.model, "dummy task",
                                 {"model_reasoning_effort": 'model_reasoning_effort="medium"'},
                                 [self.home])
        self.assertNotIn("-s", command)
        self.assertNotIn("--trust", command)
        self.assertIn('forced_login_method="chatgpt"', command)
        self.assertIn('default_permissions="aethel-probe"', command)
        self.assertIn("--ignore-user-config", command)
        self.assertEqual(command[-1], "dummy task")
