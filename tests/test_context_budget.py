import tempfile
import unittest
from pathlib import Path

from src.aethel.context_budget import ContextBudgetStore, load_constants


class ContextBudgetTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = Path(self.tmp.name) / "context.db"
        self.store = ContextBudgetStore(self.db, load_constants())

    def tearDown(self):
        self.store.close()
        self.tmp.cleanup()

    def test_small_result_passthrough(self):
        out = self.store.present_tool_result("c1", "hello")
        self.assertEqual(out, "hello")

    def test_large_result_is_stubbed_and_searchable(self):
        blob = "error: boom\n" * 5000
        self.assertGreater(len(blob.encode()), 4096)
        presented = self.store.present_tool_result("c2", blob)
        self.assertLess(len(presented.encode()), len(blob.encode()) // 2)
        self.assertIn("c2", presented)
        hits = self.store.search("boom")
        self.assertTrue(hits)
        self.assertEqual(hits[0]["call_id"], "c2")

    def test_pre_tool_denies_unranged_huge_read(self):
        decision = self.store.decide_pre_tool("Read", input_bytes=100_000, ranged=False)
        self.assertEqual(decision["action"], "deny_rewrite")


if __name__ == "__main__":
    unittest.main()
