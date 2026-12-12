"""Model-free tests for the offline OpenCode ACP binding. No native model runs."""

import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path

from src.aethel.acp_opencode import initialize_opencode_session
from src.aethel.acp_turn import AcpScope


class FakeTransport:
    def __init__(self, responder):
        self.responder = responder
        self.sent = []
        self._pending = []

    def send(self, frame):
        self.sent.append(frame)
        for reply in self.responder(frame) or ():
            self._pending.append(reply)

    def receive(self, timeout):
        if self._pending:
            return self._pending.pop(0)
        time.sleep(min(timeout, 0.002))
        return None

    def close(self):
        pass


def session_scope(workspace="/isolated/snapshot", model="opencode/free-model"):
    return AcpScope("project", workspace, "digest", model, "plan", "policy")


def responder(frame):
    method = frame["method"]
    if method == "initialize":
        return [{"jsonrpc": "2.0", "id": frame["id"], "result": {"protocolVersion": 1}}]
    if method == "session/new":
        return [{"jsonrpc": "2.0", "id": frame["id"], "result": {"sessionId": "owned"}}]
    if method == "session/set_config_option":
        key, value = frame["params"]["configId"], frame["params"]["value"]
        return [{"jsonrpc": "2.0", "id": frame["id"], "result": {"configOptions": [
            {"id": key, "currentValue": value},
        ]}}]
    raise AssertionError(f"unexpected method {method}")


class OpenCodeInitializationTests(unittest.TestCase):
    def test_session_is_created_and_configured_without_a_prompt(self):
        transport = FakeTransport(responder)
        session = initialize_opencode_session(transport, session_scope())
        self.assertEqual(session, "owned")
        self.assertEqual([frame["method"] for frame in transport.sent],
                         ["initialize", "session/new", "session/set_config_option",
                          "session/set_config_option"])
        self.assertEqual(transport.sent[1]["params"],
                         {"cwd": "/isolated/snapshot", "mcpServers": []})
        self.assertEqual(transport.sent[2]["params"]["configId"], "mode")
        self.assertEqual(transport.sent[2]["params"]["value"], "plan")
        self.assertEqual(transport.sent[3]["params"]["configId"], "model")
        self.assertEqual(transport.sent[3]["params"]["value"], "opencode/free-model")
        self.assertNotIn("session/prompt", [frame["method"] for frame in transport.sent])

    def test_notifications_are_ignored_during_negotiation(self):
        def noisy(frame):
            replies = responder(frame)
            if frame["method"] == "session/new":
                return [{"jsonrpc": "2.0", "method": "session/update",
                         "params": {"sessionId": "unowned"}}] + replies
            return replies

        transport = FakeTransport(noisy)
        self.assertEqual(initialize_opencode_session(transport, session_scope()), "owned")

    def test_protocol_mismatch_fails_closed(self):
        transport = FakeTransport(lambda frame: [
            {"jsonrpc": "2.0", "id": frame["id"], "result": {"protocolVersion": 2}}
        ])
        with self.assertRaisesRegex(ValueError, "protocol version 1"):
            initialize_opencode_session(transport, session_scope())

    def test_missing_session_fails_closed(self):
        transport = FakeTransport(lambda frame: [
            {"jsonrpc": "2.0", "id": frame["id"], "result": {"sessionId": ""}}
            if frame["method"] == "session/new" else responder(frame)[0]
        ])
        with self.assertRaisesRegex(ValueError, "owned session"):
            initialize_opencode_session(transport, session_scope())

    def test_unconfirmed_model_fails_closed(self):
        def wrong(frame):
            if frame["method"] == "session/set_config_option" and frame["params"]["configId"] == "model":
                return [{"jsonrpc": "2.0", "id": frame["id"], "result": {"configOptions": [
                    {"id": "model", "currentValue": "other/model"},
                ]}}]
            return responder(frame)

        with self.assertRaisesRegex(ValueError, "model selection"):
            initialize_opencode_session(FakeTransport(wrong), session_scope())

    def test_error_response_fails_closed(self):
        transport = FakeTransport(lambda frame: [
            {"jsonrpc": "2.0", "id": frame["id"], "error": {"code": -32000}}
        ])
        with self.assertRaisesRegex(ValueError, "failed with error"):
            initialize_opencode_session(transport, session_scope())

    def test_unexpected_agent_request_fails_closed(self):
        transport = FakeTransport(lambda frame: [
            {"jsonrpc": "2.0", "id": "agent", "method": "session/request_permission"}
        ])
        with self.assertRaisesRegex(ValueError, "Unexpected ACP request"):
            initialize_opencode_session(transport, session_scope())

    def test_non_plan_scope_is_rejected(self):
        scope = AcpScope("project", "/isolated/snapshot", "digest", "model", "build", "policy")
        with self.assertRaisesRegex(ValueError, "Plan profile"):
            initialize_opencode_session(FakeTransport(responder), scope)

    def test_initialization_deadline_is_enforced(self):
        transport = FakeTransport(lambda frame: [])
        with self.assertRaises(TimeoutError):
            initialize_opencode_session(transport, session_scope(), timeout=0.01)


@unittest.skipUnless(os.name == "posix", "POSIX sandboxed ACP transport")
class SandboxedTransportTests(unittest.TestCase):
    worker = r"""
import json, sys
for line in sys.stdin:
    request = json.loads(line)
    method = request.get("method")
    if method == "initialize":
        result = {"protocolVersion": 1}
    elif method == "session/new":
        result = {"sessionId": "owned"}
    elif method == "session/set_config_option":
        result = {"configOptions": [{"id": request["params"]["configId"],
                                     "currentValue": request["params"]["value"]}]}
    else:
        result = {}
    print(json.dumps({"jsonrpc": "2.0", "id": request["id"], "result": result}), flush=True)
"""

    def test_factory_creates_one_worker_and_closes_its_sandbox(self):
        hermit = str(Path(__file__).resolve().parents[1] / "integrations" / "hermit")
        if hermit not in sys.path:
            sys.path.insert(0, hermit)
        from integrations.hermit.acp_opencode import make_initializer, transport_factory

        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        work, home = root / "work", root / "home"
        work.mkdir(mode=0o700)
        home.mkdir(mode=0o700)
        binary = root / "fake-opencode"
        binary.write_text(f"#!{sys.executable}\n" + self.worker, encoding="utf-8")
        binary.chmod(0o500)

        boxes = []

        class Box:
            def __init__(self, **_options):
                self.closed = False
                boxes.append(self)

            def wrap(self, command, **_options):
                return command, dict(os.environ)

            def close(self):
                self.closed = True

        factory = transport_factory(Box, binary, work, home, {}, probe_absent=[root / "secret"])
        transport = factory()
        scope = session_scope(str(work.resolve()), "opencode/free-model")
        self.assertEqual(make_initializer(work)(transport, scope), "owned")
        self.assertIsNone(transport.process.poll())
        transport.close()
        self.assertTrue(transport._closed)
        self.assertTrue(boxes[0].closed)
        self.assertIsNotNone(transport.process.poll())

    def test_initializer_rejects_a_different_workspace(self):
        hermit = str(Path(__file__).resolve().parents[1] / "integrations" / "hermit")
        if hermit not in sys.path:
            sys.path.insert(0, hermit)
        from integrations.hermit.acp_opencode import make_initializer

        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        work = Path(temp.name)
        with self.assertRaisesRegex(ValueError, "does not match"):
            make_initializer(work)(object(), session_scope("/elsewhere"))


if __name__ == "__main__":
    unittest.main()
