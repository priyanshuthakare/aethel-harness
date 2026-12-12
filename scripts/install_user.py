"""Standalone CLI wrapper for reversible user-level Aethel launcher setup."""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.aethel.installer import install, status, uninstall


def main(argv=None):
    cli = argparse.ArgumentParser(prog="install_user", description="Manage reversible user-level Aethel launchers")
    cli.add_argument("action", choices=("status", "install", "uninstall"))
    cli.add_argument("--dry-run", action="store_true")
    cli.add_argument("--wsl", action="store_true", help="Also manage WSL ~/.local/bin/aethel")
    cli.add_argument("--no-windows", action="store_true", help="Skip Windows user launcher")
    args = cli.parse_args(argv)
    if args.action == "status":
        result = status()
    elif args.action == "install":
        result = install(dry_run=args.dry_run, windows=not args.no_windows, wsl=args.wsl)
    else:
        result = uninstall(dry_run=args.dry_run, windows=not args.no_windows, wsl=args.wsl)
    print(json.dumps(result, ensure_ascii=True, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
