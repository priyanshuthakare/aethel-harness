"""Check the dedicated Linux file login without reading its credential contents."""

import json
import os
import pwd
import stat
import subprocess
import sys
from pathlib import Path


def check(codex, *, timeout=30):
    result = {"provider": "codex", "environment": "linux", "authentication_store": "file"}
    uid = os.geteuid()
    if uid == 0:
        return dict(result, status="ordinary_linux_user_required")
    home = Path(pwd.getpwuid(uid).pw_dir).resolve()
    login = Path(os.environ.get("CODEX_HOME", home / ".codex")).expanduser().resolve()
    if login == home or not login.is_relative_to(home):
        return dict(result, status="codex_home_must_be_inside_user_home")
    auth = login / "auth.json"
    try:
        metadata = auth.lstat()
    except FileNotFoundError:
        return dict(result, status="interactive_chatgpt_login_required")
    if (login.stat().st_uid != uid or login.stat().st_mode & 0o022
            or metadata.st_uid != uid or not stat.S_ISREG(metadata.st_mode) or metadata.st_mode & 0o077):
        return dict(result, status="private_owner_only_credential_file_required")
    env = {"PATH": os.defpath, "HOME": str(home), "CODEX_HOME": str(login), "LANG": "C.UTF-8"}
    try:
        process = subprocess.run(
            [str(codex), "-c", 'cli_auth_credentials_store="file"', "login", "status"],
            env=env, stdin=subprocess.DEVNULL, capture_output=True, timeout=timeout, check=False,
        )
    except subprocess.TimeoutExpired:
        return dict(result, status="login_status_timeout")
    except OSError:
        return dict(result, status="codex_cli_unavailable")
    status = (process.stdout + process.stderr).lower()
    if process.returncode == 0 and b"logged in using chatgpt" in status:
        return dict(result, status="chatgpt_file_login_ready")
    return dict(result, status="interactive_chatgpt_login_required")


if __name__ == "__main__":
    try:
        print(json.dumps(check(Path(sys.argv[1]).resolve(strict=True))))
    except (OSError, ValueError, subprocess.TimeoutExpired):
        print("Linux Codex authentication status could not be checked", file=sys.stderr)
        raise SystemExit(1)

