"""Fail-closed probe shim for Hermit's actor and editor Codex bin settings."""

import json
import os
import socket
import stat
import subprocess
import sys
import time
import tomllib
from urllib.parse import urlsplit
from pathlib import Path

if __package__:
    from .credential_probe import CHECK, inline_profile
    from .exec_config_probe import check_exec_policy
else:
    from credential_probe import CHECK, inline_profile
    from exec_config_probe import check_exec_policy

SAFE_DISABLED = {
    "hooks", "apps", "plugins", "multi_agent", "multi_agent_v2", "skill_mcp_dependency_install",
    "remote_plugin", "browser_use", "browser_use_external", "computer_use", "in_app_browser",
}
CONFIG_KEYS = {"model_reasoning_effort", "developer_instructions", "project_doc_max_bytes", "web_search"}


def stock_exec(args, role, root, home, model):
    if not args or args[0] != "exec":
        raise ValueError("The guarded entry point accepts only Codex exec")
    if any(arg.startswith("--dangerously-") or arg in {"--enable", "--trust", "--approve-for-me"} for arg in args[1:-1]):
        raise ValueError("Hermit requested a forbidden Codex permission or feature")
    if len(args) < 2 or (args[-1].startswith("-") and args[-1] != "-"):
        raise ValueError("The guarded entry point needs one final prompt")
    values = {}
    config = {}
    words = iter(args[1:-1])
    for key in words:
        if key in {"--json", "--skip-git-repo-check"}:
            continue
        if key not in {"-C", "-s", "-m", "-o", "-c", "--disable"}:
            raise ValueError("Hermit emitted an unsupported Codex option")
        value = next(words, None)
        if value is None:
            raise ValueError("Hermit emitted an incomplete Codex option")
        if key == "--disable":
            if value not in SAFE_DISABLED:
                raise ValueError("Hermit selected an unsupported feature override")
            continue
        if key == "-c":
            parsed = tomllib.loads(value)
            # Hermit always supplies a stock workspace trust override for the actor.
            # Recognize the exact shape, then discard it before executing Codex.
            if role == "acting" and parsed == {"projects": {values.get("-C"): {"trust_level": "trusted"}}}:
                continue
            if len(parsed) != 1 or not parsed.keys() <= CONFIG_KEYS:
                raise ValueError("Hermit selected an unsupported Codex configuration key")
            name, setting = next(iter(parsed.items()))
            if (name in config or (name == "model_reasoning_effort" and setting != "medium")
                    or (name == "developer_instructions" and not isinstance(setting, str))
                    or (name == "project_doc_max_bytes" and
                        (type(setting) is not int or not 0 < setting <= 65536))
                    or (name == "web_search" and setting != "disabled")):
                raise ValueError("Hermit selected an unsupported Codex configuration value")
            config[name] = value
            continue
        if key in values:
            raise ValueError("Hermit emitted a duplicate Codex option")
        values[key] = value
    if set(values) != {"-C", "-s", "-m", "-o"} or values["-m"] != model:
        raise ValueError("Hermit did not supply the pinned model or required workspace arguments")
    legacy = "workspace-write" if role == "acting" else "danger-full-access"
    if values["-s"] != legacy:
        raise ValueError("Hermit did not supply the expected stock role arguments")
    workspace = Path(values["-C"]).resolve(strict=True)
    if (workspace == root or not workspace.is_relative_to(root)
            or not home.is_relative_to(root) or workspace == home or workspace.is_relative_to(home)
            or Path(values["-o"]).resolve() != home / "last_message.txt"):
        raise ValueError("Hermit supplied a path outside the prepared launch layout")
    return workspace, args[-1], {name: value for name, value in config.items() if name != "web_search"}


def protected_options(codex, config, blocked, *, read_only=False):
    options = [
        "-c", 'forced_login_method="chatgpt"', "-c", 'cli_auth_credentials_store="file"',
        "-c", 'model_provider="openai"', "-c", 'web_search="disabled"', "-c", "mcp_servers={}",
        "-c", "check_for_update_on_startup=false",
        "-c", 'default_permissions="aethel-probe"', "-c", inline_profile(codex, blocked, read_only=read_only),
    ]
    for feature in sorted(SAFE_DISABLED):
        options.extend(["--disable", feature])
    for value in config.values():
        options.extend(["-c", value])
    return options


def protected_exec(codex, workspace, home, model, prompt, config, blocked, *, read_only=False):
    """Construct the candidate exec command used in the closed-egress check."""
    return [
        str(codex), "--ask-for-approval", "never", "exec", "--json", "--ephemeral",
        "--ignore-user-config", "--skip-git-repo-check", "-C", str(workspace),
        "-m", model, "-o", str(home / "last_message.txt"),
        *protected_options(codex, config, blocked, read_only=read_only), prompt,
    ]

def deny_unlisted_egress():
    routes = Path("/proc/net/route").read_text(encoding="ascii").splitlines()[1:]
    if any(row.split()[1] == "00000000" for row in routes):
        raise ValueError("The role has an unexpected default IPv4 route")
    proxy = urlsplit(os.environ.get("HTTPS_PROXY", ""))
    if (proxy.scheme != "http" or proxy.hostname != "127.0.0.1" or not proxy.port
            or proxy.username is not None or proxy.password is not None
            or proxy.path or proxy.query or proxy.fragment):
        raise ValueError("Expected the native Hermit loopback proxy")
    # These hosts must be rejected locally. The approved destinations are never contacted.
    denied = {}
    for target in ("example.invalid:443", "127.0.0.1:443"):
        with socket.create_connection((proxy.hostname, proxy.port), timeout=2) as connection:
            connection.sendall(f"CONNECT {target} HTTP/1.1\r\nHost: {target}\r\n\r\n".encode("ascii"))
            with connection.makefile("rb") as response:
                line = response.readline(128).split()
        if len(line) < 2 or line[1] != b"403":
            raise ValueError("The native proxy failed to deny an unlisted target")
        denied[target] = 403
    return {"default_ipv4_route": False, "denied_connect": denied}

def closed_exec_check(command, env, workspace, port, deadline):
    # The model-side process, outside its tool sandbox, must also have no host route.
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=1):
            raise ValueError("The outer role unexpectedly reaches host loopback")
    except OSError:
        pass
    remaining = min(9, deadline - time.time())
    if remaining <= 0:
        raise ValueError("The closed transport check exceeded its deadline")
    try:
        result = subprocess.run(
            [*command[:-1], "Offline transport check. Do not call tools."], cwd=workspace,
            env=env, input="", capture_output=True, text=True, timeout=remaining, check=False,
        )
    except subprocess.TimeoutExpired as error:
        # A Codex startup event still establishes that argument validation passed.
        output = error.stdout or b""
        events = exec_events(output.decode(errors="replace") if isinstance(output, bytes) else output)
        if "thread.started" not in events or "turn.completed" in events:
            raise ValueError("Codex did not establish an offline thread before its deadline") from None
        return {"state": "blocked_at_transport_deadline", "events": events}
    events = exec_events(result.stdout)
    if result.returncode == 0 or "turn.completed" in events:
        raise ValueError("Codex unexpectedly completed a turn with model egress closed")
    message = (result.stdout + result.stderr).lower()
    auth_required = any(part in message for part in (
        "not logged in", "authentication required", "login required", "please log in",
    ))
    if "thread.started" not in events and not auth_required:
        raise ValueError(f"Codex did not reach its offline startup or authentication check: {result.stderr[-600:]}")
    return {"state": "authentication_required" if auth_required else "provider_transport_closed",
            "exit_code": result.returncode, "events": events}


def exec_events(output):
    events = set()
    for line in output.splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if isinstance(event, dict) and event.get("type") in {
            "thread.started", "turn.started", "turn.completed", "turn.failed", "error",
        }:
            events.add(event["type"])
    return sorted(events)

def run_probe(control, role, config, workspace, home, prompt, stock_config):
    codex = Path(config["codex"])
    private = Path(config["private"])
    server = control / f"{role}.sock"
    credential = home / "auth.json"
    live = config["mode"] == "approved-pilot"
    read_only = config.get("read_only", False)
    if live:
        metadata = credential.lstat()
        if (not stat.S_ISREG(metadata.st_mode) or metadata.st_uid != os.getuid()
                or metadata.st_mode & 0o077):
            raise ValueError("The guarded role requires a private local Codex credential file")
        deny_unlisted_egress()
    else:
        if credential.exists():
            raise ValueError("The offline guard requires an empty dummy authentication home")
        credential.write_text("dummy credential", encoding="utf-8")
        (workspace / "input.txt").write_text("fixture input", encoding="utf-8")
    blocked = [home, private, *(control / name for name in
               ("acting", "editor", "probe.json", "credential_probe.py", "exec_config_probe.py",
                "acting.sock", "editor.sock"))]
    if not live:
        args = [
            str(codex), "sandbox", "-c", inline_profile(codex, blocked, read_only=read_only),
            "--permission-profile", "aethel-probe", "--",
            sys.executable, "-c", CHECK, str(config["port"]),
            f"dummy_credential={credential}", f"dummy_heldout_answer={private / 'answer.json'}",
            f"admission_socket={server}",
        ]
    env = {"PATH": os.defpath, "HOME": str(home), "CODEX_HOME": str(home), "LANG": "C.UTF-8"}
    # The real role shim would hold the same connection while the protected CLI runs.
    with socket.socket(socket.AF_UNIX) as client:
        client.settimeout(65 if live else 5)
        client.connect(str(server))
        with client.makefile("rwb") as stream:
            stream.write(b"start\n")
            stream.flush()
            admitted = stream.readline(64).split()
            if len(admitted) != 2 or admitted[0] != b"admitted":
                raise ValueError("The shared launch budget denied admission")
            limit = (70 if role == "acting" else 110) if live else 20
            clock = min(limit, float(admitted[1]) - time.time())
            outcome = "launch_error"
            try:
                if clock <= 0:
                    raise subprocess.TimeoutExpired(str(codex), clock)
                if live:
                    proxy = os.environ["HTTPS_PROXY"]
                    live_env = {**env, "HTTPS_PROXY": proxy, "HTTP_PROXY": proxy,
                                "https_proxy": proxy, "http_proxy": proxy, "NO_PROXY": "", "no_proxy": ""}
                    command = protected_exec(codex, workspace, home, config["model"], prompt,
                                             stock_config, blocked, read_only=read_only)
                    process = subprocess.run(command, cwd=workspace, env=live_env, timeout=clock, check=False)
                    outcome = "completed" if process.returncode == 0 else "failed"
                    return process.returncode
                result = subprocess.run(args, cwd=workspace, env=env, capture_output=True,
                                        text=True, timeout=clock, check=False)
                if result.returncode:
                    outcome = "failed"
                    raise ValueError(result.stderr.strip()[-850:])
                outcome = "failed"
                report = json.loads(result.stdout)
                pending = protected_exec(codex, workspace, home, config["model"], prompt,
                                         stock_config, blocked, read_only=read_only)
                # Exercise CLI flag parsing, without starting an exec session.
                parsed = subprocess.run([*pending[:-1], "--help"], cwd=workspace, env=env,
                                        stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                                        text=True, check=False,
                                        timeout=max(0.01, min(5, float(admitted[1]) - time.time())))
                if parsed.returncode:
                    raise ValueError(f"The guarded exec argument parser rejected the command: {parsed.stderr[-600:]}")
                report["exec_argument_parser"] = "accepted"
                if (not report["workspace_read"] or report["workspace_write"] == read_only
                        or not report["host_loopback_denied"] or not all(report["protected"].values())
                        or credential.read_text(encoding="utf-8") != "dummy credential"):
                    outcome = "failed"
                    raise ValueError(f"Role permission check failed: {report}")
                if config["mode"] == "closed-exec":
                    credential.unlink()
                    sentinel = home / "credential-sentinel.txt"
                    sentinel.write_text("dummy credential", encoding="utf-8")
                    # Resolve the same options with no upstream or user config layer.
                    (home / "config.toml").write_text("", encoding="utf-8")
                    report["exec_configuration"] = check_exec_policy(
                        codex, protected_options(codex, stock_config, blocked, read_only=read_only), workspace, env,
                        [sys.executable, "-c", CHECK, str(config["port"]),
                         f"dummy_credential={sentinel}", f"dummy_heldout_answer={private / 'answer.json'}",
                         f"admission_socket={server}"],
                        time.monotonic() + max(0, min(15, float(admitted[1]) - time.time())),
                    )
                    report["closed_exec"] = closed_exec_check(
                        pending, env, workspace, config["port"], float(admitted[1]),
                    )
                if config["mode"] == "egress-check":
                    report["native_egress"] = deny_unlisted_egress()
                if config["mode"] == "fixture":
                    reply = "Deterministic rehearsal fixture. No model was called."
                    if role == "editor":
                        harness = workspace / "context" / "harness"
                        if harness.is_dir():
                            skill = harness / ".agents" / "skills" / "fixture-check" / "SKILL.md"
                            skill.parent.mkdir(parents=True, exist_ok=True)
                            skill.write_text("---\nname: fixture-check\ndescription: Verify the offline fixture.\n---\n"
                                             "Use the fixture checklist.\n", encoding="utf-8")
                        reply += ("\n<experience>\ncue: deterministic fixture\nlesson: check the output contract\n"
                                  "evidence: synthetic rehearsal only\nconfidence: fixture\n</experience>")
                    (home / "last_message.txt").write_text(reply, encoding="utf-8")
                    print(json.dumps({"type": "turn.completed", "aethel_fixture": True}), flush=True)
                outcome = "completed"
                print(json.dumps({"aethel_guard_probe": role, **report}), flush=True)
            except subprocess.TimeoutExpired:
                outcome = "timed_out"
                raise ValueError("The guarded credential probe timed out") from None
            finally:
                stream.write(outcome.encode() + b"\n")
                stream.flush()
                if stream.readline(32) != b"recorded\n":
                    raise ValueError("Session admission outcome could not be recorded")


def main():
    launcher = Path(sys.argv[0]).resolve(strict=True)
    control = launcher.parent
    role = launcher.name
    if role not in {"acting", "editor"}:
        raise ValueError("Unknown guarded role")
    config = json.loads((control / "probe.json").read_text(encoding="utf-8"))
    if config.get("mode") not in {"offline", "fixture", "closed-exec", "egress-check", "approved-pilot"}:
        raise ValueError("Live Codex execution requires a separately approved runner")
    root = Path(config["workspaces"]).resolve(strict=True)
    home = Path(os.environ["CODEX_HOME"]).resolve(strict=True)
    workspace, prompt, stock_config = stock_exec(sys.argv[1:], role, root, home, config["model"])
    private = Path(config["private"]).resolve()
    if workspace.is_relative_to(private) or home.is_relative_to(private):
        raise ValueError("Hermit selected a protected scoring path")
    return run_probe(control, role, config, workspace, home, prompt, stock_config)


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (KeyError, ValueError, OSError) as error:
        print(f"Aethel launch blocked: {error}", file=sys.stderr)
        raise SystemExit(1)

