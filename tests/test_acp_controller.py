"""Deterministic persistent ACP lifecycle tests. No native agent or model is launched."""

import os
import sys
import tempfile
import time
import unittest
from dataclasses import replace
from pathlib import Path

from src.aethel.acp_controller import AcpSessionController
from src.aethel.acp_turn import AcpScope
from src.aethel.session_gate import SessionGate


class FakeTransport:
    def __init__(self, *, respond=True, crash=False):
        self.sent = []
        self.closed = False
        self.respond = respond
        self.crash = crash
        self._pending = []

    def send(self, frame):
        self.sent.append(frame)
        if frame.get("method") == "session/prompt" and self.respond:
            self._pending.append({"jsonrpc": "2.0", "method": "session/update",
                                  "params": {"sessionId": "owned"}})
            self._pending.append({"jsonrpc": "2.0", "id": frame["id"],
                                  "result": {"stopReason": "end_turn"}})

    def receive(self, timeout):
        if self.crash:
            raise EOFError("fake ACP child exited")
        if self._pending:
            return self._pending.pop(0)
        time.sleep(timeout)
        return None

    def close(self):
        self.closed = True


class AcpSessionControllerTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.gate = SessionGate.create(Path(temp.name) / "ledger", 10,
                                       limits={"acting": 4, "editor": 0})
        self.scope = AcpScope("project", "/isolated/snapshot", "digest", "free/model", "plan", "policy")

    def controller(self, factory, *, idle_ttl=60.0, clock=time.monotonic):
        return AcpSessionController(factory, lambda _transport, _scope: "owned",
                                    scope=self.scope, current_scope=lambda: self.scope,
                                    gate=self.gate, idle_ttl=idle_ttl, clock=clock)

    def execute(self, controller, prompt="fixture", **changes):
        options = {"deadline": time.monotonic() + 2, "cancelled": lambda: False}
        options.update(changes)
        return controller.execute_turn(prompt, **options)

    def test_completed_turns_reuse_one_private_session(self):
        transports = []

        def factory():
            transport = FakeTransport()
            transports.append(transport)
            return transport

        controller = self.controller(factory)
        self.assertEqual(self.execute(controller, "one")["stopReason"], "end_turn")
        self.assertEqual(self.execute(controller, "two")["stopReason"], "end_turn")
        self.assertEqual(len(transports), 1)
        self.assertFalse(transports[0].closed)
        self.assertEqual([frame["method"] for frame in transports[0].sent],
                         ["session/prompt", "session/prompt"])
        self.assertEqual(self.gate.completed_counts()["acting"], 2)
        self.assertEqual(self.gate.counts()["acting"]["active"], 0)
        controller.close()
        self.assertTrue(transports[0].closed)

    def test_ensure_session_reuses_one_worker_without_dispatch(self):
        transports = []

        def factory():
            transport = FakeTransport()
            transports.append(transport)
            return transport

        controller = self.controller(factory)
        self.assertEqual(controller.ensure_session(), "owned")
        self.assertEqual(controller.ensure_session(), "owned")
        self.assertEqual(len(transports), 1)
        self.assertEqual(transports[0].sent, [])
        self.assertEqual(self.gate.counts()["acting"]["active"], 0)
        controller.close()

    def test_scope_change_invalidates_before_reuse(self):
        transports = []
        holder = [self.scope]

        def factory():
            transport = FakeTransport()
            transports.append(transport)
            return transport

        controller = AcpSessionController(
            factory, lambda _transport, _scope: "owned", scope=self.scope,
            current_scope=lambda: holder[0], gate=self.gate,
        )
        self.execute(controller)
        self.execute(controller)
        self.assertEqual(len(transports), 1)
        holder[0] = replace(self.scope, workspace_digest="changed")
        controller.rebind(holder[0])
        self.execute(controller)
        self.assertEqual(len(transports), 2)
        self.assertTrue(transports[0].closed)
        self.assertFalse(transports[1].closed)

    def test_workspace_invalidation_during_turn_closes_worker(self):
        transports = []
        holder = [self.scope]

        def factory():
            transport = FakeTransport()
            transports.append(transport)
            return transport

        controller = AcpSessionController(
            factory, lambda _transport, _scope: "owned", scope=self.scope,
            current_scope=lambda: holder[0], gate=self.gate,
        )
        self.execute(controller)
        holder[0] = replace(self.scope, workspace_digest="changed")
        with self.assertRaises(ValueError):
            self.execute(controller)
        self.assertTrue(transports[0].closed)
        self.assertEqual(self.gate.counts()["acting"]["active"], 0)

    def test_active_cancel_and_deadline_close_and_release(self):
        transports = []

        def factory():
            transport = FakeTransport(respond=False)
            transports.append(transport)
            return transport

        controller = self.controller(factory)
        should_cancel = lambda: bool(transports and any(
            frame.get("method") == "session/prompt" for frame in transports[0].sent))
        with self.assertRaisesRegex(TimeoutError, "interrupted"):
            self.execute(controller, cancelled=should_cancel)
        self.assertEqual([frame["method"] for frame in transports[0].sent],
                         ["session/prompt", "session/cancel"])
        self.assertTrue(transports[0].closed)
        self.assertEqual(self.gate.counts()["acting"]["active"], 0)

        transports.clear()
        controller2 = self.controller(lambda: transports.append(FakeTransport(respond=False)) or transports[-1])
        with self.assertRaises(TimeoutError):
            self.execute(controller2, deadline=time.monotonic() + 0.3)
        self.assertEqual(transports[-1].sent[-1]["method"], "session/cancel")
        self.assertTrue(transports[-1].closed)
        self.assertEqual(self.gate.counts()["acting"]["active"], 0)

    def test_post_dispatch_crash_never_retries(self):
        transports = []

        def factory():
            transport = FakeTransport(crash=True)
            transports.append(transport)
            return transport

        controller = self.controller(factory)
        with self.assertRaises(EOFError):
            self.execute(controller)
        self.assertEqual(len(transports), 1)
        self.assertEqual([frame["method"] for frame in transports[0].sent], ["session/prompt"])
        self.assertTrue(transports[0].closed)
        self.assertEqual(self.gate.counts()["acting"]["active"], 0)

    def test_idle_cleanup_closes_and_next_turn_reinitializes(self):
        transports = []
        now = [100.0]

        def factory():
            transport = FakeTransport()
            transports.append(transport)
            return transport

        controller = self.controller(factory, idle_ttl=5.0, clock=lambda: now[0])
        self.execute(controller)
        self.assertTrue(controller.alive)
        now[0] += 10.0
        controller.reap_idle()
        self.assertTrue(transports[0].closed)
        self.assertFalse(controller.alive)
        self.execute(controller)
        self.assertEqual(len(transports), 2)
        self.assertFalse(transports[1].closed)


@unittest.skipUnless(os.name == "posix", "POSIX private ACP transport")
class AcpControllerProcessTests(unittest.TestCase):
    def test_real_worker_reuses_session_and_reaps_on_close(self):
        from integrations.hermit.acp_stdio import PrivateAcpStdio

        code = """
import json, sys
turn = 0
for line in sys.stdin:
    request = json.loads(line)
    method = request.get("method")
    if method == "session/new":
        result = {"sessionId": "owned"}
    elif method == "session/prompt":
        turn += 1
        print(json.dumps({"method": "session/update", "params": {"sessionId": "owned"}}), flush=True)
        result = {"stopReason": "end_turn", "turn": turn}
    elif method == "session/cancel":
        continue
    else:
        result = {}
    print(json.dumps({"jsonrpc": "2.0", "id": request.get("id"), "result": result}), flush=True)
"""
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        gate = SessionGate.create(Path(temp.name) / "ledger", 10,
                                  limits={"acting": 4, "editor": 0})
        scope = AcpScope("project", temp.name, "digest", "free/model", "plan", "policy")
        transports = []

        def factory():
            transport = PrivateAcpStdio([sys.executable, "-u", "-c", code], {})
            transports.append(transport)
            return transport

        def initialize(transport, _scope):
            transport.send({"jsonrpc": "2.0", "id": "init", "method": "session/new",
                            "params": {"cwd": scope.workspace, "mcpServers": []}})
            frame = transport.receive(2)
            if not isinstance(frame, dict) or not isinstance(frame.get("result"), dict):
                raise ValueError("fixture session was not created")
            return frame["result"]["sessionId"]

        controller = AcpSessionController(
            factory, initialize, scope=scope, current_scope=lambda: scope,
            gate=gate, idle_ttl=60,
        )
        first = controller.execute_turn("one", deadline=time.monotonic() + 3, cancelled=lambda: False)
        second = controller.execute_turn("two", deadline=time.monotonic() + 3, cancelled=lambda: False)
        self.assertEqual((first["turn"], second["turn"]), (1, 2))
        self.assertEqual(len(transports), 1)
        self.assertIsNone(transports[0].process.poll())
        self.assertEqual(gate.completed_counts()["acting"], 2)
        controller.close()
        self.assertIsNotNone(transports[0].process.poll())
        self.assertEqual(gate.counts()["acting"]["active"], 0)
