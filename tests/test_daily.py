import json
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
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

    @patch("src.aethel.agent_service.DAILY_BACKENDS", {"codex", "opencode"})
    def test_backend_switch_returns_with_portable_context(self):
        from src.aethel.agent_service import run_turn
        from unittest.mock import Mock

        with tempfile.TemporaryDirectory() as tmp, patch("src.aethel.agent_service._backend_ready", return_value=True), \
             patch("src.aethel.agent_service.NativeCLI.models", return_value={"models": [
                 {"id": "opencode/example", "availability": "free_catalog"}]}), \
             patch("src.aethel.agent_service.WslOpenCode") as opencode:
            state = State(tmp)
            (state.root / "providers.toml").write_text(
                'enabled=["codex","opencode"]\nallowed_opencode_providers=["opencode"]\n')
            controller = Mock()
            controller.has_active_thread.side_effect = [False, True]
            codex = controller.for_turn.return_value
            codex.execute.return_value = dict(status="completed", backend="codex", answer="cobalt")
            opencode.return_value.execute.return_value = dict(status="completed", backend="opencode", answer="indigo")
            first = run_turn(state, "demo", "Pick a colour", workspace=tmp,
                             persistent_codex=controller, quiet=True)
            session = first["aethel_session_id"]
            run_turn(state, "demo", "Suggest another shade", session=session, backend="opencode",
                     model="opencode/example", quiet=True)
            self.assertIn("cobalt", opencode.return_value.execute.call_args.args[2])
            run_turn(State(tmp), "demo", "Which shade came last?", session=session,
                     persistent_codex=controller, quiet=True)
            self.assertIn("indigo", codex.execute.call_args.args[2])
            self.assertEqual(len(Sessions(state, "demo").turns(session)), 3)

    def test_greeting_only_muse_blocked_in_preview_and_submission(self):
        from src.aethel.agent_service import run_turn
        from src.aethel.smart_mode import preview_route

        with tempfile.TemporaryDirectory() as tmp, patch("src.aethel.agent_service._backend_ready", return_value=True), \
             patch("src.aethel.agent_service.WslOpenCode") as provider:
            state = State(tmp)
            (state.root / "providers.toml").write_text(
                'enabled=["opencode"]\nallowed_opencode_providers=["opencode"]\n')
            muse = "opencode/muse-ember-1.1-free"
            route = preview_route("hello", mode="manual", state=state, execution_qualified=True,
                                  manual_backend="opencode", manual_model=muse)
            self.assertFalse(route["eligible"])
            with self.assertRaisesRegex(ValueError, "standalone greeting") as error:
                run_turn(state, "p", "hello", backend="opencode", model=muse)
            self.assertEqual(route["reason"], str(error.exception))
            provider.assert_not_called()

    def test_insufficient_remaining_time_never_dispatches(self):
        from src.aethel.agent_service import run_turn

        with tempfile.TemporaryDirectory() as tmp, patch("src.aethel.agent_service.proof_ready", return_value=True), \
             patch("src.aethel.agent_service.WslCodex") as provider:
            result = run_turn(State(tmp), "p", "hi", workspace=tmp, timeout=10, quiet=True)
            self.assertEqual(result["status"], "timeout")
            self.assertIn("before provider dispatch", result["error"])
            provider.return_value.execute.assert_not_called()

    def test_manual_route_matches_configured_execution_and_limits(self):
        from src.aethel.agent_service import run_turn
        from src.aethel.smart_mode import preview_route

        with tempfile.TemporaryDirectory() as tmp, patch("src.aethel.agent_service.proof_ready", return_value=True), \
             patch("src.aethel.agent_service.WslCodex") as provider, \
             patch("src.aethel.agent_service.NativeCLI.models", return_value={"models": [{"id": "custom", "efforts": ["high"]}]}):
            state = State(tmp)
            (state.root / "providers.toml").write_text('[model]\ncodex="custom"\n[effort]\ncodex="high"\n')
            route = preview_route("hi", mode="manual", state=state, execution_qualified=True)
            self.assertTrue(route["eligible"])
            self.assertEqual((route["model"], route["effort"]), ("custom", "high"))
            for status, word in (("timeout", "timed out"), ("cancelled", "cancelled"), ("usage_limit", "quota")):
                provider.return_value.execute.return_value = {"status": status}
                result = run_turn(state, "p", "hi", workspace=tmp, quiet=True)
                self.assertEqual(provider.call_args.args[:2], (route["model"], route["effort"]))
                self.assertIn(word, result["error"])
            self.assertEqual(provider.return_value.execute.call_count, 3)
