#!/usr/bin/env python3
"""Apply the Aethel desktop semver from assets/aethel-desktop-version.json to the T3 checkout."""

from __future__ import annotations

import json
import sys
from pathlib import Path


def main() -> int:
    if len(sys.argv) != 3:
        print("usage: apply_aethel_desktop_version.py T3_DIR ASSETS_JSON", file=sys.stderr)
        return 2
    t3_dir = Path(sys.argv[1])
    assets = Path(sys.argv[2])
    data = json.loads(assets.read_text(encoding="utf-8"))
    version = str(data.get("version", "")).strip()
    if not version:
        raise SystemExit("assets file missing version")
    desktop_pkg = t3_dir / "apps" / "desktop" / "package.json"
    pkg = json.loads(desktop_pkg.read_text(encoding="utf-8"))
    if pkg.get("version") != version:
        pkg["version"] = version
        desktop_pkg.write_text(json.dumps(pkg, indent=2) + "\n", encoding="utf-8")
        print(f"set apps/desktop version to {version}")
    else:
        print(f"apps/desktop version already {version}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())