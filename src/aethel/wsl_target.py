"""One checkout-local WSL target for setup, auth, dispatch and host edits."""
import json
import os
import re
import shutil

from .context import ROOT

CONFIG = ROOT / ".aethel/wsl.json"


def validated(distro="", user=""):
    if not isinstance(distro, str) or (distro and not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 ._-]{0,99}", distro)):
        raise ValueError("Invalid WSL distribution name")
    if not isinstance(user, str) or user == "root" or (user and not re.fullmatch(r"[a-z_][a-z0-9_-]{0,31}", user)):
        raise ValueError("Choose an ordinary WSL user")
    return {"distro": distro, "user": user}


def target():
    if not CONFIG.exists():
        return validated()
    cfg = json.loads(CONFIG.read_bytes())
    if not isinstance(cfg, dict) or set(cfg) != {"distro", "user"}:
        raise ValueError("Invalid local WSL configuration. Run setup again.")
    return validated(**cfg)


def command(args, *, user=None, config=None):
    if os.name != "nt":
        return list(args)
    wsl = shutil.which("wsl.exe")
    if not wsl:
        raise ValueError("Install WSL2 and an Ubuntu distribution first")
    cfg = target() if config is None else validated(**config)
    name = cfg["user"] if user is None else validated(user=user)["user"]
    cmd = [wsl]
    if cfg["distro"]:
        cmd.extend(["-d", cfg["distro"]])
    if name:
        cmd.extend(["--user", name])
    return [*cmd, "--cd", str(ROOT), "--exec", *args]


def identity():
    """Called inside WSL. Bind proofs to the executing account and kernel."""
    import pwd

    user = pwd.getpwuid(os.geteuid())
    if not user.pw_uid:
        raise ValueError("Choose a non-root WSL user")
    return {"uid": user.pw_uid, "user": user.pw_name, "home": user.pw_dir, "kernel": os.uname().release}
