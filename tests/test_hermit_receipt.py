import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from integrations.hermit.inspect_receipt import inspect


class HarnessReceiptTests(unittest.TestCase):
    def test_partial_result_keeps_scoring_and_admission_distinct(self):
        with tempfile.TemporaryDirectory() as directory:
            receipt = Path(directory)
            ledger = receipt / "ledger" / "admissions.sqlite"
            ledger.parent.mkdir()
            with closing(sqlite3.connect(ledger)) as db, db:
                db.execute("CREATE TABLE admissions (role, started, ended, outcome)")
                db.executemany("INSERT INTO admissions VALUES (?, ?, ?, ?)", [
                    ("acting", 1, 2, "completed"), ("editor", 2, 3, "failed"),
                    ("editor", 4, None, None),
                ])
            method = receipt / "upstream" / "step_0001" / "output" / "harness2.json"
            method.parent.mkdir(parents=True)
            method.write_text(json.dumps({
                "status": "partial", "runs": {"baseline": {"score": 1, "answered": True},
                                               "candidate": {"score": 0, "error": "private diagnostic"}},
                "selection": {"ok": False}, "stages": [{"attempts": 2, "error": "private diagnostic"}],
            }), encoding="utf-8")
            record = inspect(receipt)
        self.assertEqual(record["admissions"]["peak_active"], 1)
        self.assertEqual(record["admissions"]["active"], 1)
        self.assertEqual(record["admissions"]["roles"]["editor"]["started"], 2)
        self.assertEqual(record["scores"]["baseline"]["score"], 1)
        self.assertTrue(record["scores"]["candidate"]["execution_error"])
        self.assertFalse(record["selection"]["ok"])
        self.assertNotIn("private diagnostic", json.dumps(record))
