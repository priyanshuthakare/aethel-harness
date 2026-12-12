import json
import unittest

from integrations.hermit.phase2_judge import measure
from src.aethel.experiment_plan import BENCHMARK, TRAIN_TASK, experiment_plan


class PersonalBenchmarkTests(unittest.TestCase):
    def test_split_ids_and_private_oracles_are_disjoint(self):
        seen = set()
        for split in ("train", "validation", "test"):
            tasks = json.loads((BENCHMARK / split / "tasks.json").read_text(encoding="utf-8"))
            oracle = json.loads((BENCHMARK / "private" / f"{split}.json").read_text(encoding="utf-8"))
            ids = {task["id"] for task in tasks}
            self.assertEqual(len(ids), 7)
            self.assertEqual(ids, oracle.keys())
            self.assertFalse(ids & seen)
            self.assertTrue(all(task.keys() == {"id", "domain", "prompt"} for task in tasks))
            for expected in oracle.values():
                self.assertEqual(measure(json.dumps(expected), expected)["correctness"], 1)
            seen |= ids

    def test_wrong_types_extra_fields_and_duplicate_keys_fail(self):
        expected = {"total": 1, "review": ["a"]}
        self.assertEqual(measure('{"total":true,"review":["a"]}', expected)["constraints_met"], 1)
        self.assertFalse(measure('{"total":1,"review":["a"],"extra":3}', expected)["schema_correct"])
        self.assertEqual(measure('{"total":0,"total":1,"review":["a"]}', expected)["correctness"], 0)
        self.assertTrue(measure('{"total":0,"review":["a"]}', expected)["schema_correct"])

    def test_plan_does_not_disclose_oracle_values(self):
        plan = experiment_plan()
        self.assertEqual(plan["training_task"], TRAIN_TASK)
        self.assertEqual(sum(plan["editor_allocation"].values()), plan["session_caps"]["editor"])
        self.assertEqual(plan["aggregate_session_cap"], 8)
        self.assertIn("private/test.json", plan["benchmark_sha256"])
        self.assertNotIn("total_cents", json.dumps(plan))

