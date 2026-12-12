import os
import tempfile
import unittest
from pathlib import Path

from integrations.hermit.candidate_guard import RejectedAdapter, scaffold, validate_adapter


class CandidateGuardTests(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name)
        self.candidate = self.root / "candidate"
        self.candidate.mkdir()
        self.write("AGENTS.md", "Use the task format.")
        self.write("ADAPTER.md", "Use the task format.")
        self.write(".hermit/check.py", "# fixed scaffold")
        self.fixed = scaffold(self.candidate)

    def write(self, name, value):
        path = self.candidate / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(value, encoding="utf-8")
        return path

    def test_instruction_and_skill_text(self):
        self.write("AGENTS.md", "Check totals.")
        self.write("ADAPTER.md", "Check totals.")
        self.write(".agents/skills/check-totals/SKILL.md", "Use integer arithmetic.")
        validate_adapter(self.candidate, self.fixed)

    def test_rejects_hook_files_and_scaffold_edits(self):
        hook = self.write(".codex/hooks.json", "{}")
        with self.assertRaisesRegex(RejectedAdapter, "only accepts"):
            validate_adapter(self.candidate, self.fixed)
        hook.unlink()
        self.write(".hermit/check.py", "# modified scaffold")
        with self.assertRaisesRegex(RejectedAdapter, "trusted upstream scaffold"):
            validate_adapter(self.candidate, self.fixed)

    def test_accepts_only_the_known_readme_line_ending_conversion(self):
        readme = self.write(".agents/skills/README.md", "")
        script = self.candidate / ".hermit" / "check.py"
        readme.write_bytes(b"Fixed README\r\n")
        script.write_bytes(b"# fixed script\r\n")
        fixed = scaffold(self.candidate)

        readme.write_bytes(b"Fixed README\n")
        validate_adapter(self.candidate, fixed)
        readme.write_bytes(b"Changed README\n")
        with self.assertRaisesRegex(RejectedAdapter, "trusted upstream scaffold"):
            validate_adapter(self.candidate, fixed)
        readme.write_bytes(b"Fixed README\n")
        script.write_bytes(b"# fixed script\n")
        with self.assertRaisesRegex(RejectedAdapter, "trusted upstream scaffold"):
            validate_adapter(self.candidate, fixed)

    def test_content_is_preserved_and_unexpected_files_are_rejected(self):
        body = b"---\r\nname: checks\r\n---\r\nUse the specified output schema.\r\n"
        skill = self.write(".agents/skills/checks/SKILL.md", "")
        skill.write_bytes(body)
        files = validate_adapter(self.candidate, self.fixed)
        self.assertEqual(files[".agents/skills/checks/SKILL.md"], body)
        self.write(".codex/config.toml", "unexpected = true")
        with self.assertRaisesRegex(RejectedAdapter, "only accepts"):
            validate_adapter(self.candidate, self.fixed)

    def test_rejects_linked_candidate_text(self):
        foreign = self.root / "other.txt"
        foreign.write_text("linked text", encoding="utf-8")
        target = self.candidate / ".agents" / "skills" / "outside" / "SKILL.md"
        target.parent.mkdir(parents=True)
        os.link(foreign, target)
        with self.assertRaisesRegex(RejectedAdapter, "unsupported file or link"):
            validate_adapter(self.candidate, self.fixed)

