"""Native OpenCode ACP session initialization. This module is not an ordinary route.

The trusted launcher owns the sandbox, the private transport and the approved
scope. This code performs model-free negotiation, creates one session, selects
Plan mode and the approved model, and returns the owned session id. It never
sends a prompt.
"""

from __future__ import annotations

import time
import uuid


def _rpc(transport, method, params, *, timeout, clock):
    request_id = f"aethel-{method.replace('/', '-')}-{uuid.uuid4().hex[:12]}"
    transport.send({"jsonrpc": "2.0", "id": request_id, "method": method, "params": params})
    deadline = clock() + timeout
    while True:
        remaining = deadline - clock()
        if remaining <= 0:
            raise TimeoutError(f"ACP {method} deadline expired")
        frame = transport.receive(min(remaining, 0.05))
        if not isinstance(frame, dict):
            continue
        if "method" in frame:
            if "id" in frame:
                raise ValueError("Unexpected ACP request from agent during initialization")
            continue
        if frame.get("id") != request_id:
            continue
        if "error" in frame:
            error = frame.get("error")
            code = error.get("code") if isinstance(error, dict) else None
            raise ValueError(f"ACP {method} failed with error {code!r}")
        result = frame.get("result")
        if not isinstance(result, dict):
            raise ValueError(f"ACP {method} returned an invalid result")
        return result


def _select(transport, session_id, key, value, *, timeout, clock):
    result = _rpc(
        transport, "session/set_config_option",
        {"sessionId": session_id, "configId": key, "value": value},
        timeout=timeout, clock=clock,
    )
    options = result.get("configOptions")
    if not isinstance(options, list):
        raise ValueError(f"ACP {key} selection returned no options")
    current = next((option.get("currentValue") for option in options
                    if isinstance(option, dict) and option.get("id") == key), None)
    if current != value:
        raise ValueError(f"ACP {key} selection was not confirmed")


def initialize_opencode_session(transport, scope, *, timeout=12.0, clock=time.monotonic):
    """Negotiate one Plan-mode session and prove its ownership without a prompt."""
    if scope.profile != "plan":
        raise ValueError("OpenCode ACP requires the Plan profile")
    if not scope.workspace or not scope.model:
        raise ValueError("OpenCode ACP requires a workspace and an approved model")
    if timeout <= 0:
        raise ValueError("ACP initialization timeout must be positive")

    handshake = _rpc(
        transport, "initialize", {"protocolVersion": 1, "clientCapabilities": {}},
        timeout=timeout, clock=clock,
    )
    if handshake.get("protocolVersion") != 1:
        raise ValueError("OpenCode ACP did not negotiate protocol version 1")

    session = _rpc(
        transport, "session/new", {"cwd": scope.workspace, "mcpServers": []},
        timeout=timeout, clock=clock,
    )
    session_id = session.get("sessionId")
    if not isinstance(session_id, str) or not session_id:
        raise ValueError("OpenCode ACP did not return an owned session")

    _select(transport, session_id, "mode", "plan", timeout=timeout, clock=clock)
    _select(transport, session_id, "model", scope.model, timeout=timeout, clock=clock)
    return session_id
