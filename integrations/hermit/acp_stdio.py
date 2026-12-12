"""Private ACP pipes for an already sandboxed POSIX child. Ordinary routing does not use this."""
from collections import deque
import json
import os
import select
import signal
import subprocess
import threading
import time


class PrivateAcpStdio:
    def __init__(self, sandbox_argv, env, *, on_stderr=None):
        self.process = subprocess.Popen(sandbox_argv, env=env, stdin=subprocess.PIPE,
                                        stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                        start_new_session=True)
        self._input = self.process.stdin.fileno()
        self._output = self.process.stdout.fileno()
        os.set_blocking(self._input, False)
        os.set_blocking(self._output, False)
        self._pending = bytearray()
        self._on_stderr = on_stderr
        self._stderr_lock = threading.Lock()
        self._stderr_lines: deque[str] = deque(maxlen=32)
        self._stderr_thread = threading.Thread(target=self._drain_stderr, daemon=True)
        self._stderr_thread.start()

    def _drain_stderr(self):
        pipe = self.process.stderr
        if pipe is None:
            return
        try:
            for raw in iter(lambda: pipe.readline(1 << 16), b""):
                if self._on_stderr is not None:
                    self._on_stderr(raw)
                    continue
                text = raw.decode("utf-8", errors="replace").rstrip("\r\n")
                if text:
                    with self._stderr_lock:
                        self._stderr_lines.append(text[:300])
        except (OSError, ValueError):
            pass

    def stderr_tail(self) -> str:
        with self._stderr_lock:
            return "\n".join(self._stderr_lines)[-2048:]

    def send(self, frame):
        data = (json.dumps(frame, ensure_ascii=True) + "\n").encode()
        if len(data) > 65536:
            raise ValueError("ACP frame exceeds private transport limit")
        deadline = time.monotonic() + 0.2
        while data:
            if not select.select([], [self._input], [], max(0, deadline - time.monotonic()))[1]:
                raise TimeoutError("ACP child did not accept frame")
            data = data[os.write(self._input, data):]

    def receive(self, timeout):
        deadline = time.monotonic() + timeout
        while True:
            end = self._pending.find(b"\n")
            if end >= 0:
                frame = self._pending[:end]
                del self._pending[:end + 1]
                return json.loads(frame)
            if not select.select([self._output], [], [], max(0, deadline - time.monotonic()))[0]:
                return None
            chunk = os.read(self._output, 65536)
            if not chunk:
                raise EOFError("ACP child closed its output")
            self._pending.extend(chunk)
            if len(self._pending) > 1024 * 1024:
                raise ValueError("ACP response exceeds private transport limit")

    def __enter__(self):
        return self

    def __exit__(self, *_exc):
        self.close()

    def close(self):
        try:
            try:
                if self.process.poll() is None:
                    os.killpg(self.process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            self.process.wait(timeout=3)
        finally:
            self.process.stdin.close()
            self.process.stdout.close()
            if self.process.stderr is not None:
                self.process.stderr.close()
            self._stderr_thread.join(timeout=0.5)

