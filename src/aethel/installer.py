"""Reversible user-level launcher installation, status, and uninstall."""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

from .context import ROOT

WINDOWS_MARKER = "REM AETHEL-MANAGED-LAUNCHER"
POSIX_MARKER = "# AETHEL-MANAGED-LAUNCHER"


def windows_bin_dir(localappdata: Path | None = None) -> Path:
    base = localappdata or Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData/Local"))
    return base / "Aethel" / "bin"


def windows_launcher_path(localappdata: Path | None = None) -> Path:
    return windows_bin_dir(localappdata) / "aethel.cmd"


def windows_launcher_script(checkout: Path = ROOT) -> str:
    checkout = Path(checkout).resolve()
    venv_py = checkout / ".venv" / "Scripts" / "python.exe"
    entry = checkout / "aethel.py"
    return (
        "@echo off\n"
        f"{WINDOWS_MARKER}\n"
        f'if exist "{venv_py}" (\n'
        f'    "{venv_py}" "{entry}" %*\n'
        ") else (\n"
        f'    python "{entry}" %*\n'
        ")\n"
        "exit /b %errorlevel%\n"
    )


def posix_launcher_script(checkout_posix: str) -> str:
    return (
        "#!/bin/sh\n"
        f"{POSIX_MARKER}\n"
        "set -eu\n"
        f'root="{checkout_posix}"\n'
        'if [ -x "$root/.venv-linux/bin/python" ]; then\n'
        '    exec "$root/.venv-linux/bin/python" "$root/aethel.py" "$@"\n'
        "fi\n"
        'exec python3 "$root/aethel.py" "$@"\n'
    )


def _is_managed(path: Path, marker: str) -> bool:
    if not path.is_file():
        return False
    try:
        return marker in path.read_text(encoding="utf-8", errors="replace")[:512]
    except OSError:
        return False


def _on_path(directory: Path) -> bool:
    target = os.path.normcase(str(directory.resolve()))
    for entry in os.environ.get("PATH", "").split(os.pathsep):
        if not entry:
            continue
        try:
            if os.path.normcase(str(Path(entry).resolve())) == target:
                return True
        except OSError:
            continue
    return False


def _path_conflicts(target: Path, checkout: Path = ROOT) -> list[str]:
    conflicts = []
    checkout_launchers = {
        os.path.normcase(str((checkout / "aethel.cmd").resolve())),
        os.path.normcase(str((checkout / "bin" / "aethel").resolve())),
    }
    found = shutil.which("aethel")
    if found:
        try:
            resolved = Path(found).resolve()
        except OSError:
            resolved = Path(found)
        norm = os.path.normcase(str(resolved))
        if norm != os.path.normcase(str(target.resolve())) and norm not in checkout_launchers:
            if not _is_managed(resolved, WINDOWS_MARKER) and not _is_managed(resolved, POSIX_MARKER):
                conflicts.append(str(resolved))
    return conflicts


def _wsl_checkout_path(checkout: Path = ROOT) -> str:
    resolved = Path(checkout).resolve()
    if os.name == "nt" and len(resolved.drive) == 2 and resolved.drive[1] == ":":
        return "/mnt/" + resolved.drive[0].lower() + resolved.as_posix()[2:]
    return resolved.as_posix()


def status(*, localappdata: Path | None = None, posix_home: Path | None = None, checkout: Path = ROOT) -> dict:
    if os.name == "nt" or localappdata is not None:
        win_target = windows_launcher_path(localappdata)
        win_exists = win_target.exists()
        win_managed = _is_managed(win_target, WINDOWS_MARKER)
        win_info = {
            "target": str(win_target),
            "installed": win_managed,
            "exists_unmanaged": win_exists and not win_managed,
            "on_path": _on_path(win_target.parent),
            "conflicts": _path_conflicts(win_target, checkout),
            "path_add_command": (
                f'$p = [Environment]::GetEnvironmentVariable("Path", "User"); '
                f'$d = "{win_target.parent}"; '
                f'if (($p -split ";" | Where-Object {{ $_ -eq $d }}).Count -eq 0) '
                f'{{ [Environment]::SetEnvironmentVariable("Path", ($d + ";" + $p).TrimEnd(";"), "User") }}'
            ),
        }
    else:
        win_info = None

    home = posix_home or Path.home()
    posix_target = home / ".local" / "bin" / "aethel"
    posix_exists = posix_target.exists()
    posix_managed = _is_managed(posix_target, POSIX_MARKER)
    posix_info = {
        "target": str(posix_target),
        "installed": posix_managed,
        "exists_unmanaged": posix_exists and not posix_managed,
        "on_path": _on_path(posix_target.parent) if os.name != "nt" else None,
        "profile_line": 'export PATH="$HOME/.local/bin:$PATH"',
        "checkout": _wsl_checkout_path(checkout),
    }
    return {"windows": win_info, "posix": posix_info}


def install(*, dry_run: bool = False, windows: bool = True, wsl: bool = False,
            localappdata: Path | None = None, posix_home: Path | None = None, checkout: Path = ROOT) -> dict:
    actions = []
    win_target = windows_launcher_path(localappdata)
    if windows and (os.name == "nt" or localappdata is not None):
        if win_target.exists() and not _is_managed(win_target, WINDOWS_MARKER):
            raise ValueError(f"Refusing to overwrite unrelated file at {win_target}")
        content = windows_launcher_script(checkout)
        if not dry_run:
            win_target.parent.mkdir(parents=True, exist_ok=True)
            win_target.write_text(content, encoding="utf-8")
        actions.append({"platform": "windows", "action": "would_install" if dry_run else "installed",
                        "path": str(win_target), "conflicts": _path_conflicts(win_target, checkout)})

    if posix_home is not None or (os.name != "nt" and not windows):
        home = posix_home or Path.home()
        posix_target = home / ".local" / "bin" / "aethel"
        if posix_target.exists() and not _is_managed(posix_target, POSIX_MARKER):
            raise ValueError(f"Refusing to overwrite unrelated file at {posix_target}")
        script = posix_launcher_script(_wsl_checkout_path(checkout))
        if not dry_run:
            posix_target.parent.mkdir(parents=True, exist_ok=True)
            posix_target.write_text(script, encoding="utf-8")
            posix_target.chmod(0o755)
        actions.append({"platform": "posix", "action": "would_install" if dry_run else "installed",
                        "path": str(posix_target)})
    elif wsl and os.name == "nt":
        wsl_bin = shutil.which("wsl.exe")
        if not wsl_bin:
            raise ValueError("wsl.exe not found for WSL launcher installation")
        script = posix_launcher_script(_wsl_checkout_path(checkout))
        if dry_run:
            actions.append({"platform": "wsl", "action": "would_install", "path": "~/.local/bin/aethel"})
        else:
            check_cmd = [wsl_bin, "-d", "Ubuntu-24.04", "--user", "aethel", "--exec", "sh", "-c",
                         'target="$HOME/.local/bin/aethel"; '
                         'if [ -e "$target" ] && ! grep -q "AETHEL-MANAGED-LAUNCHER" "$target"; then exit 42; fi; '
                         'mkdir -p "$HOME/.local/bin" && cat > "$target" && chmod 0755 "$target"']
            proc = subprocess.run(check_cmd, input=script.encode("utf-8"), capture_output=True, timeout=35, check=False)
            if proc.returncode == 42:
                raise ValueError("Refusing to overwrite unrelated file at WSL ~/.local/bin/aethel")
            if proc.returncode != 0:
                raise ValueError(f"WSL launcher installation failed: {proc.stderr.decode(errors='replace').strip()}")
            actions.append({"platform": "wsl", "action": "installed", "path": "~/.local/bin/aethel"})

    report = status(localappdata=localappdata, posix_home=posix_home, checkout=checkout)
    return {"dry_run": dry_run, "actions": actions, "status": report,
            "note": "Persistent user PATH / shell profile was not modified automatically. Review pending commands in status."}


def uninstall(*, dry_run: bool = False, windows: bool = True, wsl: bool = False,
              localappdata: Path | None = None, posix_home: Path | None = None) -> dict:
    actions = []
    if windows and (os.name == "nt" or localappdata is not None):
        win_target = windows_launcher_path(localappdata)
        if win_target.exists():
            if not _is_managed(win_target, WINDOWS_MARKER):
                raise ValueError(f"Refusing to remove unrelated file at {win_target}")
            if not dry_run:
                win_target.unlink()
                if win_target.parent.is_dir() and not any(win_target.parent.iterdir()):
                    win_target.parent.rmdir()
            actions.append({"platform": "windows", "action": "would_remove" if dry_run else "removed",
                            "path": str(win_target)})
        else:
            actions.append({"platform": "windows", "action": "not_installed", "path": str(win_target)})

    if posix_home is not None or (os.name != "nt" and not windows):
        home = posix_home or Path.home()
        posix_target = home / ".local" / "bin" / "aethel"
        if posix_target.exists():
            if not _is_managed(posix_target, POSIX_MARKER):
                raise ValueError(f"Refusing to remove unrelated file at {posix_target}")
            if not dry_run:
                posix_target.unlink()
            actions.append({"platform": "posix", "action": "would_remove" if dry_run else "removed",
                            "path": str(posix_target)})
        else:
            actions.append({"platform": "posix", "action": "not_installed", "path": str(posix_target)})
    elif wsl and os.name == "nt":
        wsl_bin = shutil.which("wsl.exe")
        if not wsl_bin:
            raise ValueError("wsl.exe not found for WSL launcher removal")
        if dry_run:
            actions.append({"platform": "wsl", "action": "would_remove", "path": "~/.local/bin/aethel"})
        else:
            cmd = [wsl_bin, "-d", "Ubuntu-24.04", "--user", "aethel", "--exec", "sh", "-c",
                   'target="$HOME/.local/bin/aethel"; '
                   'if [ ! -e "$target" ]; then exit 0; fi; '
                   'if ! grep -q "AETHEL-MANAGED-LAUNCHER" "$target"; then exit 42; fi; '
                   'rm -f "$target"']
            proc = subprocess.run(cmd, capture_output=True, timeout=35, check=False)
            if proc.returncode == 42:
                raise ValueError("Refusing to remove unrelated file at WSL ~/.local/bin/aethel")
            if proc.returncode != 0:
                raise ValueError(f"WSL launcher uninstall failed: {proc.stderr.decode(errors='replace').strip()}")
            actions.append({"platform": "wsl", "action": "removed", "path": "~/.local/bin/aethel"})

    return {"dry_run": dry_run, "actions": actions}
