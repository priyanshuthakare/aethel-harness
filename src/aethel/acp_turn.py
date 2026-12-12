"""Host-side ACP prompt guard for offline integration. No ordinary backend uses it."""

import time
from dataclasses import dataclass


@dataclass(frozen=True)
class AcpScope:
    project: str
    workspace: str
    workspace_digest: str
    model: str
    profile: str
    policy_digest: str


def guarded_prompt(transport, session_id, request_id, prompt, *, scope, current_scope,
                   gate, deadline, cancelled, on_notification=None, on_dispatch=None):
    """Dispatch one prompt through a private, preconfigured ACP transport.

    The trusted launcher owns the transport, the approved scope and a durable
    one-turn gate. receive(timeout) returns None when no frame arrived. close()
    terminates and reaps the child. No retry is implied by any transport error.
    """
    if scope.profile != "plan" or current_scope() != scope:
        raise ValueError("ACP workspace or authorization changed")
    if cancelled() or time.monotonic() >= deadline:
        raise TimeoutError("ACP turn expired before admission")

    lease, expires = gate.reserve("acting")
    deadline = min(deadline, time.monotonic() + max(0, expires - time.time()))
    outcome = "failed"
    completed = False
    try:
        if cancelled() or time.monotonic() >= deadline:
            outcome = "interrupted" if cancelled() else "timed_out"
            raise TimeoutError("ACP turn stopped before dispatch")

        if on_dispatch is not None:
            on_dispatch()
        transport.send({
            "jsonrpc": "2.0", "id": request_id, "method": "session/prompt",
            "params": {"sessionId": session_id, "prompt": [{"type": "text", "text": prompt}]},
        })
        while True:
            interrupted = cancelled()
            remaining = deadline - time.monotonic()
            if interrupted or remaining <= 0:
                outcome = "interrupted" if interrupted else "timed_out"
                transport.send({"jsonrpc": "2.0", "method": "session/cancel",
                                "params": {"sessionId": session_id}})
                raise TimeoutError("ACP prompt interrupted" if interrupted else "ACP prompt deadline expired")
            frame = transport.receive(min(remaining, 0.05))
            if not isinstance(frame, dict):
                continue
            if "method" in frame:
                if "id" in frame:
                    raise ValueError("Unexpected ACP request from agent")
                if on_notification is not None:
                    on_notification(frame)
                continue
            if frame.get("id") == request_id:
                result = frame.get("result")
                if not isinstance(result, dict) or result.get("stopReason") != "end_turn":
                    raise ValueError("ACP prompt did not complete")
                completed = True
                outcome = "completed"
                return result
    finally:
        try:
            if not completed:
                transport.close()
        finally:
            gate.finish(lease, outcome)

