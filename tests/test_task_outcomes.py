
import json
import unittest
from src.aethel.agent_events import AgentEvents
from src.aethel.runtime import task_outcome


class TaskOutcomeTests(unittest.TestCase):
    def test_reported_reply_without_native_tool_evidence(self):
        for backend in ("codex", "opencode", "antigravity"):
            row = {"backend": backend, "status": "completed",
                   "answer": "The workspace tool failed to start."}
            result = task_outcome(row, ("read",))
            self.assertEqual(result["provider_status"], "completed")
            self.assertEqual(result["execution_outcome"], "task_unverified")
            self.assertEqual(result["missing_required_tools"], ["read"])
            self.assertEqual(task_outcome(row)["execution_outcome"], "completed_unverified")

    def test_codex_nonzero_native_exit_blocks_acceptance(self):
        events = AgentEvents("codex")
        for method, params in (
            ("item/completed", {"item": {"type": "commandExecution", "status": "completed", "exitCode": 1}}),
            ("item/completed", {"item": {"type": "agentMessage", "text": "state.py"}}),
            ("turn/completed", {"turn": {"status": "completed"}}),
        ):
            events.feed(json.dumps({"method": method, "params": params}))
        report = task_outcome(events.result(0), ("commandexecution",), "state.py")
        self.assertEqual(report["tool_execution_status"], "failed")
        self.assertEqual(report["task_acceptance_status"], "failed")

    def test_native_completion_and_exact_host_acceptance(self):
        row = {"status": "completed", "verified_tools": {"read": 1}, "answer": "state.py"}
        self.assertEqual(task_outcome(row, ("read",), "state.py")["execution_outcome"], "accepted")
        self.assertEqual(task_outcome(row, ("read",), "runtime.py")["execution_outcome"], "task_failed")

