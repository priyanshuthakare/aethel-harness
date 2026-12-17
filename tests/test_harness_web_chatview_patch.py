"""Harness web UI patch must apply cleanly on the pinned T3 ref."""
from __future__ import annotations

import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
PATCH = ROOT / "docs/superpowers/patches/t3-apps-web-chatview-harness.diff"
T3_REF = "c6ee9f783c3f941352473934e1237afbe90b15f9"
T3_DIR = ROOT / "vendor/t3code"

PATCHED_FILES = (
    "apps/web/src/components/ChatView.tsx",
    "apps/web/src/components/chat/ChatComposer.tsx",
    "apps/web/src/components/chat/ComposerControlsBar.tsx",
    "apps/web/src/components/settings/ToolsSettingsPanel.tsx",
    "apps/web/src/components/settings/useAvailableSettingsSearchItems.ts",
)


@unittest.skipUnless(T3_DIR.is_dir(), "vendor/t3code checkout required")
class TestHarnessWebChatviewPatch(unittest.TestCase):
    def test_patch_applies_on_pinned_ref(self) -> None:
        self.assertTrue(PATCH.is_file(), f"missing {PATCH}")
        text = PATCH.read_text(encoding="utf-8")
        self.assertNotIn("EffectWorker.ts\n\n+++", text)
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            for rel in PATCHED_FILES:
                src = T3_DIR / rel
                self.assertTrue(src.is_file(), rel)
                dest = work / rel
                dest.parent.mkdir(parents=True, exist_ok=True)
                show = subprocess.run(
                    ["git", "-C", str(T3_DIR), "show", f"{T3_REF}:{rel}"],
                    check=True,
                    capture_output=True,
                    text=True,
                )
                dest.write_text(show.stdout, encoding="utf-8")
            proc = subprocess.run(
                ["patch", "-p1", "--forward"],
                input=text,
                cwd=work,
                capture_output=True,
                text=True,
            )
            self.assertEqual(
                proc.returncode,
                0,
                msg=proc.stderr or proc.stdout,
            )
            chat_view = (work / PATCHED_FILES[0]).read_text(encoding="utf-8")
            self.assertIn("useAethelHarnessDesktop", chat_view)
            self.assertIn("resolveHarnessOverlayProjectRoot", chat_view)
            self.assertIn("saveHarnessSettingsWithFeedback", chat_view)


if __name__ == "__main__":
    unittest.main()