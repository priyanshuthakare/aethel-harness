"""Deterministic ACP protocol fixtures. No native agent or model is launched."""

import json
import queue
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from dataclasses import replace
from pathlib import Path

from src.aethel.acp_turn import AcpScope, guarded_prompt
from src.aethel.session_gate import AdmissionDenied, SessionGate


class TransportFixture:
    def __init__(self, response=None, crash=False):
        self.sent = []
        self.response = response
        self.crash = crash
        self.closed = False

    def send(self, frame):
        self.sent.append(frame["method"])

    def receive(self, timeout):
        if self.crash:
            raise EOFError("Fixture child exited")
        if self.response is None:
            time.sleep(timeout)
        return self.response

    def close(self):
        self.closed = True


class AcpTurnTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.gate = SessionGate.create(Path(temp.name) / "ledger", 10, limits={"acting": 1, "editor": 0})
        self.scope = AcpScope("project", "/isolated/snapshot", "digest", "free/model", "plan", "policy")

    def run_prompt(self, transport, **changes):
        options = dict(scope=self.scope, current_scope=lambda: self.scope,
                       gate=self.gate, deadline=time.monotonic() + 1, cancelled=lambda: False)
        options.update(changes)
        return guarded_prompt(transport, "session", 1, "fixture", **options)

    def test_dispatch_requires_current_scope_and_durable_admission(self):
        transport = TransportFixture({"id": 1, "result": {"stopReason": "end_turn"}})
        for key in ("project", "workspace", "workspace_digest", "model", "profile", "policy_digest"):
            with self.assertRaises(ValueError):
                self.run_prompt(transport, current_scope=lambda: replace(self.scope, **{key: "changed"}))
        self.assertEqual(transport.sent, [])
        self.run_prompt(transport)
        with self.assertRaises(AdmissionDenied):
            self.run_prompt(transport)
        self.assertEqual(transport.sent, ["session/prompt"])
        self.assertEqual(self.gate.completed_counts()["acting"], 1)
        self.assertEqual(self.gate.counts()["acting"]["active"], 0)

    def test_interrupt_sends_cancel_and_releases(self):
        transport = TransportFixture()
        with self.assertRaises(TimeoutError):
            self.run_prompt(transport, cancelled=lambda: bool(transport.sent))
        self.assertEqual(transport.sent, ["session/prompt", "session/cancel"])
        self.assertTrue(transport.closed)
        self.assertEqual(self.gate.counts()["acting"]["active"], 0)

    def test_deadline_enforces_termination(self):
        transport = TransportFixture()
        with self.assertRaises(TimeoutError):
            self.run_prompt(transport, deadline=time.monotonic() + 0.1)
        self.assertEqual(transport.sent, ["session/prompt", "session/cancel"])
        self.assertTrue(transport.closed)
        self.assertEqual(self.gate.counts()["acting"]["active"], 0)

    def test_active_cancel_reaps_a_real_protocol_fixture(self):
        fixture = """import json, sys, time
for line in sys.stdin:
    request = json.loads(line)
    if request["method"] == "session/prompt":
        print(json.dumps({"method":"session/update","params":{}}), flush=True)
    if request["method"] == "session/cancel":
        time.sleep(10)
"""
        process = subprocess.Popen([sys.executable, "-u", "-c", fixture], text=True,
                                   stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                   stderr=subprocess.DEVNULL)
        events = queue.Queue()
        received_update = threading.Event()

        def read_events():
            for line in process.stdout:
                events.put(json.loads(line))

        reader = threading.Thread(target=read_events, daemon=True)
        reader.start()

        class ChildTransport:
            sent = []
            def send(self, frame):
                self.sent.append(frame["method"])
                process.stdin.write(json.dumps(frame) + "\n")
                process.stdin.flush()

            def receive(self, timeout):
                try:
                    result = events.get(timeout=timeout)
                except queue.Empty:
                    return None
                received_update.set()
                return result

            def close(self):
                if process.poll() is None:
                    process.kill()
                process.wait(timeout=2)

        child = ChildTransport()
        try:
            with self.assertRaisesRegex(TimeoutError, "interrupted"):
                self.run_prompt(child, cancelled=received_update.is_set)
            self.assertEqual(child.sent, ["session/prompt", "session/cancel"])
            self.assertIsNotNone(process.poll())
            self.assertEqual(self.gate.counts()["acting"]["active"], 0)
        finally:
            child.close()
            reader.join(timeout=2)
            process.stdin.close()
            process.stdout.close()

    def test_post_dispatch_crash_never_retries(self):
        transport = TransportFixture(crash=True)
        with self.assertRaises(EOFError):
            self.run_prompt(transport)
        self.assertEqual(transport.sent, ["session/prompt"])
        self.assertTrue(transport.closed)
        self.assertEqual(self.gate.counts()["acting"]["active"], 0)

