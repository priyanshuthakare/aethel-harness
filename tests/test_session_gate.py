import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from src.aethel.context import ROOT
from src.aethel.session_gate import AdmissionDenied, SessionGate


class SessionGateTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name) / "trusted"
        self.gate = SessionGate.create(self.directory)

    def test_slot_is_shared_with_independent_process(self):
        receipt, _ = self.gate.reserve("editor")
        result = subprocess.run(
            [sys.executable, "-c",
             "import sys; from src.aethel.session_gate import check_worker; "
             "raise SystemExit(check_worker(sys.argv[1], 'acting'))", str(self.directory)],
            cwd=ROOT, timeout=15, check=False,
        )
        self.assertEqual(result.returncode, 2)
        self.assertEqual(self.gate.counts()["acting"]["issued"], 0)
        self.gate.finish(receipt, "completed")
        self.assertEqual(self.gate.run("acting", [sys.executable, "-c", "pass"], timeout=5), 0)

    def test_separate_caps_and_no_reset(self):
        for _ in range(4):
            receipt, _ = self.gate.reserve("acting")
            self.gate.finish(receipt, "completed")
        with self.assertRaises(AdmissionDenied):
            SessionGate(self.directory).reserve("acting")
        with self.assertRaises(FileExistsError):
            SessionGate.create(self.directory)
        receipt, _ = self.gate.reserve("editor")
        self.gate.finish(receipt, "failed")
        with self.assertRaises(ValueError):
            self.gate.finish(receipt, "completed")

    def test_timeout_charges_only_one_attempt(self):
        with self.assertRaises(subprocess.TimeoutExpired):
            self.gate.run("editor", [sys.executable, "-c", "import time; time.sleep(20)"], timeout=0.2)
        self.assertEqual(self.gate.counts()["editor"], {"limit": 4, "issued": 1, "active": 0})

    def test_spawn_failure_is_charged_and_releases_slot(self):
        with self.assertRaises(FileNotFoundError):
            self.gate.run("acting", [str(self.directory / "missing-executable")], timeout=2)
        self.assertEqual(self.gate.counts()["acting"], {"limit": 4, "issued": 1, "active": 0})

    def test_experiment_deadline_blocks_admission(self):
        with patch("src.aethel.session_gate.time.time", return_value=time.time() + 721):
            with self.assertRaisesRegex(AdmissionDenied, "deadline"):
                self.gate.reserve("editor")
        self.assertEqual(self.gate.counts()["editor"]["issued"], 0)
