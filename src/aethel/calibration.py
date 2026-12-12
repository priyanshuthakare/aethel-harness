"""Prepare a fingerprinted, acting-only baseline plan without executing it."""

import hashlib
import json

from .codex import PROFILES, VERIFIED_DEFAULT_MODEL
from .experiment_plan import BENCHMARK, ROOT, file_digest


def calibration_plan(registry, project, task_ids):
    if not 1 <= len(task_ids) <= 3 or len(set(task_ids)) != len(task_ids):
        raise ValueError("Choose one to three distinct training tasks")
    source = BENCHMARK / "train" / "tasks.json"
    tasks = {item["id"]: item for item in json.loads(source.read_text(encoding="utf-8"))}
    if not set(task_ids) <= tasks.keys():
        raise ValueError("Calibration accepts training task IDs only")
    adapter, routes = registry.selected(project)
    plan = {
        "kind": "baseline_only_calibration", "project": project, "split": "train",
        "tasks": [tasks[key] for key in task_ids], "adapter": adapter, "routing": routes,
        "provider": "codex-chatgpt", "model": VERIFIED_DEFAULT_MODEL, "profile": "execution",
        "reasoning_effort": PROFILES["execution"], "max_acting_starts": len(task_ids),
        "max_editor_starts": 0, "concurrency": 1, "max_seconds_per_task": 90,
        "memory_enabled": False, "sandbox_required": True, "fallback_to_api": False,
        "selection_rule": "Use training cases. Proceed only on measured, plausibly harness-addressable failures.",
        "evaluation": "Fixed binary correctness, schema, constraint coverage, failure counts and wall time",
        "fingerprints": {name: file_digest(ROOT / name) for name in (
            "benchmarks/personal/train/tasks.json", "benchmarks/personal/private/train.json",
            "integrations/hermit/phase2_judge.py", "src/aethel/codex.py", "src/aethel/context.py",
            "src/aethel/runtime.py", "src/aethel/calibration.py", "harness/skills/catalog.json")},
    }
    plan["fingerprints"].update({path.relative_to(ROOT).as_posix(): file_digest(path)
                                 for path in sorted((ROOT / "harness/skills").glob("*/SKILL.md"))})
    digest = hashlib.sha256(json.dumps(plan, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    return dict(plan, plan_sha256=digest, status="proposal_only", approval_required=True, execution_available=False)

