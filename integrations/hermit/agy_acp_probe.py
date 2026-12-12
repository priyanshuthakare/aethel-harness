"""Probe native Antigravity ACP in a disposable, networkless environment."""
import json
import os
import subprocess
import time
from pathlib import Path

from integrations.hermit.acp_stdio import PrivateAcpStdio
from src.aethel.antigravity_profile import context_only_settings, settings_sha256


def _request(transport, number, method, params):
    if method not in {"initialize", "session/new"}:
        raise ValueError("Model-free probe permits initialization and session creation only")
    transport.send({"jsonrpc": "2.0", "id": number, "method": method, "params": params})
    deadline = time.monotonic() + 8
    while (remaining := deadline - time.monotonic()) > 0:
        row = transport.receive(remaining)
        if not isinstance(row, dict):
            continue
        if "method" in row and "id" in row:
            if row["method"] == "session/request_permission":
                transport.send({"jsonrpc": "2.0", "id": row["id"],
                                "result": {"outcome": {"outcome": "cancelled"}}})
            else:
                transport.send({"jsonrpc": "2.0", "id": row["id"],
                                "error": {"code": -32601, "message": "Method not allowed by isolation probe"}})
        elif row.get("id") == number:
            return row
    raise TimeoutError("ACP offline probe timed out")


def probe(Sandbox, binary, root, outer_env):
    from hermit.sandbox import Bind

    work, home = root / "acp-empty-work", root / "acp-ephemeral-home"
    work.mkdir(mode=0o700)
    home.mkdir(mode=0o700)
    data = home / ".gemini/antigravity-cli"
    data.mkdir(mode=0o700, parents=True)
    settings = data / "settings.json"
    settings.write_text(json.dumps(context_only_settings()), encoding="utf-8")
    settings.chmod(0o400)
    dummy = data / "antigravity-oauth-token"
    dummy.write_text("aethel-inert-invalid-oauth-fixture", encoding="utf-8")
    dummy.chmod(0o600)
    env = {**outer_env, "HOME": str(home), "XDG_CONFIG_HOME": str(home / ".config"),
           "XDG_DATA_HOME": str(home / ".local/share")}
    result = {"profile_sha256": settings_sha256(), "model_starts": 0, "native_tools_verified": False}
    box = Sandbox(network="no-network", enforce="required", env_allow=[], framework=False)

    def wrapped(arguments):
        # A nested read-only bind keeps the candidate settings fixed.
        return box.wrap([str(binary), *arguments], readable=[work, binary], writable=[home],
                        env=env, home=home, chdir=work, binds=[Bind(settings, str(settings), False)])

    try:
        args, child_env = box.wrap(["/bin/sh", "-c", 'test ! -w "$1" && test -r "$2"', "probe",
                                    str(settings), str(dummy)], readable=[work], writable=[home],
                                   env=env, home=home, chdir=work,
                                   binds=[Bind(settings, str(settings), False)])
        check = subprocess.run(args, env=child_env, capture_output=True, timeout=12)
        result["settings_read_only_and_dummy_cli_visible"] = check.returncode == 0
        args, child_env = wrapped(["acp", "--help"])
        help_run = subprocess.run(args, env=child_env, capture_output=True, timeout=12)
        result["acp_help"] = help_run.returncode == 0 and b"--stdio" in help_run.stdout + help_run.stderr
        if not result["acp_help"]:
            return result
        for process_per_session in (False, True):
            mode = "worker" if process_per_session else "default"
            args, child_env = wrapped(["acp", "--stdio", "--sandbox", "--disable-telemetry",
                                       "--include-default-customizations=false",
                                       *(["--process-per-session"] if process_per_session else [])])
            try:
                with PrivateAcpStdio(args, child_env) as transport:
                    reply = _request(transport, 1, "initialize", {"protocolVersion": 1, "clientCapabilities": {}})
                    init = reply.get("result") or {}
                    if mode == "default":
                        result["protocol_version"] = init.get("protocolVersion")
                        result["agent_capabilities"] = sorted((init.get("agentCapabilities") or {}).keys())
                        result["auth_method_ids"] = [item.get("id") for item in init.get("authMethods", [])
                                                     if isinstance(item, dict)]
                    if init.get("protocolVersion") == 1:
                        reply = _request(transport, 2, "session/new", {"cwd": str(work), "mcpServers": []})
                        result[f"{mode}_session_created"] = bool((reply.get("result") or {}).get("sessionId"))
                        result[f"{mode}_session_error_code"] = (reply.get("error") or {}).get("code")
                        result[f"{mode}_session_keys"] = sorted((reply.get("result") or {}).keys())
            except (OSError, ValueError, EOFError, TimeoutError) as exc:
                result[f"{mode}_probe_error"] = type(exc).__name__
        return result
    finally:
        box.close()

