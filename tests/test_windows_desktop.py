"""Windows desktop packaging contract. No live model sessions."""

from pathlib import Path
import json
import unittest


ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github" / "workflows" / "windows-desktop.yml"
SCRIPT = ROOT / "scripts" / "package_windows_desktop.sh"
README = ROOT / "scripts" / "windows_desktop_readme.txt"


class WindowsDesktop(unittest.TestCase):
    def test_packaging_script_wires_pinned_t3_desktop(self):
        self.assertTrue(SCRIPT.is_file(), SCRIPT)
        text = SCRIPT.read_text(encoding="utf-8")
        self.assertIn("setup_t3_harness.sh", text)
        self.assertIn("AETHEL_APPLY_EFFECTWORKER_PATCH=1", text)
        self.assertIn("AETHEL_APPLY_PROVIDER_SESSION_PATCH=1", text)
        self.assertIn("AETHEL_APPLY_EVAL_FENCE_PATCH=1", text)
        self.assertIn("build-desktop-artifact.ts", text)
        self.assertIn("--platform", text)
        self.assertIn("win", text)
        self.assertIn("nsis", text)
        self.assertIn("--wsl-runtime", text)
        self.assertIn("build-cli-archive.ts", text)
        self.assertIn(".config/vite-plus/env", text)
        self.assertIn(".local/share/vite-plus/bin", text)
        self.assertIn("Aethel", text)
        self.assertIn("Aethel-${version}", text)
        self.assertIn("com.aethel.harness", text)
        self.assertIn("branded as Aethel", text)
        harness = json.loads((ROOT / "packages" / "aethel-harness" / "package.json").read_text(encoding="utf-8"))
        self.assertEqual(harness.get("license"), "LicenseRef-Aethel-Owner-Pending")
        notice = (ROOT / "packages" / "aethel-harness" / "LICENSE").read_text(encoding="utf-8")
        self.assertIn("has not selected a project license", notice)

    def test_readme_names_the_aethel_desktop(self):
        self.assertTrue(README.is_file(), README)
        text = README.read_text(encoding="utf-8")
        self.assertIn("Aethel", text)
        self.assertIn("Aethel-*-x64.exe", text)
        self.assertIn("unsigned", text.lower())
        self.assertIn("AETHEL_HARNESS", text)
        self.assertNotIn("T3 Code", text)
        self.assertNotIn("T3-Code-", text)
        self.assertNotIn("winget install T3Tools.T3Code", text)

    def test_github_actions_workflow_builds_windows_desktop(self):
        self.assertTrue(WORKFLOW.is_file(), WORKFLOW)
        text = WORKFLOW.read_text(encoding="utf-8")
        self.assertIn("ubuntu-latest", text)
        self.assertIn("windows-latest", text)
        self.assertIn("cargo-xwin", text)
        self.assertIn("libsecret-1-dev", text)
        self.assertIn("x86_64-pc-windows-msvc", text)
        self.assertIn("scripts/package_windows_desktop.sh", text)
        self.assertIn("stage_context_mode_runtime", SCRIPT.read_text(encoding="utf-8"))
        self.assertIn(".config/vite-plus/env", text)
        self.assertIn("aethel-windows-desktop", text)
        self.assertIn("actions/upload-artifact", text)
        self.assertIn("workflow_dispatch", text)
        self.assertIn("Aethel-*-x64.exe", text)
        self.assertIn("unittest discover -s tests", text)
        self.assertNotIn("T3 Code", text)
        self.assertNotIn("T3-Code-", text)
        self.assertNotIn("CSC_LINK", text)
        self.assertNotIn("--signed", text)
        self.assertIn("Programs\\t3code", text)
        self.assertIn("Programs\\Aethel", text)
        self.assertIn('current: "aethel"', text)
        self.assertIn("$HOME/.aethel", text)
        self.assertIn("aethel.cmd", text)
        self.assertNotIn("/D=$installDir", text)

    def test_packaging_isolates_aethel_from_an_existing_desktop_install(self):
        text = SCRIPT.read_text(encoding="utf-8")
        self.assertIn("scripts/aethel_desktop_identity.py", text)
        self.assertTrue((ROOT / "scripts" / "aethel_desktop_identity.py").is_file())
        self.assertTrue((ROOT / "assets" / "aethel-logo.jpg").is_file())
        readme = README.read_text(encoding="utf-8")
        self.assertIn("%LOCALAPPDATA%\\Programs\\Aethel", readme)
        self.assertIn("%LOCALAPPDATA%\\Programs\\t3code", readme)
