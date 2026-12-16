"""Cross-stack contract fixtures for Aethel-on-T3 harness work."""
import json
import unittest
from pathlib import Path

from src.aethel.session_gate import ROLE_LIMIT

FIX = Path(__file__).resolve().parent / "fixtures" / "aethel_on_t3"


class ContractFixtures(unittest.TestCase):
    def test_admission_limits_match_session_gate(self):
        data = json.loads((FIX / "admission_limits.json").read_text(encoding="utf-8"))
        self.assertEqual(data["acting"], ROLE_LIMIT["acting"])
        self.assertEqual(data["editor"], ROLE_LIMIT["editor"])
        self.assertEqual(data["daily_turn"], {"acting": 1, "editor": 0})

    def test_context_budget_constants_keys(self):
        data = json.loads((FIX / "context_budget_constants.json").read_text(encoding="utf-8"))
        for key in (
            "OUTPUT_CAP",
            "REPLACE_TRIGGER_BYTES",
            "REPLACE_RETURN_BYTES",
            "STATE_BUDGET",
            "RRF_K",
        ):
            self.assertIn(key, data)
        self.assertEqual(data["OUTPUT_CAP"], 16384)
        self.assertEqual(data["REPLACE_TRIGGER_BYTES"], 4096)
        self.assertGreaterEqual(data["REPLACE_RETURN_BYTES"], 512)
        self.assertEqual(data["STATE_BUDGET"], 2048)

    def test_eval_fence_fixture(self):
        data = json.loads((FIX / "eval_fence_paths.json").read_text(encoding="utf-8"))
        forbidden = data["forbidden_substrings"]
        self.assertIn("admissions.sqlite", forbidden)
        self.assertIn("benchmarks/personal/private", forbidden)

    def test_harness_validator_fixture(self):
        data = json.loads((FIX / "harness_validator.json").read_text(encoding="utf-8"))
        self.assertEqual(
            data["project_check_command"],
            ["python3", "-B", "-m", "unittest", "discover", "-s", "tests"],
        )
        self.assertEqual(data["retrieval_limit"], 5)
        self.assertEqual(data["lesson_kind"], "procedural")
        self.assertEqual(set(data["validator_outcomes"]), {"pass", "fail", "unmeasured"})


if __name__ == "__main__":
    unittest.main()
