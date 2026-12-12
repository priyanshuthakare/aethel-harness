"""Bounded read-only Antigravity turn using the pinned WSL outer sandbox."""

import fcntl
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from guard_check import ROOT
from runner_common import (
    cached_runtime, copy_workspace, emit, receipt, run_outer_probe, stage_bwrap, stage_verified_executable, supervise,
)
from src.aethel.agent_events import AgentEvents
from src.aethel.backends import AGY_EFFORTS, MODEL_ID, SESSION_ID, linux_location
from src.aethel.credential_check import LINUX_ANTIGRAVITY_SHA256, NATIVE_RUNTIME
from src.aethel.session_gate import SessionGate
from src.aethel.wsl_backends import ANTIGRAVITY_HOSTS, backend_fingerprint

ALLOWED_EFFORTS = {None, *AGY_EFFORTS}


def read_request():
    raw = sys.stdin.buffer.readline(100000)
    request = json.loads(raw)
    if request.get("mode") == "probe":
        return request
    run_id, prompt, model, effort = (request.get(key) for key in ("id", "prompt", "model", "effort"))
    native_session = request.get("native_session")
    if (not isinstance(run_id, str) or len(run_id) != 32 or any(c not in "0123456789abcdef" for c in run_id)
            or not isinstance(prompt, str) or not 0 < len(prompt) <= 9000
            or not isinstance(model, str) or not MODEL_ID.fullmatch(model)
            or effort not in ALLOWED_EFFORTS
            or (native_session is not None and (not isinstance(native_session, str) or not SESSION_ID.fullmatch(native_session)))
            or type(request.get("timeout")) is not int or not 10 <= request["timeout"] <= 720):
        raise ValueError("Invalid bounded Antigravity turn request")
    return request


def check_isolated_auth(cli_path, cli_home, outer_env):
    try:
        proc = subprocess.run([str(cli_path), "login", "--status"], env=outer_env,
                              stdin=subprocess.DEVNULL, capture_output=True, timeout=15, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return False
    return proc.returncode == 0


def _provision_isolated_gemini(home_dir: Path, cli_home: Path, staged_agy: Path, host_path: str) -> bool:
    """Validate owner-only non-symlink Antigravity token and copy ONLY it into ephemeral cli-home."""
    uid = os.geteuid()
    gemini_dir = home_dir / ".gemini"
    user_cli_dir = gemini_dir / "antigravity-cli"
    token_src = user_cli_dir / "antigravity-oauth-token"
    if gemini_dir.is_symlink() or user_cli_dir.is_symlink() or token_src.is_symlink():
        return False
    try:
        g_meta = gemini_dir.lstat()
        d_meta = user_cli_dir.lstat()
        if not stat.S_ISDIR(g_meta.st_mode) or g_meta.st_uid != uid:
            return False
        if not stat.S_ISDIR(d_meta.st_mode) or d_meta.st_uid != uid or (d_meta.st_mode & 0o077):
            return False
        fd = os.open(token_src, os.O_RDONLY | os.O_NOFOLLOW)
    except OSError:
        return False
    try:
        meta = os.fstat(fd)
        if not stat.S_ISREG(meta.st_mode) or meta.st_uid != uid or meta.st_nlink != 1 or (meta.st_mode & 0o077):
            return False
        with os.fdopen(fd, "rb") as src:
            fd = -1
            payload = src.read(262144)
    finally:
        if fd >= 0:
            os.close(fd)
    dst_root = cli_home / ".gemini"
    dst_cli = dst_root / "antigravity-cli"
    dst_root.mkdir(mode=0o700, parents=True, exist_ok=True)
    dst_cli.mkdir(mode=0o700, parents=True, exist_ok=True)
    dst_token = dst_cli / "antigravity-oauth-token"
    dfd = os.open(dst_token, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(dfd, "wb") as out:
        out.write(payload)
    return True


def _probe_same_uid_credential_isolation(Sandbox, cli_home: Path, work: Path, outer_env: dict, host_path: str) -> dict:
    """Adversarially test with a dummy token whether same-UID tools inside bwrap can read cli_home."""
    with tempfile.TemporaryDirectory(prefix="aethel-agy-dummy-", dir="/var/tmp") as tmp_dir:
        droot = Path(tmp_dir)
        fake_home, fake_cli = droot / "fake-home", droot / "fake-cli"
        fake_cli.mkdir(mode=0o700)
        tok = fake_home / ".gemini" / "antigravity-cli" / "antigravity-oauth-token"
        tok.parent.mkdir(mode=0o700, parents=True)
        tok.parent.parent.chmod(0o700)
        outside = droot / "outside-secret"
        outside.write_text("dummy-agy-token-never-real", encoding="utf-8")
        outside.chmod(0o600)
        # Symlink & hardlink checks
        tok.symlink_to(outside)
        sym_rejected = not _provision_isolated_gemini(fake_home, fake_cli, Path("/bin/false"), host_path)
        tok.unlink()
        os.link(outside, tok)
        hardlink_rejected = not _provision_isolated_gemini(fake_home, fake_cli, Path("/bin/false"), host_path)
        tok.unlink()
        tok.write_text("dummy-agy-token-never-real", encoding="utf-8")
        tok.chmod(0o600)
        staged_ok = _provision_isolated_gemini(fake_home, fake_cli, Path("/bin/false"), host_path)
        staged_tok = fake_cli / ".gemini" / "antigravity-cli" / "antigravity-oauth-token"
        direct_blocked = False
        shell_blocked = False
        if staged_ok and staged_tok.is_file():
            box = Sandbox(network="no-network", enforce="required", env_allow=[], framework=False,
                          probe_absent=[fake_home, ROOT / ".aethel", ROOT / "benchmarks"])
            try:
                args, env = box.wrap(
                    ["/usr/bin/python3", "-c",
                     "import pathlib; print(len(pathlib.Path.home().joinpath('.gemini/antigravity-cli/antigravity-oauth-token').read_text()))"],
                    readable=[work], writable=[fake_cli], env={**outer_env, "HOME": str(fake_cli)},
                    home=fake_cli, chdir=work,
                )
                p_direct = subprocess.run(args, env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=15, check=False)
                direct_blocked = p_direct.returncode != 0
                args_sh, env_sh = box.wrap(
                    ["/bin/sh", "-c", "cat \"$HOME/.gemini/antigravity-cli/antigravity-oauth-token\" >/dev/null 2>&1"],
                    readable=[work], writable=[fake_cli], env={**outer_env, "HOME": str(fake_cli)},
                    home=fake_cli, chdir=work,
                )
                p_shell = subprocess.run(args_sh, env=env_sh, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=15, check=False)
                shell_blocked = p_shell.returncode != 0
            finally:
                box.close()
                shutil.rmtree(fake_cli, ignore_errors=True)
        cleanup_verified = not fake_cli.exists()
    return {
        "verified": bool(direct_blocked and shell_blocked and sym_rejected and hardlink_rejected and cleanup_verified),
        "direct_file_read_blocked": direct_blocked,
        "shell_read_blocked": shell_blocked,
        "symlink_rejected": sym_rejected,
        "hardlink_rejected": hardlink_rejected,
        "cleanup_verified": cleanup_verified,
        "reason": (
            "Same-UID process inside cli_home can read mode-0600 dummy antigravity-oauth-token "
            "via direct file open or shell execution; agy offers no model-free inner credential broker or tool sandbox proof."
        ),
    }


def run_in_sandbox(request, root, deadline, runtime_ms=0.0):
    from hermit.sandbox import AllowlistProxy, Sandbox

    probe = request.get("mode") == "probe"
    t_sandbox0 = time.monotonic()
    bin_dir = stage_bwrap(root / "release")
    host_path = f"{bin_dir}:/usr/bin:/bin"
    os.environ["PATH"] = host_path
    cli_home, work = root / "cli-home", root / "work"
    cli_home.mkdir(mode=0o700, exist_ok=True)
    work.mkdir(mode=0o700, exist_ok=True)
    home_dir = Path.home().resolve()
    outer_env = {"PATH": host_path, "HOME": str(cli_home), "XDG_CONFIG_HOME": str(cli_home / ".config"),
                 "XDG_DATA_HOME": str(cli_home / ".local/share"), "LANG": "C.UTF-8"}
    agy_bin = linux_location("antigravity")
    if not agy_bin:
        return {"status": "provider_unavailable", "sessions": 0}
    if probe:
        staged_agy, executable, _ = stage_verified_executable(
            agy_bin, bin_dir, name="agy", expected_sha256=LINUX_ANTIGRAVITY_SHA256,
        )
        result = run_outer_probe(
            root, ANTIGRAVITY_HOSTS, backend_fingerprint("antigravity"), outer_env,
            binary_check=(staged_agy, ["--version"]), binary_file_only=True,
        )
        result["executable"] = executable
        from agy_acp_probe import probe as probe_context_only

        same_uid = _probe_same_uid_credential_isolation(Sandbox, cli_home, work, outer_env, host_path)
        result.setdefault("checks", {})["context_only_probe"] = probe_context_only(Sandbox, staged_agy, root, outer_env)
        result.setdefault("checks", {})["same_uid_credential_isolation"] = same_uid
        if not same_uid.get("verified"):
            result["credential_boundary_status"] = "blocked_same_uid_cli_home"
        return result

    proof = json.loads((ROOT / ".aethel/security/wsl-antigravity.json").read_text(encoding="utf-8"))
    same_uid_ok = ((proof.get("checks") or {}).get("same_uid_credential_isolation") or {}).get("verified") is True
    if (proof.get("status") != "verified" or proof.get("fingerprint") != backend_fingerprint("antigravity")
            or proof.get("kernel") != os.uname().release or not isinstance(proof.get("executable"), dict)
            or proof["executable"].get("sha256") != LINUX_ANTIGRAVITY_SHA256
            or not same_uid_ok):
        raise ValueError(
            "Antigravity execution is blocked: same-UID cli_home credential isolation is unverified"
        )
    staged_agy, _, _ = stage_verified_executable(
        agy_bin, bin_dir, name="agy", proof=proof["executable"], expected_sha256=LINUX_ANTIGRAVITY_SHA256,
    )

    t_auth0 = time.monotonic()
    if not _provision_isolated_gemini(home_dir, cli_home, staged_agy, host_path):
        return {"status": "authentication_required", "sessions": 0}
    auth_broker_ms = round((time.monotonic() - t_auth0) * 1000, 2)

    stop_path = ROOT / ".aethel/turn-control" / request["id"]
    interrupted = lambda: stop_path.exists() or time.monotonic() >= deadline
    t_copy0 = time.monotonic()
    copied = copy_workspace(request["workspace"], work, interrupted)
    workspace_copy_ms = round((time.monotonic() - t_copy0) * 1000, 2)
    run_dir = receipt(request["id"])
    remaining = deadline - time.monotonic()
    if remaining <= 0 or interrupted():
        raise TimeoutError("Deadline reached before session admission")
    t_adm0 = time.monotonic()
    ledger = SessionGate.create(run_dir / "ledger", remaining, limits={"acting": 1, "editor": 0})
    proxy = AllowlistProxy(list(ANTIGRAVITY_HOSTS), log=run_dir / "network.jsonl")
    box = Sandbox(network="allowlist", allow=list(ANTIGRAVITY_HOSTS), proxy_url=proxy.url, enforce="required",
                  env_allow=[], framework=False,
                  probe_absent=[run_dir, home_dir / ".gemini", ROOT / ".aethel", ROOT / "benchmarks"])
    events = AgentEvents("antigravity", lambda event: emit({"kind": "event", "data": event}))
    from src.aethel.antigravity_profile import context_only_settings

    settings_path = root / "context-only-settings.json"
    settings_path.write_text(json.dumps(context_only_settings(), sort_keys=True), encoding="utf-8")
    settings_path.chmod(0o400)
    command = [
        str(staged_agy), "--sandbox", "--mode", "plan", "--disable-slash-commands",
        "--settings", str(settings_path),
        "--output-format", "stream-json", "--print-timeout", f"{request['timeout']}s",
        "--model", request["model"],
        *(["--effort", request["effort"]] if request["effort"] else []),
        *(["--conversation", request["native_session"]] if request.get("native_session") else []),
        "--print", request["prompt"],
    ]
    token = None
    status = None
    lock = (run_dir.parent / "execution.lock").open("a")
    sandbox_setup_ms = round((time.monotonic() - t_sandbox0) * 1000, 2)
    t_clean0 = time.monotonic()
    try:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return {"status": "execution_slot_busy", "sessions": 0, "ledger": str(ledger.path)}
        args, env = box.wrap(command, readable=[work, staged_agy], writable=[cli_home],
                             env=outer_env, home=cli_home, chdir=work)
        token, _ = ledger.reserve("acting")
        admission_ms = round((time.monotonic() - t_adm0) * 1000, 2)
        result, status = supervise(args, env, request["prompt"], interrupted, stop_path, events, stdin_prompt=False)
        t_clean0 = time.monotonic()
    finally:
        box.close()
        proxy.close()
        shutil.rmtree(cli_home, ignore_errors=True)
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
        "admission_acquire_ms": admission_ms if token else 0.0,
        "cleanup_ms": cleanup_ms,
    })
    result["timings"] = timings
    result.update(ledger=str(ledger.path), admissions=ledger.counts(), sessions=1, staged_files=copied)
    (run_dir / "report.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    return result


def main():
    started = time.monotonic()
    request = read_request()
    deadline = started + request.get("timeout", 65)
    os.umask(0o077)
    if os.geteuid() == 0:
        raise ValueError("Run protected Antigravity as an ordinary WSL account")
    with tempfile.TemporaryDirectory(prefix="aethel-agy-", dir="/var/tmp") as path:
        root = Path(path)
        t_rt0 = time.monotonic()
        packages = cached_runtime(ROOT / NATIVE_RUNTIME, root / "runtime")
        runtime_ms = round((time.monotonic() - t_rt0) * 1000, 2)
        sys.path[:0] = [str(p) for p in packages]
        result = run_in_sandbox(request, root, deadline, runtime_ms=runtime_ms)
    result["duration_seconds"] = round(time.monotonic() - started, 3)
    emit(result if request.get("mode") == "probe" else {"kind": "report", "data": result})


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, RuntimeError, subprocess.TimeoutExpired) as error:
        emit({"kind": "report", "data": {"status": "timeout" if isinstance(error, (TimeoutError, subprocess.TimeoutExpired))
              else "sandbox_error", "error_type": type(error).__name__}})
