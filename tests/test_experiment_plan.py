import unittest

from integrations.hermit.guarded_codex import exec_events
from src.aethel.experiment_plan import experiment_plan


class ExperimentPlanTests(unittest.TestCase):
    def test_plan_is_fixed_and_hashes_the_fixture_and_launch_guard(self):
        plan = experiment_plan()
        self.assertEqual(plan, experiment_plan())
        self.assertEqual(plan["session_caps"], {"acting": 4, "editor": 4})
        self.assertEqual(plan["concurrency"], 1)
        self.assertEqual(plan["model_egress_hosts"], ["chatgpt.com", "auth.openai.com"])
        self.assertEqual(len(plan["plan_sha256"]), 64)
        self.assertIn("private/judge.py", plan["fixture_sha256"])
        self.assertIn("integrations/hermit/guarded_codex.py", plan["runner_sha256"])

    def test_closed_exec_reports_event_types_only(self):
        self.assertEqual(exec_events(
            '{"type":"thread.started","thread_id":"dummy"}\n'
            '{"type":"error","message":"dummy protected detail"}\n'
            '{"type":"unrelated_event","text":"ignored"}\n'
            'invalid line'
        ), ["error", "thread.started"])

