"""Inspect the pinned Codex configuration and run its local sandbox without a turn."""

import json
import queue
import subprocess
import threading
import time


def check_exec_policy(codex, options, workspace, env, command, deadline, *, read_only=False):
    # The probe uses stdio and sends no thread/start or turn/start request.
    args = [str(codex), "app-server", "-c", 'approval_policy="never"', *options]
    process = subprocess.Popen(args, cwd=workspace, env=env, stdin=subprocess.PIPE,
                               stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                               text=True, encoding="utf-8")
    received = queue.Queue()

    def read():
        for line in process.stdout:
            try:
                received.put(json.loads(line))
            except ValueError:
                continue
        received.put(None)

    reader = threading.Thread(target=read, daemon=True)
    reader.start()

    def send(method, params=None, identifier=None):
        message = {"method": method}
        if params is not None:
            message["params"] = params
        if identifier is not None:
            message["id"] = identifier
        process.stdin.write(json.dumps(message) + "\n")
        process.stdin.flush()

    def request(method, params, identifier):
        send(method, params, identifier)
        stop = min(deadline, time.monotonic() + 5)
        while (remaining := stop - time.monotonic()) > 0:
            try:
                reply = received.get(timeout=remaining)
            except queue.Empty:
                break
            if reply is None:
                raise ValueError(f"Codex control plane closed during {method}")
            if isinstance(reply, dict) and reply.get("id") == identifier:
                if "result" in reply:
                    return reply["result"]
                code = reply.get("error", {}).get("code")
                raise ValueError(f"Codex control plane rejected {method} ({code})")
        raise ValueError(f"Codex control plane timed out during {method}")

    try:
        request("initialize", {"clientInfo": {"name": "aethel-guard", "version": "0.1"}}, 1)
        send("initialized")
        config = request("config/read", {"cwd": str(workspace), "includeLayers": False}, 2)["config"]
        expected = {
            "model_provider": "openai",
            "approval_policy": "never",
            "default_permissions": "aethel-probe",
            "forced_login_method": "chatgpt",
            "cli_auth_credentials_store": "file",
            "web_search": "disabled",
            "check_for_update_on_startup": False,
        }
        mismatches = [key for key, value in expected.items() if config.get(key) != value]
        if mismatches:
            raise ValueError(f"Codex did not resolve the guarded config fields: {', '.join(mismatches)}")
        executed = request("command/exec", {
            "command": command, "cwd": str(workspace), "outputBytesCap": 4096, "timeoutMs": 3000,
        }, 3)
        if executed["exitCode"]:
            raise ValueError("Codex's local command rejected the profile probe")
        report = json.loads(executed["stdout"])
        if (not report["workspace_read"] or report["workspace_write"] == read_only
                or not report["host_loopback_denied"] or not all(report["protected"].values())):
            raise ValueError(f"Codex's resolved default profile failed: {report}")
        return {"configuration": "verified", "command_profile": report}
    finally:
        if process.poll() is None:
            process.kill()
        process.wait(timeout=5)
        reader.join(timeout=2)
        process.stdin.close()
        process.stdout.close()

