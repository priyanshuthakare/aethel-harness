"""Compose private stdio and the one-turn guard for an isolated test worker."""
from .acp_stdio import PrivateAcpStdio
from src.aethel.acp_turn import guarded_prompt


def dispatch_private(sandbox_argv, env, *, session_id, request_id, prompt, scope, current_scope,
                     gate, deadline, cancelled, initialize):
    """Test entry for a trusted sandbox launcher. Holds no endpoint or credentials.

    initialize performs model-free negotiation and proves the native session's
    ownership. The process is ephemeral until native reuse is qualified.
    """
    with PrivateAcpStdio(sandbox_argv, env) as transport:
        if initialize(transport, scope) != session_id:
            raise ValueError("ACP session does not belong to the private worker")
        return guarded_prompt(transport, session_id, request_id, prompt, scope=scope,
                              current_scope=current_scope, gate=gate, deadline=deadline, cancelled=cancelled)

