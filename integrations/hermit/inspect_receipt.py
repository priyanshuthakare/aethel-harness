"""Summarize a local Harness² receipt without printing model text or credentials."""

import argparse
import hashlib
import json
import sqlite3
from collections import Counter
from contextlib import closing
from pathlib import Path


def read_report(path):
    if path.is_file():
        return json.loads(path.read_text(encoding="utf-8"))
    return {}


def admission_summary(path):
    roles = {role: Counter() for role in ("acting", "editor")}
    if not path.is_file():
        return {"roles": roles, "aggregate_started": 0, "peak_active": 0, "active": 0}
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        rows = db.execute("SELECT role, started, ended, outcome FROM admissions ORDER BY started").fetchall()
    events = []
    for role, started, ended, outcome in rows:
        roles[role]["started"] += 1
        roles[role][outcome or "active"] += 1
        events.append((started, 1))
        if ended is not None:
            events.append((ended, -1))
    active = peak = 0
    for _, change in sorted(events):
        active += change
        peak = max(peak, active)
    return {"roles": roles, "aggregate_started": len(rows), "peak_active": peak, "active": active}


def inspect(receipt, seed=None):
    upstream = receipt / "upstream"
    method = read_report(upstream / "step_0001/output/harness2.json")
    scores = {label: {"score": run.get("score"), "answered": run.get("answered", False),
                      "execution_error": bool(run.get("error"))}
              for label, run in method.get("runs", {}).items()}
    stages = [{key: stage.get(key) for key in ("label", "dim", "attempts", "fell_back", "kept_base")}
              | {"error": bool(stage.get("error"))} for stage in method.get("stages", [])]
    changes = {}
    observed = receipt / "observed"
    if seed is not None and observed.is_dir():
        for stage in sorted(path for path in observed.iterdir() if path.is_dir() and not path.is_symlink()):
            files = [path for path in stage.rglob("*.md") if path.is_file() and not path.is_symlink()]
            changed = {}
            for path in files:
                name = path.relative_to(stage)
                candidate_bytes = path.read_bytes()
                baseline = seed / name
                if not baseline.is_file() or baseline.read_bytes() != candidate_bytes:
                    changed[name.as_posix()] = hashlib.sha256(candidate_bytes).hexdigest()
            changes[stage.name] = changed
    report = read_report(receipt / "report.json")
    log = receipt / "trainer.log"
    text = log.read_text(encoding="utf-8", errors="replace").lower() if log.is_file() else ""
    markers = {
        "guard_block": "aethel launch blocked:",
        "permission_denied": "permission denied",
        "deadline": "timeout",
        "usage_limit": "usage limit",
    }
    return {
        "receipt": str(receipt), "aethel_status": report.get("status"), "upstream_status": method.get("status"),
        "upstream_step_statuses": report.get("upstream_step_statuses", []),
        "admissions": admission_summary(receipt / "ledger/admissions.sqlite"),
        "scores": scores, "stages": stages,
        "selection": {key: method.get("selection", {}).get(key)
                      for key in ("ok", "chosen_label", "chosen_is_base")},
        "library": method.get("library", {}), "captured_text_changes": changes,
        "trainer_log_markers": {name: text.count(marker) for name, marker in markers.items()},
        "artifacts": [str(path.relative_to(receipt)) for path in sorted(upstream.rglob("*")) if path.is_file()],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("receipt", type=Path)
    parser.add_argument("--seed", type=Path)
    args = parser.parse_args()
    if not args.receipt.is_dir():
        parser.error("The local receipt directory does not exist")
    print(json.dumps(inspect(args.receipt, args.seed), indent=2))


if __name__ == "__main__":
    main()
