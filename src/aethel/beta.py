"""Prerequisite checks shared by the Windows installer and doctor."""
from contextlib import closing
import hashlib
import importlib.util
import json
import os
import platform
import shutil
import sqlite3
import subprocess
import sys
from pathlib import Path

from .context import ROOT
from .credential_check import LINUX_CODEX, NATIVE_RUNTIME, check_linux_auth
from .wsl_codex import PROOF, proof_ready
from .wsl_target import command

ARCHIVE_SHA = "26b4b7fdce1219ec28debee321fa1472d18272c08a2ca1c8d041f81dd9c23eb1"
VENDOR = Path(LINUX_CODEX).parent.parent
BINARIES = {
    "bin/codex": "601d7a778446c76f8d1df3521d5a72b4a302fd758785f07d533e6ae185230b40",
    "bin/codex-code-mode-host": "c44160dedf11941afb996a4d320058faf6eb5635d62ac74421f2ca1fb6286871",
    "codex-resources/bwrap": "512b7d47b27de10e13e86525a03d43c1a85422021b013bb15dc6384ae51f6425",
}


def sha(path):
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def release_ok():
    return all((ROOT / VENDOR / name).is_file() and not (ROOT / VENDOR / name).is_symlink()
               and sha(ROOT / VENDOR / name) == expected for name, expected in BINARIES.items())


def linux_info(config=None):
    code = """import json,os,pwd,platform,sys
u=pwd.getpwuid(os.geteuid())
print(json.dumps(dict(uid=u.pw_uid,user=u.pw_name,home=u.pw_dir,kernel=os.uname().release,
 python=list(sys.version_info[:2]),arch=platform.machine(),home_ok=os.access(u.pw_dir,os.W_OK)
 and os.path.realpath(os.environ['HOME'])==os.path.realpath(u.pw_dir))))"""
    try:
        proc = subprocess.run(command(["/usr/bin/python3", "-I", "-c", code], config=config),
                              cwd=ROOT, stdin=subprocess.DEVNULL, capture_output=True, timeout=45, check=True)
        info = json.loads(proc.stdout.replace(b"\0", b""))
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        raise ValueError("Start WSL2, check wsl -l -v and run setup for a distro with /usr/bin/python3.") from exc
    if os.name == "nt" and "wsl2" not in info["kernel"].lower():
        raise ValueError("Select a WSL2 distribution with setup --distro.")
    if info["uid"] == 0 or not info["home_ok"]:
        raise ValueError("Select a non-root WSL user with a writable home using --user.")
    if info["python"] != [3, 12] or info["arch"] != "x86_64":
        raise ValueError("Use x86-64 Ubuntu 24.04 with system Python 3.12 for the pinned runtime.")
    return info


def doctor():
    checks = []

    def add(label, ok, fix, required=True):
        checks.append(dict(check=label, ok=bool(ok), required=required, fix="" if ok else fix))

    add("Windows Python", sys.version_info >= (3, 12), "Install Python 3.12 or later.")
    try:
        with closing(sqlite3.connect(":memory:")) as db:
            db.execute("CREATE VIRTUAL TABLE probe USING fts5(body)")
        fts = True
    except sqlite3.Error:
        fts = False
    add("SQLite FTS5", fts, "Use Python with SQLite FTS5 enabled.")
    add("Textual", importlib.util.find_spec("textual"), "Use the installed launcher or interactive --plain.", False)
    try:
        info = linux_info()
        add("WSL2 and ordinary user", True, "")
    except ValueError as exc:
        info = None
        add("WSL2 and ordinary user", False, str(exc))
    binary = release_ok()
    add("Codex release hashes", binary, "Run python setup_beta.py install to stage the pinned package.")
    add("Hermit archive", (ROOT / NATIVE_RUNTIME).is_file(), "Start Docker Desktop and rerun setup.")
    login = "unchecked"
    try:
        if info and binary:
            login = check_linux_auth()["status"]
    except (OSError, ValueError):
        login = "status_unavailable"
    add("WSL ChatGPT login", login == "chatgpt_file_login_ready",
        "Check private file ownership and run aethel providers connect codex --wsl as the selected ordinary user.")
    try:
        proof = json.loads(PROOF.read_bytes())
        valid = bool(info and proof_ready() and isinstance(proof, dict)
                     and proof.get("identity") == {k: info[k] for k in ("uid", "user", "home", "kernel")})
    except (ValueError, OSError, AttributeError):
        valid = False
    add("Codex isolation", valid, "Run aethel providers check codex and require verified.")
    return {"ready": all(c["ok"] for c in checks if c["required"]), "checks": checks,
            "python": platform.python_version(), "codex_authentication": login,
            "setup_tools": {tool: bool(shutil.which(tool)) for tool in ("uv", "git", "docker", "npm")}}
