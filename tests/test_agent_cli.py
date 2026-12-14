"""Unit and offline integration checks. No provider is called by these tests."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from src.aethel.agent_events import AgentEvents
from src.aethel.agent_service import choose_backend, quota_group, run_turn, settings
from src.aethel.backends import NativeCLI
from src.aethel.cli import dispatch, parser
from src.aethel.interactive import Terminal
from src.aethel.sessions import Sessions
from src.aethel.session_gate import AdmissionDenied, SessionGate
from src.aethel.state import State


class NativeAgentTests(unittest.TestCase):
    def test_read_only_drafts_do_not_auto_approve(self):
        agy = NativeCLI("antigravity", "agy")
        args = agy.arguments(Path("."), "local task", "gemini-4-hydrogen-medium", "medium", "conv-1")
        self.assertIn("--sandbox", args)
        self.assertIn("--disable-slash-commands", args)
        self.assertIn("--conversation", args)
        self.assertNotIn("--dangerously-skip-permissions", args)
        oc = NativeCLI("opencode", "opencode")
        args = oc.arguments(Path("."), "--auto", "openai/example")
        self.assertEqual(args[-2:], ["--", "--auto"])
        self.assertIn("--pure", args)
        with self.assertRaisesRegex(ValueError, "variants"):
            oc.arguments(Path("."), "task", "openai/example", "max")

    def test_antigravity_stream_joins_redaction_sensitive_chunks(self):
        received = []
        collector = AgentEvents("antigravity", received.append)
        fixtures = [
            {"event": "init", "conversation_id": "native-1"},
            {"event": "step_update", "step_update": {"step_type": "agent_response", "step_index": 1,
                "state": "ACTIVE", "text_delta": "Bearer abc"}},
            {"event": "step_update", "step_update": {"step_type": "agent_response", "step_index": 1,
                "state": "DONE", "text_delta": "def01234567"}},
            {"event": "step_update", "step_update": {"step_type": "tool", "state": "DONE",
                "tool_name": "read_file", "tool_info": {"error": {"message": "private"}}}},
            {"event": "result", "result": {"status": "SUCCESS", "response": "Bearer abcdef01234567",
                "usage": {"input_tokens": 50, "thinking_tokens": 23}}},
        ]
        for frame in fixtures:
            collector.feed(json.dumps(frame))
        report = collector.result(0)
        self.assertEqual(report["status"], "completed")
        self.assertEqual(report["session_id"], "native-1")
        self.assertEqual(report["tool_errors"], 1)
        self.assertEqual(report["usage"], {"input_tokens": 50})
        self.assertNotIn("abcdef01234567", json.dumps(received))
        self.assertNotIn("private", json.dumps(received))

    def test_opencode_preserves_partial_response_without_reasoning(self):
        collector = AgentEvents("opencode")
        collector.feed("malformed")
        for frame in (
            {"type": "reasoning", "part": {"text": "hidden"}},
            {"type": "text", "sessionID": "native_1", "part": {"text": "Useful partial answer"}},
            {"type": "error", "error": {"data": {"message": "rate limit"}}},
        ):
            collector.feed(json.dumps(frame))
        report = collector.result(1)
        self.assertEqual(report["status"], "usage_limit")
        self.assertEqual(report["answer"], "Useful partial answer")
        self.assertEqual(report["events"]["malformed"], 1)
        self.assertNotIn("hidden", json.dumps(report))

    def test_native_model_discovery_distinguishes_catalog_from_authorization(self):
        backend = NativeCLI("opencode", "opencode")
        with patch.object(backend, "invoke", return_value=(0, "openai/sol\nnot a model\n")):
            self.assertEqual(backend.models()["models"], [{"id": "openai/sol", "name": "openai/sol",
                                                           "availability": "catalog_only"}])
        self.assertEqual(quota_group("codex", "openai", "chatgpt"),
                         quota_group("opencode", "openai", "chatgpt"))
        self.assertIsNone(quota_group("opencode", "openai", "api_key"))


class SessionTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.state = State(temporary.name)

    def test_history_and_handoff_are_project_scoped(self):
        owner = Sessions(self.state, "alpha")
        session = owner.create(self.state.root, "Review workflow boundaries")
        for rid, backend in (("run_one", "codex"), ("run_two", "antigravity")):
            report = {"aethel_session_id": session, "backend": backend, "native_session_id": "native-" + rid,
                      "answer": "Reported progress", "objective": "Review", "adapter": "seed"}
            self.state.start_run(rid, "alpha", report)
            self.state.finish_run(rid, "completed", report)
        reloaded = Sessions(State(self.state.root), "alpha")
        self.assertEqual(len(reloaded.turns(session)), 2)
        self.assertNotIn("native-run_one", json.dumps(reloaded.handoff(session)))
        self.assertEqual(len(reloaded.handoff(session)["history"]), 2)
        reloaded.compact(session)
        self.assertEqual(len(reloaded.handoff(session)["history"]), 1)
        self.assertEqual(len(reloaded.turns(session)), 2)
        with self.assertRaisesRegex(ValueError, "project"):
            Sessions(self.state, "beta").handoff(session)

    def test_handoff_preview_counts_all_session_runs_with_bounded_history(self):
        owner = Sessions(self.state, "alpha")
        session = owner.create(self.state.root, "Review workflow boundaries")
        other_session = owner.create(self.state.root, "Review another workflow")
        for turn in range(1, 102):
            run_id = f"run_{turn}"
            report = {"aethel_session_id": session, "backend": "codex"}
            self.state.start_run(run_id, "alpha", report)
            self.state.finish_run(run_id, "completed", report)
        self.state.start_run("other_session_run", "alpha", {"aethel_session_id": other_session})
        self.state.start_run("other_project_run", "beta", {"aethel_session_id": session})

        with self.state.connect() as db:
            db.execute("UPDATE runs SET started = ?", ("2025-01-01T00:00:00Z",))

        preview = owner.handoff_preview(session)
        self.assertFalse(preview["compacted"])
        self.assertEqual(preview["total_turns"], 101)
        self.assertEqual(preview["turns_included"], 3)
        self.assertEqual([turn["run_id"] for turn in preview["handoff"]["history"]],
                         ["run_99", "run_100", "run_101"])

        owner.compact(session)

        preview = owner.handoff_preview(session)
        self.assertTrue(preview["compacted"])
        self.assertEqual(preview["total_turns"], 101)
        self.assertEqual(preview["turns_included"], 1)
        self.assertEqual([turn["run_id"] for turn in preview["handoff"]["history"]], ["run_101"])

    def test_blocked_backends_never_spawn_or_fallback(self):
        for name in ("opencode", "antigravity"):
            with patch("src.aethel.agent_service.backend_proof_ready", return_value=False), \
                 patch("src.aethel.agent_service.WslCodex") as codex:
                expected = "Discovery only" if name == "opencode" else "isolation"
                with self.assertRaisesRegex(ValueError, expected):
                    run_turn(self.state, "alpha", "Do local work", backend=name)
                codex.assert_not_called()
        config = settings(self.state)
        config.update(routing="automatic", enabled=["codex", "opencode"], preferences={"software": "opencode"})
        self.assertEqual(choose_backend(config, None, "software"), "codex")
        self.assertEqual(choose_backend(config, "opencode", "software"), "opencode")

    def test_slash_commands_are_local(self):
        terminal = Terminal(self.state, "alpha")
        with patch("src.aethel.interactive.run_turn") as turn:
            self.assertTrue(terminal.slash("/provider antigravity"))
            self.assertEqual(terminal.backend, "antigravity")
            with self.assertRaisesRegex(ValueError, "slash command"):
                terminal.slash("/unknown")
            self.assertFalse(terminal.slash("/exit"))
            turn.assert_not_called()

    def test_admissions_never_open_an_editor_lease(self):
        gate = SessionGate.create(self.state.root / "turn-ledger", limits={"acting": 1, "editor": 0})
        with self.assertRaises(AdmissionDenied):
            gate.reserve("editor")
        receipt, _ = gate.reserve("acting")
        gate.finish(receipt, "interrupted")
        self.assertEqual(gate.counts()["acting"]["active"], 0)
        with self.assertRaises(AdmissionDenied):
            gate.reserve("acting")

