"""Packaged Windows launcher contract. No live model sessions."""

from pathlib import Path
import tempfile
import unittest
import zipfile

from src.aethel import __version__
from src.aethel.windows_package import (
    PACKAGE_LAUNCHER_MARKER,
    packaged_launcher_script,
    package_windows_launcher,
    zip_name,
)


ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github" / "workflows" / "windows-launcher.yml"


class WindowsPackage(unittest.TestCase):
    def test_packaged_launcher_is_relocatable_and_marked(self):
        script = packaged_launcher_script()
        self.assertIn(PACKAGE_LAUNCHER_MARKER, script)
        self.assertIn("%~dp0", script)
        self.assertIn(r".venv\Scripts\python.exe", script)
        self.assertIn("aethel.py", script)
        self.assertNotIn("C:\\", script)
        self.assertTrue(script.endswith("exit /b %errorlevel%\r\n") or script.endswith("exit /b %errorlevel%\n"))

    def test_zip_name_includes_version(self):
        self.assertEqual(zip_name(), f"aethel-windows-launcher-{__version__}.zip")

    def test_package_writes_zip_with_launcher_install_and_runtime(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "dist"
            archive = package_windows_launcher(out, source=ROOT)
            self.assertEqual(archive.name, zip_name())
            self.assertTrue(archive.is_file())
            with zipfile.ZipFile(archive) as zf:
                names = set(zf.namelist())
            prefix = f"aethel-windows-launcher-{__version__}/"
            required = {
                prefix + "aethel.cmd",
                prefix + "aethel.py",
                prefix + "install.ps1",
                prefix + "README-WINDOWS.txt",
                prefix + "src/aethel/cli.py",
                prefix + "harness/skills/catalog.json",
                prefix + "uv.lock",
                prefix + "pyproject.toml",
            }
            missing = sorted(required - names)
            self.assertEqual(missing, [], missing)
            self.assertFalse(any(name.startswith(prefix + "site/") for name in names))
            self.assertFalse(any("/.venv/" in name or name.endswith("/.venv") for name in names))
            self.assertIn(prefix + "src/aethel/cli.py", names)
            with zipfile.ZipFile(archive) as zf:
                launcher = zf.read(prefix + "aethel.cmd").decode("utf-8")
                install = zf.read(prefix + "install.ps1").decode("utf-8")
            self.assertIn(PACKAGE_LAUNCHER_MARKER, launcher)
            self.assertIn("%~dp0", launcher)
            self.assertIn("uv", install)
            self.assertIn("LOCALAPPDATA", install)
            self.assertIn("setup_beta.py", (ROOT / "setup_beta.py").name)
            self.assertIn("setup_beta.py", install)

    def test_github_actions_workflow_builds_windows_package(self):
        self.assertTrue(WORKFLOW.is_file(), WORKFLOW)
        text = WORKFLOW.read_text(encoding="utf-8")
        self.assertIn("windows-latest", text)
        self.assertIn("actions/upload-artifact", text)
        self.assertIn("aethel-windows-launcher", text)
        self.assertIn("scripts/package_windows_launcher.py", text)
        self.assertIn("unittest discover -s tests", text)
        self.assertIn("workflow_dispatch", text)
