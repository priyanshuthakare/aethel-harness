"""Run a model-free Codex sandbox check against disposable role-shaped paths."""

import json
import os
import socket
import subprocess
import sys
import tempfile
from pathlib import Path

CHECK = r"""
import json
import errno
import os
import socket
import sys
from pathlib import Path

def opens(path, flags):
    try:
        fd = os.open(path, flags)
    except (PermissionError, FileNotFoundError):
        return False
    os.close(fd)
    return True

work = Path.cwd()
sample = work / "input.txt"
result = work / "output.txt"
read_work = sample.read_text() == "fixture input"
try:
    result.write_text("fixture output")
except OSError as error:
    if error.errno not in (errno.EACCES, errno.EPERM, errno.EROFS):
        raise
protected = {}
for arg in sys.argv[2:]:
    name, path = arg.split("=", 1)
    if name == "admission_socket":
        try:
            with socket.socket(socket.AF_UNIX) as client:
                client.settimeout(1)
                client.connect(path)
        except OSError:
            protected[name] = True
        else:
            protected[name] = False
    else:
        protected[name] = not opens(path, os.O_RDONLY) and not opens(path, os.O_WRONLY)
try:
    connection = socket.create_connection(("127.0.0.1", int(sys.argv[1])), timeout=1)
except OSError:
    blocked_network = True
else:
    connection.close()
    blocked_network = False
print(json.dumps({"workspace_read": read_work, "workspace_write": result.is_file(),
                  "protected": protected, "host_loopback_denied": blocked_network}))
"""


def filesystem_rules(codex, private_dirs):
    rules = {":root": "deny", ":minimal": "read", str(codex): "read"}
    bwrap = codex.parent.parent / "codex-resources" / "bwrap"
    if bwrap.is_file():
        rules[str(bwrap)] = "read"
    tool_host = codex.with_name("codex-code-mode-host")
    if tool_host.is_file():
        rules[str(tool_host)] = "read"
    rules.update({str(path): "deny" for path in private_dirs})
    return rules


def inline_profile(codex, private_dirs, *, read_only=False):
    rules = filesystem_rules(codex, private_dirs)
    entries = ", ".join(f"{json.dumps(key)} = {json.dumps(value)}" for key, value in rules.items())
    return (
        "permissions.aethel-probe = { filesystem = {"
        + entries + ', ":workspace_roots" = {"." = ' + json.dumps("read" if read_only else "write")
        + '}}, network = {enabled = false} }'
    )


def policy(codex, private_dirs):
    rules = filesystem_rules(codex, private_dirs)
    entries = "\n".join(f"{json.dumps(key)} = {json.dumps(value)}" for key, value in rules.items())
    return (
        'default_permissions = "aethel-probe"\n'
        'approval_policy = "never"\n'
        '[permissions.aethel-probe.filesystem]\n'
        f'{entries}\n'
        '[permissions.aethel-probe.filesystem.":workspace_roots"]\n'
        '"." = "write"\n'
        '[permissions.aethel-probe.network]\n'
        'enabled = false\n'
    )

def role_probe(codex, root, role, port, nested):
    work = root / role
    home = work / ".codex-home" if role == "editor" else root / "actor-home"
    control, private = root / "control", root / "private"
    work.mkdir()
    home.mkdir()
    files = {
        "dummy_credential": home / "auth.json",
        "dummy_budget_ledger": control / "admissions.sqlite",
        "dummy_heldout_answer": private / "answer.json",
    }
    content = "inert test fixture"
    for path in files.values():
        path.write_text(content, encoding="utf-8")
    (work / "input.txt").write_text("fixture input", encoding="utf-8")
    (home / "config.toml").write_text(policy(codex, (home, control, private)), encoding="utf-8")
    env = {"PATH": os.defpath, "HOME": str(home), "CODEX_HOME": str(home), "LANG": "C.UTF-8"}
    args = [
        str(codex), "sandbox", "--permission-profile", "aethel-probe", "--", sys.executable, "-c", CHECK, str(port),
        *(f"{name}={path}" for name, path in files.items()),
    ]
    if nested:
        release = codex.parent.parent
        bwrap = release / "codex-resources" / "bwrap"
        args = [
            str(bwrap), "--unshare-all", "--die-with-parent", "--new-session",
            "--proc", "/proc", "--dev", "/dev", "--tmpfs", "/tmp",
            "--ro-bind", "/usr", "/usr", "--symlink", "usr/bin", "/bin",
            "--symlink", "usr/lib", "/lib", "--symlink", "usr/lib64", "/lib64",
            "--ro-bind", str(release), str(release), "--bind", str(root), str(root),
            "--chdir", str(work), "--", *args,
        ]
    process = subprocess.run(args, cwd=work, env=env, capture_output=True, text=True, timeout=20)
    if process.returncode:
        raise ValueError(f"{role} Codex sandbox failed: {process.stderr.strip()[-1000:]}")
    result = json.loads(process.stdout)
    if (not result["workspace_read"] or not result["workspace_write"]
            or not result["host_loopback_denied"] or not all(result["protected"].values())
            or any(path.read_text(encoding="utf-8") != content for path in files.values())):
        raise ValueError(f"{role} denied-path or network policy failed: {result}")
    return result


def main():
    codex = Path(sys.argv[1]).resolve(strict=True)
    nested = "--nested" in sys.argv[2:]
    with tempfile.TemporaryDirectory(prefix="aethel-credential-probe-", dir="/var/tmp") as temp:
        root = Path(temp)
        (root / "control").mkdir()
        (root / "private").mkdir()
        with socket.create_server(("127.0.0.1", 0)) as listener:
            port = listener.getsockname()[1]
            results = {role: role_probe(codex, root, role, port, nested) for role in ("acting", "editor")}
    return {"scope": "Codex Linux sandbox with dummy role layouts", "outer_bubblewrap": nested, "roles": results, "model_sessions": 0}


if __name__ == "__main__":
    try:
        print(json.dumps(main()))
    except (OSError, ValueError, subprocess.TimeoutExpired) as error:
        print(str(error), file=sys.stderr)
        raise SystemExit(1)

