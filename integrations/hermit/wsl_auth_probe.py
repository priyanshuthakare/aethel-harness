"""Check non-secret WSL auth state across Codex, Antigravity, and OpenCode in one process."""

import json
import os
import pwd
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from src.aethel.backends import _parse_opencode_auth, linux_location


def check_all():
    out = {}
    uid = os.geteuid()
    home = Path(pwd.getpwuid(uid).pw_dir).resolve()

    codex_rel = linux_location("codex")
    if codex_rel and (ROOT / codex_rel.lstrip("./")).is_file():
        login = home / ".codex" / "auth.json"
        if not login.is_file():
            out["codex"] = {"status": "interactive_chatgpt_login_required"}
        else:
            meta = login.lstat()
            if meta.st_uid != uid or meta.st_mode & 0o077:
                out["codex"] = {"status": "private_owner_only_credential_file_required"}
            else:
                p = subprocess.run(
                    [codex_rel, "-c", 'cli_auth_credentials_store="file"', "login", "status"],
                    cwd=ROOT,
                    env={"PATH": os.defpath, "HOME": str(home), "CODEX_HOME": str(home / ".codex"), "LANG": "C.UTF-8"},
                    stdin=subprocess.DEVNULL, capture_output=True, timeout=20, check=False,
                )
                msg = (p.stdout + p.stderr).lower()
                ok = p.returncode == 0 and b"logged in using chatgpt" in msg
                out["codex"] = {"status": "chatgpt_file_login_ready" if ok else "interactive_chatgpt_login_required"}
    else:
        out["codex"] = {"status": "linux_binary_missing"}

    agy_rel = linux_location("antigravity")
    if agy_rel and (ROOT / agy_rel.lstrip("./")).is_file():
        p = subprocess.run(
            [agy_rel, "login", "--status"], cwd=ROOT,
            stdin=subprocess.DEVNULL, capture_output=True, timeout=20, check=False,
        )
        txt = (p.stdout + p.stderr).decode(errors="replace").replace("\0", "").strip()
        acct = None
        if p.returncode == 0 and "signed in as " in txt.lower():
            idx = txt.lower().index("signed in as ") + len("signed in as ")
            acct = txt[idx:].split("(", 1)[0].strip().rstrip(".")[:80] or None
        out["antigravity"] = {"status": "signed_in" if p.returncode == 0 else "isolated_login_required", "account": acct}
    else:
        out["antigravity"] = {"status": "linux_binary_missing"}

    oc_rel = linux_location("opencode")
    if oc_rel and (ROOT / oc_rel.lstrip("./")).is_file():
        p = subprocess.run(
            [oc_rel, "--pure", "auth", "list"], cwd=ROOT,
            stdin=subprocess.DEVNULL, capture_output=True, timeout=20, check=False,
        )
        raw_out = p.stdout.decode(errors="replace").replace("\0", "")
        configured, env_vars, cred_count = _parse_opencode_auth(raw_out)
        st = "configured" if (configured or (cred_count and cred_count > 0)) else "no_wsl_credentials"
        out["opencode"] = {
            "status": st if p.returncode == 0 else "unavailable",
            "providers": configured,
            "environment_credentials": env_vars,
            "credential_count": cred_count or 0,
        }
    else:
        out["opencode"] = {"status": "linux_binary_missing", "providers": [], "credential_count": 0}

    return out


if __name__ == "__main__":
    print(json.dumps(check_all(), ensure_ascii=True))
