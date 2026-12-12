import os
import socket
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from src.aethel.session_gate import SessionGate


@unittest.skipUnless(os.name == "posix", "Unix role sockets require Linux")
class AdmissionSerializationTests(unittest.TestCase):
    def test_simultaneous_roles_share_one_serial_slot(self):
        from src.aethel.admission_broker import admission_sockets

        def connect(role):
            client = socket.socket(socket.AF_UNIX)
            client.settimeout(3)
            client.connect(str(control / f"{role}.sock"))
            return client

        def editor(queued):
            with connect("editor") as client, client.makefile("rwb") as stream:
                stream.write(b"start\n")
                stream.flush()
                queued.set()
                self.assertTrue(stream.readline(64).startswith(b"admitted "))
                stream.write(b"completed\n")
                stream.flush()
                self.assertEqual(stream.readline(32), b"recorded\n")

        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            control = root / "control"
            control.mkdir()
            gate = SessionGate.create(root / "ledger")
            with admission_sockets(control, gate, serialize=True), ThreadPoolExecutor(1) as pool:
                with connect("acting") as client, client.makefile("rwb") as stream:
                    stream.write(b"start\n")
                    stream.flush()
                    self.assertTrue(stream.readline(64).startswith(b"admitted "))
                    queued = threading.Event()
                    second = pool.submit(editor, queued)
                    self.assertTrue(queued.wait(2))
                    self.assertEqual(gate.counts()["editor"]["issued"], 0)
                    stream.write(b"completed\n")
                    stream.flush()
                    self.assertEqual(stream.readline(32), b"recorded\n")
                second.result(timeout=3)
            self.assertTrue(all(row["issued"] == 1 and row["active"] == 0
                                for row in gate.counts().values()))

