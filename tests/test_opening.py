import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from src.aethel.state import State
from src.aethel.sessions import Sessions
try:
    from src.aethel.tui import AethelApp, AssistantEntry, NativeCLI
except ImportError:
    AethelApp = None


@unittest.skipIf(AethelApp is None, "Textual is optional")
class Opening(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        tmp = self.enterContext(tempfile.TemporaryDirectory())
        self.state = State(Path(tmp) / "state")
        self.app = AethelApp(self.state, "demo", Path(tmp))
        self.enterContext(patch("src.aethel.tui._backend_status_snapshot",
                                return_value={"live_enabled": True, "wsl_auth_status": "chatgpt_file_login_ready"}))

    async def test_resize_and_typing_while_checking(self):
        release = threading.Event()
        self.addCleanup(release.set)
        with patch.object(NativeCLI, "auth", side_effect=lambda: release.wait(5) and {}), \
             patch.object(NativeCLI, "models", return_value={"models": []}), \
             patch.object(NativeCLI, "capabilities", return_value={}):
            async with self.app.run_test(size=(48, 15)) as pilot:
                banner = self.app.query_one("#welcome-banner")
                await pilot.press("h", "i")
                for width, height in [(84, 22), (44, 13), (120, 32)]:
                    await pilot.resize_terminal(width, height)
                    await pilot.pause()
                    screen = "\n".join(row.text for row in self.app.screen._compositor.render_strips())
                    for label in ("AETHEL", "demo", "New", "codex / ready", "gpt-6.2-sol", "F5 Resume", "Ctrl+N", "/help"):
                        self.assertIn(label, screen)
                    self.assertIs(self.app.query_one("#welcome-banner"), banner)
                release.set()
                await pilot.pause()
                self.assertEqual(self.app.query_one("#composer").text, "hi")
                self.assertTrue(self.app.query_one("#composer").has_focus)

    async def test_new_resume_and_short_error(self):
        sid = Sessions(self.state, "demo").create(self.app.workspace, "Review")
        with patch.object(AethelApp, "_warm_inventory"), \
             patch("src.aethel.tui.run_turn", side_effect=ValueError("Test error\nTraceback details")):
            async with self.app.run_test(size=(80, 22)) as pilot:
                self.app._handle_slash("/resume " + sid)
                self.app._handle_slash("/rename Daily")
                await pilot.pause()
                self.assertIn("Daily", self.app.query_one("#status-bar").content.plain)
                self.app._handle_slash("/new")
                for _ in range(40):
                    await pilot.pause(0.05)
                    if len(self.app.query("#welcome-banner")) == 1:
                        break
                self.assertEqual(len(self.app.query("#welcome-banner")), 1)
                self.app._submit_prompt("hi")
                await pilot.pause(0.3)
                self.assertFalse(self.app._turn_active)
                self.assertNotIn("Traceback", str(self.app.query_one(AssistantEntry)._footer))
