"""Call the model-free Linux sandbox and Hermit launcher probes."""

import json
import os
import re
import shutil
import subprocess
import sys

from .context import ROOT

LINUX_CODEX = (
    "upstream/codex-linux-0.177.1/package/vendor/"
    "x86_64-unknown-linux-musl/bin/codex"
)
LINUX_ANTIGRAVITY = "upstream/antigravity-linux/bin/agy"
LINUX_ANTIGRAVITY_VERSION = "1.5.30"
LINUX_ANTIGRAVITY_SHA256 = "54665b3dac7445b08a0c2807e6db12de03ff5872e3d3adb59f8a0a8b1ead9c78"
NATIVE_RUNTIME = ".aethel/native-hermit/native-runtime.tar"


def _run_linux_probe(script, extra, timeout, *, as_nobody=True, linux_user=None):
    if not (ROOT / LINUX_CODEX).is_file():
        raise ValueError("The pinned Linux Codex binary is unavailable. See docs/HERMIT.md.")
    probe = [f"integrations/hermit/{script}", LINUX_CODEX, *extra]
    if os.name == "nt":
        wsl = shutil.which("wsl.exe")
        if not wsl:
            raise ValueError("Ubuntu-24.04 WSL is required for the Linux sandbox probe")
        command = [wsl, "-d", "Ubuntu-24.04"]
        if as_nobody or linux_user:
            command.extend(["--user", "nobody" if as_nobody else linux_user])
        command.extend(["--cd", str(ROOT), "--exec", "/usr/bin/python3", *probe])
    elif sys.platform.startswith("linux"):
        command = [sys.executable, *probe]
    else:
        raise ValueError("The launcher probe requires Linux or WSL")
    try:
        result = subprocess.run(command, cwd=ROOT, stdin=subprocess.DEVNULL,
                                capture_output=True, timeout=timeout, check=False)
    except subprocess.TimeoutExpired as error:
        raise ValueError(f"{script} did not finish before its deadline") from error
    if result.returncode:
        failure = result.stderr.decode(errors="replace").replace("\x00", "").strip()
        raise ValueError(f"{script} failed: {failure[-1800:]}")
    return json.loads(result.stdout.decode().replace("\x00", ""))


def check_credentials(*, nested=False):
    return _run_linux_probe("credential_probe.py", ["--nested"] if nested else [], 55)


def check_hermit_guard(*, closed_exec=False, native_egress=False):
    if not (ROOT / NATIVE_RUNTIME).is_file():
        raise ValueError("The native Hermit probe runtime is missing. See docs/HERMIT.md.")
    extra = [NATIVE_RUNTIME]
    if closed_exec:
        extra.append("--closed-exec")
    if native_egress:
        extra.append("--egress-check")
    return _run_linux_probe("guard_check.py", extra, 150)


def check_linux_auth(linux_user=None):
    if linux_user and (os.name != "nt" or not re.fullmatch("[a-z_][a-z0-9_-]{0,31}", linux_user)):
        raise ValueError("Specify an ordinary WSL account name or run as that Linux user")
    return _run_linux_probe("auth_check.py", [], 65, as_nobody=False, linux_user=linux_user)


def run_hermit_pilot(*, preview, approval, linux_user, evidence, preflight=False, rehearse=False):
    if not (ROOT / NATIVE_RUNTIME).is_file():
        raise ValueError("The native Hermit runtime is missing. See docs/HERMIT.md.")
    if linux_user and (os.name != "nt" or not re.fullmatch("[a-z_][a-z0-9_-]{0,31}", linux_user)):
        raise ValueError("Specify an ordinary WSL account name or run as that Linux user")
    if preview:
        return _run_linux_probe("pilot_runner.py", [NATIVE_RUNTIME, "--preview"], 150)
    if rehearse:
        return _run_linux_probe("pilot_runner.py", [NATIVE_RUNTIME, "--rehearse"], 190)
    if preflight:
        return _run_linux_probe("pilot_runner.py", [NATIVE_RUNTIME, "--preflight"], 160,
                                as_nobody=False, linux_user=linux_user)
    try:
        evidence_path = evidence.resolve().relative_to(ROOT)
    except ValueError as error:
        raise ValueError("Use an Aethel state directory inside the checkout for the WSL pilot") from error
    return _run_linux_probe("pilot_runner.py", [NATIVE_RUNTIME, approval, evidence_path.as_posix()],
                            760, as_nobody=False, linux_user=linux_user)
