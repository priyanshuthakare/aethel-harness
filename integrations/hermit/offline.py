"""Run pinned upstream demos inside Aethel's networkless container."""

import json
import shutil
import subprocess
import sys
from importlib.metadata import version
from pathlib import Path
from types import SimpleNamespace

OUT = Path("/out")
EXAMPLE = Path("/opt/hermit/docs/_examples/first_training")


def command(*args):
    subprocess.run(args, check=True)


def hermit():
    output = Path("/tmp/hermit-results")
    fixture = Path("/tmp/first_training")
    shutil.copytree(EXAMPLE, fixture)
    args = ["--config", str(fixture / "run.yaml")]
    overrides = [f"trainer.output_dir={output}", "sandbox.enforce=best_effort"]
    command("hermit", "check", *args, *overrides)
    command("hermit", "eval", *args, "--adapter", "none", *overrides)
    command("hermit", "train", *args, *overrides)
    command("hermit", "eval", *args, "--adapter", "final", *overrides)
    run = output / "first-training"
    learned = run / "checkout"
    deployment = Path("/tmp/deployment")
    command("hermit", "deploy", "--adapter", str(learned), "--workspace",
            str(deployment), "--host", "codex")
    baseline, final = (json.loads((run / "eval" / name / "summary.json").read_text())
                       for name in ("none", "final"))
    instructions = (deployment / "AGENTS.md").read_text(encoding="utf-8")
    if (baseline["mean_score"] != 0 or final["mean_score"] != 1 or "uppercase" not in instructions
            or baseline["errors"] or final["errors"]):
        raise ValueError("Hermit's official example did not produce its expected result")
    shutil.copytree(run, OUT / "hermit", ignore=shutil.ignore_patterns(".git"))
    shutil.copytree(deployment, OUT / "deployment")
    return {"baseline": baseline, "final": final, "adapter": "hermit/checkout",
            "deployment": "deployment/AGENTS.md"}


def harness2():
    from hermit.agent.evolver.methods.harness2_upstream.evolver import Harness2UpstreamEvolver

    editor = {"backend": "codex", "login": "chatgpt", "model": "gpt-6.2-sol",
              "effort": "medium", "k": 1, "session_timeout_s": 120}
    Harness2UpstreamEvolver().setup(SimpleNamespace(params=editor))
    work = Path("/tmp/harness2")
    command("harness2-demo", "--output", str(work), "--k", "1", "--mode", "parallel")
    shutil.copytree(work, OUT / "harness2")
    return {"report": "harness2/demo.json", "k": 1, "mode": "parallel",
            "hermit_method": "harness2_upstream", "editor_setup": editor}


if __name__ == "__main__":
    demo = sys.argv[1]
    if demo == "prepare":
        from prepare import prepare

        results = prepare(OUT)
    else:
        results = {"hermit": hermit, "harness2": harness2}[demo]()
    results.update(demo=demo, model_sessions=0, hermit_version=version("hermit-harness"),
                   harness2_version=version("harness2"))
    (OUT / "result.json").write_text(json.dumps(results, indent=2) + "\n")

