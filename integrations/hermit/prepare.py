"""Prepare and validate a single custom Harness2 fixture without launching agents."""

import json
import shutil
from pathlib import Path
from types import SimpleNamespace

import hermit
import yaml
from hermit.agent.acting.workspace import base_agent
from hermit.agent.evolver.methods.harness2_upstream.evolver import Harness2UpstreamEvolver
from hermit.common import load_callable
from hermit.config import Config
from hermit.spec import check_spec
from hermit.task import RunOutput

from candidate_guard import scaffold, validate_adapter

SOURCE = Path("/opt/aethel/one_task")
TEMPLATE = Path(hermit.__file__).parent / "adapter" / "templates" / "harness2_codex"
SEED = "Use the supplied input and follow the requested output format. Check signed arithmetic."
EXPECTED = {"invoice-smoke": (2375, 3), "invoice-holdout": (615, 3)}


def prepare(output):
    bundle = Path("/tmp/harness2-case")
    shutil.copytree(SOURCE, bundle)
    seed = bundle / "seed"
    shutil.copytree(TEMPLATE, seed, ignore=shutil.ignore_patterns("__pycache__"))
    for filename in ("AGENTS.md", "ADAPTER.md"):
        (seed / filename).write_text(SEED + "\n", encoding="utf-8")
    fixed = scaffold(seed)
    validate_adapter(seed, fixed)
    checked = check_spec(seed, TEMPLATE, deploy=True)
    if not checked.passed:
        raise ValueError(f"Generated seed failed the upstream adapter spec: {checked.issues}")

    settings = Config.load(bundle / "run.yaml").data
    if settings["evolver"]["name"] != "harness2_upstream" or settings["template"] != "harness2-codex@1.1":
        raise ValueError("Unexpected upstream method or template")
    params = settings["evolver"]["params"]
    Harness2UpstreamEvolver().setup(SimpleNamespace(params=params))
    if (settings["agent"]["concurrency"], settings["data"]["step_size"],
            settings["trainer"]["epochs"], params["k"]) != (1, 1, 1, 1):
        raise ValueError("The experiment configuration exceeds the one-task plan")
    if settings["sandbox"]["enforce"] != "required":
        raise ValueError("The live case requires sandbox enforcement")

    task = json.loads((bundle / "tasks.jsonl").read_text(encoding="utf-8"))
    heldout = json.loads((bundle / "private" / "heldout.jsonl").read_text(encoding="utf-8"))
    stream = (bundle / "stream.txt").read_text(encoding="utf-8").splitlines()
    if stream != [task["id"]] or heldout["id"] in stream:
        raise ValueError("The live stream must exclude the held-out fixture")
    judge = load_callable("private/judge.py:score", bundle)
    for row in (task, heldout):
        cents, count = EXPECTED[row["id"]]
        valid = json.dumps({"total_cents": cents, "posted_count": count})
        invalid = (
            json.dumps({"total_cents": cents + 1, "posted_count": count}),
            json.dumps({"total_cents": cents, "posted_count": True}),
            f'{{"total_cents":0,"total_cents":{cents},"posted_count":{count}}}',
        )
        if judge(row, RunOutput(output=valid)).score != 1:
            raise ValueError("The trusted judge rejected a known correct answer")
        if any(judge(row, RunOutput(output=raw)).score for raw in invalid):
            raise ValueError("The trusted judge accepted a wrong or ambiguous answer")

    actor = base_agent("codex", settings["agent"]["params"])
    if (actor.settings.get("login") != "chatgpt" or params.get("login") != "chatgpt"
            or actor.settings.get("model") != params.get("model")
            or actor.settings.get("effort") != params.get("effort")
            or params.get("probe_absent") != ["private"]):
        raise ValueError("The case must pair the same subscription model and guard the private path")
    blocked = ["interactive_linux_chatgpt_login", "non_model_credential_isolation_probe",
               "aggregate_launch_limit", "explicit_live_approval"]
    if actor.settings.get("plan_rerun") is not False:
        blocked.append("pinned_hermit_actor_does_not_forward_plan_rerun")
    wsl_plan = bundle / "run.wsl.plan.yaml"
    native = yaml.safe_load((bundle / "run.yaml").read_text(encoding="utf-8"))
    native["environment"] = {
        "runner": "sandbox",
        "network": "allowlist",
        "allowed_hosts": ["chatgpt.com", "auth.openai.com"],
    }
    wsl_plan.write_text(yaml.safe_dump(native, sort_keys=False), encoding="utf-8")
    linux = Config.load(wsl_plan).data
    if linux["environment"]["image"] or linux["sandbox"]["enforce"] != "required":
        raise ValueError("The WSL plan must keep its native sandbox mandatory")
    shutil.copytree(bundle, output / "case")
    return {"case": "case/run.yaml", "wsl_plan": "case/run.wsl.plan.yaml", "stream_tasks": 1, "separate_heldout_tasks": 1,
            "template": "harness2-codex@1.1", "method": "harness2_upstream",
            "planned_sessions": {"acting": 4, "editor_side": 4},
            "candidate_policy": "instruction-and-skill-text", "fixed_scaffold_files": len(fixed),
            "live_ready": False, "live_blockers": blocked}

