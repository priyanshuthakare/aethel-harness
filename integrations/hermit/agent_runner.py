"""Bounded read-only Codex turn using the pinned native Linux sandbox."""

import fcntl
import inspect
import json
import os
import signal
import socket
import stat
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from guard_check import ROOT
from auth_check import check as check_auth
from credential_probe import CHECK, inline_profile
from exec_config_probe import check_exec_policy
from guarded_codex import deny_unlisted_egress, protected_exec, protected_options
from runner_common import cached_runtime, stage_codex_release
from src.aethel.agent_events import AgentEvents, classification, terminal_text
from src.aethel.backends import MODEL_ID
from src.aethel.credential_check import NATIVE_RUNTIME
from src.aethel.session_gate import SessionGate
from src.aethel.wsl_target import identity
from src.aethel.wsl_codex import EFFORTS, HOSTS, fingerprint

TEXT_EXTENSIONS = {".py", ".js", ".ts", ".tsx", ".jsx", ".md", ".txt", ".toml", ".yaml", ".yml",
                   ".rs", ".go", ".java", ".kt", ".cs", ".css", ".html", ".sql", ".sh", ".json", ".xml"}
SKIP_DIRS = {"node_modules", "vendor", "upstream", "build", "dist", "target", "__pycache__", "benchmarks", "private"}
MAX_FILES = 1200
MAX_BYTES = 16 * 1024 * 1024


def emit(row):
    print(json.dumps(row, ensure_ascii=True), flush=True)


def copy_workspace(source, target, stop):
    source = Path(source).resolve(strict=True)
    homes = {Path.home().resolve(), Path("/root"), Path("/home"), Path("/mnt"), Path("/mnt/c/Users")}
    mount = source.parts[1] == "mnt" if len(source.parts) > 1 else False
    reserved = (ROOT / "benchmarks", ROOT / ".aethel", ROOT / "upstream")
    windows_homes = mount and len(source.parts) <= 5 and "users" in [part.lower() for part in source.parts[3:4]]
    if (not source.is_dir() or source in homes or windows_homes or len(source.parts) <= (3 if mount else 2)
            or any(part.startswith(".") or part in SKIP_DIRS for part in source.parts[1:])
            or any(source.is_relative_to(path) for path in reserved)):
        raise ValueError("Choose a concrete project directory instead of a broad filesystem root")
    total = count = 0
    for directory, dirs, names in os.walk(source, followlinks=False):
        root = Path(directory)
        dirs[:] = sorted(name for name in dirs if not name.startswith(".") and name not in SKIP_DIRS
                         and not (root / name).is_symlink())
        for name in sorted(names):
            path = root / name
            if (path.suffix.lower() not in TEXT_EXTENSIONS or name.startswith(".")
                    or any(marker in name.lower() for marker in ("secret", "credential", "auth.json", "token"))):
                continue
            if stop():
                raise TimeoutError("Workspace staging interrupted")
            try:
                with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as file:
                    meta = os.fstat(file.fileno())
                    if not stat.S_ISREG(meta.st_mode) or meta.st_size > 262144:
                        continue
                    data = file.read(262145)
            except OSError:
                continue
            if len(data) > 262144 or b"\0" in data:
                continue
            total += len(data)
            count += 1
            if total > MAX_BYTES or count > MAX_FILES:
                raise ValueError("Choose a smaller source directory for the protected read-only workspace")
            result = target / path.relative_to(source)
            result.parent.mkdir(parents=True, exist_ok=True)
            result.write_bytes(data)
    return count


def read_request():
    raw = sys.stdin.buffer.readline(100000)
    request = json.loads(raw)
    if request.get("mode") == "probe":
        return request
    run_id, prompt, model, effort = (request.get(key) for key in ("id", "prompt", "model", "effort"))
    if (not isinstance(run_id, str) or len(run_id) != 32 or any(c not in "0123456789abcdef" for c in run_id)
            or not isinstance(prompt, str) or not 0 < len(prompt) <= 9000
            or not isinstance(model, str) or not MODEL_ID.fullmatch(model)
            or effort not in EFFORTS or type(request.get("timeout")) is not int
            or not 10 <= request["timeout"] <= 720):
        raise ValueError("Invalid bounded Codex turn request")
    return request


def receipt(run_id):
    home = Path.home().resolve()
    path = (home / ".local/state/aethel/ordinary-turns").resolve()
    if not path.is_relative_to(home):
        raise ValueError("The protected ledger must be inside the Linux account's home")
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    info = path.stat()
    if info.st_uid != os.getuid() or info.st_mode & 0o077:
        raise ValueError("The protected ledger storage must be private")
    result = path / run_id
    result.mkdir(mode=0o700)
    return result



def run_in_sandbox(request, root, deadline, runtime_ms=0.0):
    from hermit.sandbox import AllowlistProxy, Sandbox
    from hermit.agent.base import login as codex_login

    probe = request.get("mode") == "probe"
    t_sandbox0 = time.monotonic()
    executable_digests = {}
    verified_fingerprint = fingerprint(executable_digests=executable_digests)
    if not probe:
        proof = json.loads((ROOT / ".aethel/security/wsl-codex.json").read_text(encoding="utf-8"))
        if (proof.get("status") != "verified" or proof.get("fingerprint") != verified_fingerprint
                or proof.get("kernel") != os.uname().release or proof.get("identity") != identity()):
            raise ValueError("The live sandbox differs from the verified Codex isolation probe")
    stop_path = ROOT / ".aethel/turn-control" / request.get("id", "probe")
    interrupted = lambda: stop_path.exists() or time.monotonic() >= deadline

    def check_deadline():
        if interrupted():
            raise TimeoutError("Deadline reached during executable staging")

    release, _ = stage_codex_release(root, executable_digests, check_deadline)
    cli = release / "bin/codex"
    cli_home, work, private = root / "cli-home", root / "work", root / "private"
    for directory in (cli_home, work, private):
        directory.mkdir(mode=0o700)
    host_path = f"{release / 'codex-resources'}:/usr/bin:/bin"
    outer_env = {"PATH": host_path, "HOME": str(cli_home), "CODEX_HOME": str(cli_home), "LANG": "C.UTF-8"}
    os.environ["PATH"] = host_path
    blocked = [cli_home, private, ROOT / ".aethel", ROOT / "benchmarks"]
    if probe:
        (work / "input.txt").write_text("fixture input", encoding="utf-8")
        (cli_home / "auth.json").write_text("dummy credential", encoding="utf-8")
        (private / "answer.json").write_text("dummy held-out answer", encoding="utf-8")
        with socket.create_server(("127.0.0.1", 0)) as listener:
            command = [str(cli), "sandbox", "-c", inline_profile(cli, blocked, read_only=True),
                       "--permission-profile", "aethel-probe", "--", "/usr/bin/python3", "-c", CHECK,
                       str(listener.getsockname()[1]), f"credential={cli_home / 'auth.json'}",
                       f"benchmark={private / 'answer.json'}"]
            box = Sandbox(network="no-network", enforce="required", env_allow=[], framework=False,
                          probe_absent=[ROOT / ".aethel", ROOT / "benchmarks"])
            try:
                args, env = box.wrap(command, readable=[work, release], writable=[cli_home],
                                     env=outer_env, home=cli_home, keep=["CODEX_HOME"], chdir=work)
                result = subprocess.run(args, env=env, stdin=subprocess.DEVNULL,
                                        capture_output=True, timeout=25, check=False)
                if result.returncode == 0:
                    (cli_home / "auth.json").unlink()
                    sentinel = cli_home / "credential-sentinel"
                    sentinel.write_text("dummy protected credential", encoding="utf-8")
                    local_cmd = ["/usr/bin/python3", "-c", CHECK, str(listener.getsockname()[1]),
                                 f"credential={sentinel}", f"benchmark={private / 'answer.json'}"]
                    code = ("import json, os, queue, subprocess, threading, time\nfrom pathlib import Path\n"
                            + inspect.getsource(check_exec_policy)
                            + "\nargs=json.loads(__import__('sys').argv[1]);"
                              "print(json.dumps(check_exec_policy(Path(args[0]), args[1], Path(args[2]),"
                              " os.environ, args[3], time.monotonic()+18, read_only=True)))")
                    payload = json.dumps([str(cli), protected_options(cli, {}, blocked, read_only=True),
                                          str(work), local_cmd])
                    opts, settings = box.wrap(["/usr/bin/python3", "-c", code, payload], readable=[work, release],
                                              writable=[cli_home], env=outer_env, home=cli_home,
                                              keep=["CODEX_HOME"], chdir=work)
                    config_check = subprocess.run(opts, env=settings, stdin=subprocess.DEVNULL,
                                                   capture_output=True, timeout=23, check=False)
            finally:
                box.close()
        if result.returncode:
            return {"status": "sandbox_probe_failed", "exit_code": result.returncode,
                    "diagnostic": terminal_text(result.stderr.decode(errors="replace")[-400:])}
        report = json.loads(result.stdout)
        if config_check.returncode:
            return {"status": "default_profile_probe_failed",
                    "diagnostic": terminal_text(config_check.stderr.decode(errors="replace")[-550:])}
        report["default_profile"] = json.loads(config_check.stdout)
        verified = (report["workspace_read"] and not report["workspace_write"] and
                    report["host_loopback_denied"] and all(report["protected"].values()))
        proxy = AllowlistProxy(list(HOSTS))
        box = Sandbox(network="allowlist", allow=list(HOSTS), proxy_url=proxy.url, enforce="required",
                      env_allow=[], framework=False, probe_absent=[ROOT / ".aethel", ROOT / "benchmarks"])
        try:
            code = ("import json, os, socket\nfrom pathlib import Path\nfrom urllib.parse import urlsplit\n"
                    + inspect.getsource(deny_unlisted_egress) + "\nprint(json.dumps(deny_unlisted_egress()))")
            args, env = box.wrap(["/usr/bin/python3", "-c", code], readable=[work], writable=[cli_home],
                                 env=outer_env, home=cli_home, chdir=work)
            check = subprocess.run(args, env=env, stdin=subprocess.DEVNULL, capture_output=True, timeout=12)
        finally:
            box.close()
            proxy.close()
        if check.returncode == 0:
            report["provider_egress"] = json.loads(check.stdout)
        verified = verified and check.returncode == 0
        return {"status": "verified" if verified else "sandbox_probe_failed",
                "fingerprint": verified_fingerprint, "kernel": os.uname().release, "identity": identity(), "checks": report, "model_sessions": 0}
    check_deadline()
    if check_auth(cli, timeout=max(0.001, min(30, deadline - time.monotonic())))["status"] != "chatgpt_file_login_ready":
        return {"status": "authentication_required", "sessions": 0}
    t_copy0 = time.monotonic()
    copied = copy_workspace(request["workspace"], work, interrupted)
    workspace_copy_ms = round((time.monotonic() - t_copy0) * 1000, 2)
    run_dir = receipt(request["id"])
    remaining = deadline - time.monotonic()
    if remaining <= 0 or interrupted():
        raise TimeoutError("Deadline reached before session admission")
    t_adm0 = time.monotonic()
    ledger = SessionGate.create(run_dir / "ledger", remaining, limits={"acting": 1, "editor": 0})
    # Auth and release files remain in their own roots. The evaluator and ledger are never bound.
    proxy = AllowlistProxy(list(HOSTS), log=run_dir / "network.jsonl")
    box = Sandbox(network="allowlist", allow=list(HOSTS), proxy_url=proxy.url, enforce="required",
                  env_allow=[], framework=False, probe_absent=[run_dir, ROOT / ".aethel", ROOT / "benchmarks"])
    events = AgentEvents("codex", lambda event: emit({"kind": "event", "data": event}))
    effort = request["effort"]
    config = {"model_reasoning_effort": f'model_reasoning_effort="{effort}"'} if effort else {}
    command = protected_exec(cli, work, cli_home, request["model"], "-", config, blocked, read_only=True)
    token = None
    status = None
    lock = (run_dir.parent / "execution.lock").open("a")
    sandbox_setup_ms = round((time.monotonic() - t_sandbox0) * 1000, 2)
    t_clean0 = time.monotonic()
    auth_broker_ms = 0.0
    admission_ms = 0.0
    try:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return {"status": "execution_slot_busy", "sessions": 0, "ledger": str(ledger.path)}
        t_auth0 = time.monotonic()
        login_root = run_dir.parent / "shared-login"
        codex_login.prepare(login_root, cli_home)
        auth_broker_ms = round((time.monotonic() - t_auth0) * 1000, 2)
        args, env = box.wrap(command, readable=[work, release], writable=[cli_home],
                             env=outer_env, home=cli_home, keep=["CODEX_HOME"], chdir=work)
        token, _ = ledger.reserve("acting")
        admission_ms = round((time.monotonic() - t_adm0) * 1000, 2)
        result, status = supervise(args, env, request["prompt"], interrupted, stop_path, events)
        t_clean0 = time.monotonic()
        if status == "completed":
            codex_login.keep_refreshed(login_root, cli_home)
    finally:
        box.close()
        proxy.close()
        if token and status is not None:
            ledger.finish(token, status)
        lock.close()
    cleanup_ms = round((time.monotonic() - t_clean0) * 1000, 2)
    timings = dict(result.get("timings") or {})
    timings.update({
        "runtime_extract_ms": runtime_ms,
        "workspace_copy_ms": workspace_copy_ms,
        "auth_broker_ms": auth_broker_ms,
        "sandbox_setup_ms": sandbox_setup_ms,
        "admission_acquire_ms": admission_ms,
        "cleanup_ms": cleanup_ms,
    })
    result["timings"] = timings
    result.update(ledger=str(ledger.path), admissions=ledger.counts(),
                  sessions=1, staged_files=copied)
    (run_dir / "report.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    return result



def supervise(args, env, prompt, interrupted, stop_path, events):
    import threading

    errors = set()

    def collect(stream, callback):
        for raw in iter(lambda: stream.readline(1 << 20), b""):
            callback(raw)

    def stderr(raw):
        errors.add(classification(raw.decode(errors="replace")))

    t_0 = time.monotonic()
    t_exit = t_0
    with tempfile.TemporaryFile() as source:
        source.write(prompt.encode())
        source.seek(0)
        try:
            process = subprocess.Popen(args, env=env, stdin=source, stdout=subprocess.PIPE,
                                       stderr=subprocess.PIPE, start_new_session=True)
            t_spawn = time.monotonic()
        except OSError:
            return {"status": "provider_unavailable"}, "launch_error"
        watchers = [threading.Thread(target=collect, args=(stream, callback), daemon=True)
                    for stream, callback in ((process.stdout, events.feed), (process.stderr, stderr))]
        for watcher in watchers:
            watcher.start()
        stopped = None
        try:
            while process.poll() is None:
                if interrupted():
                    stopped = "cancelled" if stop_path.exists() else "timeout"
                    break
                try:
                    process.wait(timeout=0.05)
                except subprocess.TimeoutExpired:
                    pass
        except KeyboardInterrupt:
            stopped = "cancelled"
        finally:
            if process.poll() is None:
                try:
                    os.killpg(process.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
            code = process.wait(timeout=5)
            t_exit = time.monotonic()
            for watcher in watchers:
                watcher.join(timeout=2)
            process.stdout.close()
            process.stderr.close()
    result = events.result(code)
    timings = dict(result.get("timings") or {})
    timings.update({
        "native_cli_spawn_ms": round((t_spawn - t_0) * 1000, 2),
        "native_cli_wall_ms": round((t_exit - t_0) * 1000, 2),
    })
    result["timings"] = timings
    if stopped:
        result["status"] = stopped
    if result["status"] == "provider_error":
        for known in ("usage_limit", "authentication_required", "sandbox_error", "timeout"):
            if known in errors:
                result["status"] = known
                break
    outcome = {"completed": "completed", "timeout": "timed_out", "cancelled": "interrupted"}.get(
        result["status"], "failed")
    return result, outcome


def main():
    started = time.monotonic()
    request = read_request()
    deadline = started + request.get("timeout", 65)
    os.umask(0o077)
    if os.geteuid() == 0:
        raise ValueError("Run protected Codex as an ordinary WSL account")
    with tempfile.TemporaryDirectory(prefix="aethel-turn-", dir="/var/tmp") as path:
        root = Path(path)
        t_rt0 = time.monotonic()
        packages = cached_runtime(ROOT / NATIVE_RUNTIME, root / "runtime")
        runtime_ms = round((time.monotonic() - t_rt0) * 1000, 2)
        sys.path[:0] = [str(path) for path in packages]
        result = run_in_sandbox(request, root, deadline, runtime_ms=runtime_ms)
    result.setdefault("timings", {})["runner_wall_ms"] = round((time.monotonic() - started) * 1000, 2)
    emit(result if request.get("mode") == "probe" else {"kind": "report", "data": result})


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, RuntimeError, subprocess.TimeoutExpired) as error:
        # The control plane reports only failure classes, never raw provider errors.
        emit({"kind": "report", "data": {"status": "timeout" if isinstance(error, (TimeoutError, subprocess.TimeoutExpired))
              else "sandbox_error", "error_type": type(error).__name__}})

