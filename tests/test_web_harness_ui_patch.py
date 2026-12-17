"""Sanity checks for the T3 web harness UI unified diff."""
from pathlib import Path
import unittest


PATCH = Path(__file__).resolve().parents[1] / "docs/superpowers/patches/t3-apps-web-chatview-harness.diff"


class TestWebHarnessUiPatch(unittest.TestCase):
    def test_patch_declares_always_visible_composer_harness(self) -> None:
        text = PATCH.read_text(encoding="utf-8")
        self.assertIn('id: "aethel-harness"', text)
        self.assertIn("...(showModeBlock", text)
        self.assertNotRegex(
            text,
            r"const restingBlockDefs = showModeBlock\s*\?\s*\[\s*\n\+.*aethel-harness",
        )

    def test_patch_shows_tools_nav_on_desktop(self) -> None:
        text = PATCH.read_text(encoding="utf-8")
        self.assertIn("useAvailableSettingsSearchItems.ts", text)
        self.assertIn("+    isElectron ||", text)


if __name__ == "__main__":
    unittest.main()