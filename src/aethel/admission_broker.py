"""Expose only admission and completion over private Linux role sockets."""

import os
import socketserver
import threading
from contextlib import contextmanager

from .session_gate import AdmissionDenied


class _Server(socketserver.ThreadingUnixStreamServer):
    daemon_threads = True
    block_on_close = False

    def __init__(self, path, gate, role, queue_slot):
        self.gate = gate
        self.role = role
        self.queue_slot = queue_slot
        super().__init__(str(path), _Admission)
        path.chmod(0o600)


class _Admission(socketserver.StreamRequestHandler):
    def handle(self):
        held = False
        slot = self.server.queue_slot
        try:
            self.request.settimeout(3)
            if self.rfile.readline(16) != b"start\n":
                return
            if slot is not None:
                held = slot.acquire(timeout=60)
                if not held:
                    self.wfile.write(b"denied\n")
                    return
            try:
                receipt, deadline = self.server.gate.reserve(self.server.role)
            except AdmissionDenied:
                self.wfile.write(b"denied\n")
                return
            self.wfile.write(f"admitted {deadline:.6f}\n".encode())
            self.request.settimeout(720)
            outcome = self.rfile.readline(40).decode("ascii", errors="replace").strip()
            if outcome not in {"completed", "failed", "timed_out", "launch_error", "interrupted"}:
                return
            self.server.gate.finish(receipt, outcome)
            self.wfile.write(b"recorded\n")
        except OSError:
            # Losing contact with the launcher leaves its admission active.
            return
        finally:
            if held:
                slot.release()


@contextmanager
def admission_sockets(directory, gate, *, serialize=False, roles=("acting", "editor")):
    """Keep the database outside the mount shared with the shell wrappers."""
    if os.name != "posix":
        raise ValueError("The protected admission service requires Linux worker sockets")
    servers = []
    queue_slot = threading.Lock() if serialize else None
    try:
        for role in roles:
            path = directory / f"{role}.sock"
            server = _Server(path, gate, role, queue_slot)
            thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
            thread.start()
            servers.append((server, thread, path))
        yield
    finally:
        for server, thread, path in servers:
            server.shutdown()
            server.server_close()
            thread.join(timeout=2)
            path.unlink(missing_ok=True)

