"""Build the Windows packaged launcher zip for GitHub Actions or a local check."""

from __future__ import annotations

import argparse
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.aethel.windows_package import package_windows_launcher  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Package the Aethel Windows launcher zip")
    parser.add_argument("--out", type=Path, default=ROOT / "dist", help="Output directory")
    parser.add_argument("--source", type=Path, default=ROOT, help="Checkout to package")
    args = parser.parse_args(argv)
    archive = package_windows_launcher(args.out, source=args.source)
    print(archive)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
