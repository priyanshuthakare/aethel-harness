"""Narrow POSIX file operations for user-selected daily edit targets."""
import json
import os
import stat
import subprocess
import sys
import tempfile
from contextlib import ExitStack
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
if __name__ == "__main__":
    sys.path[:0] = [str(ROOT), str(HERE)]

from integrations.hermit.project_patch import MAX_BYTES, _parts, apply, approval_digest, digest, prepare
from src.aethel.state import reject_secrets


def read_target(root, path):
    parts = _parts(path)
    if ("/".join(parts) != path or Path(path).suffix.lower() not in {".py", ".json"}
            or any(not c.isprintable() for c in path)):
        raise ValueError("Choose existing relative .py or .json files")
    flags = os.O_RDONLY | os.O_NOFOLLOW
    with ExitStack() as stack:
        parent = os.open(root, flags | os.O_DIRECTORY)
        stack.callback(os.close, parent)
        for part in parts[:-1]:
            parent = os.open(part, flags | os.O_DIRECTORY, dir_fd=parent)
            stack.callback(os.close, parent)
        fd = os.open(parts[-1], flags | os.O_NONBLOCK, dir_fd=parent)
        with os.fdopen(fd, "rb") as src:
            meta = os.fstat(fd)
            if not stat.S_ISREG(meta.st_mode) or meta.st_nlink != 1 or meta.st_uid != os.geteuid():
                raise ValueError("Choose owned regular files with one link")
            data = src.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES or b"\0" in data:
        raise ValueError("Choose bounded text files")
    text = data.decode()
    reject_secrets(text)
    return text


def run_tests(root):
    from runner_common import copy_workspace, stage_bwrap
    from src.aethel.credential_check import LINUX_CODEX
    from src.aethel.wsl_codex import fingerprint, PROOF
    from src.aethel.wsl_target import identity

    expected = {}
    proof = json.loads(PROOF.read_bytes())
    if (proof.get("status") != "verified" or proof.get("identity") != identity()
            or proof.get("fingerprint") != fingerprint(executable_digests=expected)):
        raise ValueError("Refresh the Codex WSL isolation proof before running tests")
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp) / "project"
        work.mkdir()
        copy_workspace(root, work, lambda: False)
        binary = stage_bwrap(Path(tmp)) / "bwrap"
        if digest(binary.read_bytes()) != expected[(ROOT / LINUX_CODEX).parent.parent / "codex-resources/bwrap"]:
            raise ValueError("Test sandbox executable hash mismatch")
        command = [str(binary), "--unshare-all", "--die-with-parent", "--new-session", "--cap-drop", "ALL",
                   "--ro-bind", "/usr", "/usr", "--symlink", "usr/lib", "/lib",
                   "--symlink", "usr/lib64", "/lib64", "--symlink", "usr/bin", "/bin",
                   "--dev", "/dev", "--proc", "/proc", "--tmpfs", "/tmp",
                   "--ro-bind", str(work), "/project", "--chdir", "/project",
                   "/usr/bin/python3", "-B", "-m", "unittest", "discover", "-s", "tests"]
        with tempfile.TemporaryFile() as log:
            result = subprocess.run(command, env={"PATH": "/usr/bin", "HOME": "/tmp", "LANG": "C.UTF-8"},
                                    stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT, timeout=30)
            log.seek(max(0, log.tell() - 8192))
            output = log.read().decode(errors="replace")
        return {"exit_code": result.returncode, "output": output}


def handle(req):
    from runner_common import workspace_source

    root = workspace_source(req["root"])
    if str(root) != req["root"] or root.is_relative_to(ROOT) or ROOT.is_relative_to(root):
        raise ValueError("Select a separate project outside the Aethel checkout")
    if req["action"] == "test":
        return run_tests(root)
    paths = req["paths"]
    if not 1 <= len(paths) <= 8 or len({p.casefold() for p in paths}) != len(paths):
        raise ValueError("Choose one to eight distinct files")
    files = {p: read_target(root, p) for p in paths}
    if req["action"] == "read":
        return files
    batch = req["batch"]
    if req["action"] != batch["action"] or approval_digest(batch) != req["approval"]:
        raise ValueError("Exact patch approval required")
    changes = batch["changes"]
    if [item["path"] for item in changes] != paths:
        raise ValueError("Unexpected patch paths")
    pending = []
    for item in changes:
        path, text = item["path"], item["replacement"]
        reject_secrets(text)
        if req["action"] == "rollback" and files[path] == text:
            continue  # Already restored, including after an interrupted batch.
        pending.append(item)
        if item != prepare(req["project"], root, path, files[path], text, item["source_run"]):
            raise ValueError("Patch base or project changed. Request a fresh diff.")
        if req["action"] == "apply":
            if path.endswith(".py"):
                compile(text, path, "exec")
            else:
                json.loads(text)
    done = []
    try:
        for item in pending:
            done.append(apply(item, approval_digest(item), project=req["project"], root=root))
    except BaseException:
        for inverse in reversed(done):
            apply(inverse, approval_digest(inverse), project=req["project"], root=root)
        raise
    return {"changed": paths}


if __name__ == "__main__":
    try:
        print(json.dumps(handle(json.load(sys.stdin))))
    except (ValueError, OSError, KeyError, SyntaxError, subprocess.TimeoutExpired) as exc:
        print(json.dumps({"error": str(exc)}))
        sys.exit(1)
