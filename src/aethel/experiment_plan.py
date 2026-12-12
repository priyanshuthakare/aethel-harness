"""Summarize the fixed Harness² pilot before requesting model-session approval."""

import hashlib
import json
import tarfile

from .codex import VERIFIED_DEFAULT_MODEL
from .context import ROOT
from .credential_check import LINUX_CODEX, NATIVE_RUNTIME
from .hermit_backend import pins
from .session_gate import ROLE_LIMIT

BENCHMARK = ROOT / "benchmarks" / "personal"
TRAIN_TASK = "receipts-train"
SEED_TEXT = "Use the supplied input and follow the requested output format. Check signed arithmetic."
README_STUBS = {".agents/skills/README.md", ".codex/README.md", "scripts/README.md", "sub_agents/README.md"}

CASE_DIR = ROOT / "integrations" / "hermit" / "one_task"
INPUTS = (
    "run.yaml", "stream.txt", "tasks.jsonl", "slots.yaml", "task-info/README.md",
    "private/judge.py", "private/heldout.jsonl", "private/heldout.txt",
)


RUNNER_INPUTS = (
    "integrations/hermit/guarded_codex.py", "integrations/hermit/guard_check.py",
    "integrations/hermit/credential_probe.py", "integrations/hermit/exec_config_probe.py",
    "src/aethel/admission_broker.py", "src/aethel/session_gate.py",
    "integrations/hermit/candidate_guard.py", "integrations/hermit/pilot_runner.py",
    "integrations/hermit/stage_budget.py", "integrations/hermit/phase2_judge.py",
    "integrations/hermit/auth_check.py", "src/aethel/experiment_plan.py",
    "src/aethel/cli.py", "src/aethel/credential_check.py",
)


def file_digest(path):
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def seed_digest(runtime):
    if not runtime.is_file():
        return None
    files = {}
    prefix = "opt/hermit/hermit/adapter/templates/harness2_codex/"
    with tarfile.open(runtime) as archive:
        for member in archive:
            if not member.isfile() or not member.name.startswith(prefix) or "__pycache__" in member.name:
                continue
            name = member.name.removeprefix(prefix)
            data = archive.extractfile(member).read()
            if name in README_STUBS:
                data = data.replace(b"\r\n", b"\n")
            files[name] = hashlib.sha256(data).hexdigest()
    for name in ("AGENTS.md", "ADAPTER.md"):
        files[name] = hashlib.sha256((SEED_TEXT + "\n").encode()).hexdigest()
    return hashlib.sha256(json.dumps(files, sort_keys=True).encode()).hexdigest()


def experiment_plan():
    sources = pins()
    binary = ROOT / LINUX_CODEX
    artifacts = (ROOT / NATIVE_RUNTIME, binary, binary.parent.parent / "codex-resources" / "bwrap")
    manifest = {
        "name": "invoice-reconciliation",
        "training_task": TRAIN_TASK,
        "selection_rationale": "Retains signed invoice arithmetic and adds deduplication, review and recovery constraints",
        "baseline_evidence": "Prior invoice task scored 1.0. This task is uncalibrated.",
        "editor_model": VERIFIED_DEFAULT_MODEL,
        "editor_effort": "medium",
        "editor_allocation": {"INV": 1, "DOM": 1, "Compose": 1, "Reflect": 1},
        "editor_retry_allocation": 0,
        "acting_attempts_per_probe": 1,
        "aggregate_session_cap": sum(ROLE_LIMIT.values()),
        "seed_sha256": seed_digest(artifacts[0]),
        "evaluation": "Binary correctness with separate schema, field coverage, constraint and runtime metrics",
        "artifacts": ["summary.json", "steps.jsonl", "harness2.json", "admissions.sqlite",
                      "validated candidate snapshots", "upstream experience records",
                      "run report and benchmark metrics"],
        "benchmark_sha256": {path.relative_to(BENCHMARK).as_posix(): file_digest(path)
                             for path in sorted(BENCHMARK.rglob("*.json"))},
        "normalization_sha256": file_digest(ROOT / "integrations/hermit/pilot_runner.py"),
        "security_config_sha256": file_digest(CASE_DIR / "run.yaml"),
        "method": "harness2_upstream",
        "template": "harness2-codex@1.1",
        "provider": "codex-chatgpt",
        "model": VERIFIED_DEFAULT_MODEL,
        "effort": "medium",
        "stream_tasks": 1,
        "concurrency": 1,
        "candidate_policy": "instruction-and-skill-text",
        "k": 1,
        "max_wall_seconds": 720,
        "session_caps": ROLE_LIMIT.copy(),
        "model_egress_hosts": ["chatgpt.com", "auth.openai.com"],
        "upstream_revisions": {key: sources[key]["commit"] for key in ("hermit", "harness2", "codex")},
        "upstream_versions": {key: sources[key]["version"] for key in ("hermit", "harness2", "codex")},
        "fixture_sha256": {path: hashlib.sha256((CASE_DIR / path).read_bytes()).hexdigest() for path in INPUTS},
        "runner_sha256": {path: file_digest(ROOT / path) for path in RUNNER_INPUTS},
        "runtime_sha256": {path.name: file_digest(path) if path.is_file() else None for path in artifacts},
    }
    encoded = json.dumps(manifest, sort_keys=True, separators=(",", ":")).encode()
    return dict(manifest, plan_sha256=hashlib.sha256(encoded).hexdigest(),
                status="pending_live_verification_and_explicit_approval")


def require_probe_evidence(directory, plan):
    if not all(plan["runtime_sha256"].values()):
        raise ValueError("The pinned Linux runtime artifacts must be present before approval")
    definitions = (
        ("exec-check-", "closed-exec", lambda role:
         role.get("exec_configuration", {}).get("configuration") == "verified"
         and role.get("closed_exec", {}).get("state") == "authentication_required"),
        ("network-check-", "egress-check", lambda role:
         role.get("native_egress", {}).get("default_ipv4_route") is False
         and role["native_egress"].get("denied_connect") == {"example.invalid:443": 403, "127.0.0.1:443": 403}),
    )
    for prefix, mode, checked in definitions:
        for path in directory.glob(f"{prefix}*/result.json"):
            try:
                item = json.loads(path.read_text(encoding="utf-8"))
                if (item["mode"] == mode and item["plan_sha256"] == plan["plan_sha256"]
                        and item["model_sessions"] == 0
                        and all(checked(item["roles"][role]) for role in ("acting", "editor"))):
                    break
            except (OSError, ValueError, KeyError, TypeError, AttributeError):
                continue
        else:
            command = "exec-check" if mode == "closed-exec" else "network-check --native"
            raise ValueError(f"Current plan requires a passing local probe. Run aethel hermit {command}.")


    for path in directory.glob("pilot-rehearsal-*/result.json"):
        try:
            item = json.loads(path.read_text(encoding="utf-8"))
            if (item["status"] == "rehearsal_passed" and item["model_sessions"] == 0
                    and item["plan_sha256"] == plan["plan_sha256"]
                    and item["fixture_verified"] is True
                    and item["completed_role_probes"] == plan["session_caps"]
                    and item["upstream_summary_present"] is True):
                return
        except (OSError, ValueError, KeyError, TypeError):
            continue
    raise ValueError("Run aethel evolve --rehearse for the current plan before approval")


def require_auth_evidence(directory, plan, linux_user):
    for path in directory.glob("pilot-preflight-*/result.json"):
        try:
            item = json.loads(path.read_text(encoding="utf-8"))
            if (item["status"] == "authenticated_preflight_passed"
                    and item["model_sessions"] == 0 and item["linux_user"] == linux_user
                    and item["plan_sha256"] == plan["plan_sha256"]):
                return
        except (OSError, ValueError, KeyError, TypeError):
            continue
    raise ValueError("Run aethel evolve --preflight as the same Linux user before approval")
