"""Measure protected Codex worker startup through thread creation, with zero model turns."""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.aethel.wsl_codex import STARTUP_TIMEOUT, PersistentWslCodex


def main():
    for sample in range(1, 3):
        controller = PersistentWslCodex(allow_fallback=False)
        try:
            report = controller.prewarm(ROOT / "src/aethel", model="gpt-6.2-sol", timeout=STARTUP_TIMEOUT)
            print(json.dumps({"sample": sample, "model_sessions": report.get("sessions"), "report": report}),
                  flush=True)
            if report["status"] != "preflight_ok" or report["sessions"] != 0:
                raise SystemExit(1)
        finally:
            controller.close()


if __name__ == "__main__":
    main()
