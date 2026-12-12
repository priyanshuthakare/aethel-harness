"""Compose a sandboxed native OpenCode ACP worker with the offline controller.

This module is POSIX-only and has no ordinary routing entry. A trusted launcher
supplies the verified executable, an empty or snapshotted workspace, an
owner-private CLI home and the current sandbox proof. The returned factory
creates one networkless private worker per controller session.
"""

from __future__ import annotations

import json
from pathlib import Path

if __package__:
    from .acp_stdio import PrivateAcpStdio
    from .opencode_runner import OPENCODE_CONFIG, OPENCODE_KEEP_ENV, READ_ONLY_PERMISSION
else:
    from acp_stdio import PrivateAcpStdio
    from opencode_runner import OPENCODE_CONFIG, OPENCODE_KEEP_ENV, READ_ONLY_PERMISSION
from src.aethel.acp_opencode import initialize_opencode_session
from src.aethel.acp_turn import AcpScope


class SandboxedTransport:
    """Close the private child and its sandbox together, exactly once."""

    def __init__(self, box, transport):
        self._box = box
        self._transport = transport
        self._closed = False

    @property
    def process(self):
        return self._transport.process

    def send(self, frame):
        return self._transport.send(frame)

    def receive(self, timeout):
        return self._transport.receive(timeout)

    def stderr_tail(self):
        tail = getattr(self._transport, "stderr_tail", None)
        return tail() if callable(tail) else ""

    def close(self):
        if self._closed:
            return
        self._closed = True
        try:
            self._transport.close()
        finally:
            self._box.close()


def sandbox_env(home, path):
    home = Path(home)
    permission = json.dumps(READ_ONLY_PERMISSION, ensure_ascii=True)
    return {
        "PATH": str(path),
        "HOME": str(home),
        "XDG_CONFIG_HOME": str(home / ".config"),
        "XDG_DATA_HOME": str(home / ".local" / "share"),
        "LANG": "C.UTF-8",
        "OPENCODE_CONFIG_CONTENT": json.dumps(OPENCODE_CONFIG, ensure_ascii=True),
        "OPENCODE_PERMISSION": permission,
    }


def transport_factory(Sandbox, binary, work, home, env, *, probe_absent=(),
                      allow_hosts=(), proxy_url=None, on_stderr=None):
    """Return a zero-argument factory for one sandboxed ``opencode acp`` child."""
    binary = str(Path(binary))
    work = str(Path(work))
    home = str(Path(home))
    absent = [str(Path(path)) for path in probe_absent]
    hosts = list(allow_hosts)

    def factory():
        if hosts and proxy_url:
            box = Sandbox(network="allowlist", allow=hosts, proxy_url=proxy_url,
                          enforce="required", env_allow=[], framework=False, probe_absent=absent)
        else:
            box = Sandbox(network="no-network", enforce="required", env_allow=[],
                          framework=False, probe_absent=absent)
        logging_args = ["--print-logs", "--log-level", "DEBUG"] if on_stderr is not None else []
        try:
            args, child_env = box.wrap(
                [binary, "--pure", *logging_args, "acp", "--cwd", work],
                readable=[work, binary], writable=[home], env=env,
                keep=list(OPENCODE_KEEP_ENV), home=home, chdir=work,
            )
            transport = PrivateAcpStdio(args, child_env, on_stderr=on_stderr)
        except BaseException:
            box.close()
            raise
        return SandboxedTransport(box, transport)

    return factory


def make_initializer(work):
    """Bind initialization to the same resolved workspace the sandbox mounts."""
    expected = str(Path(work).resolve(strict=True))

    def initialize(transport, scope):
        if scope.workspace != expected:
            raise ValueError("ACP scope workspace does not match the private worker")
        return initialize_opencode_session(transport, scope)

    return initialize


def make_scope(project, work, workspace_digest, model, policy_digest):
    workspace = str(Path(work).resolve(strict=True))
    return AcpScope(str(project), workspace, str(workspace_digest), str(model), "plan", str(policy_digest))
