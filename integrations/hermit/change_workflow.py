"""Bind an inert planner specification to a reviewed single-file replacement."""
import json

from .project_patch import apply, approval_digest, digest, inspect, prepare


def stage_change(spec, *, base, replacement, source_run):
    """Planner and builder data are inert. Only this host workflow can apply it."""
    if not spec["requirements"] or not spec["acceptance"]:
        raise ValueError("Requirements and acceptance criteria are required")
    proposal = prepare(spec["project"], spec["workspace"], spec["path"], base, replacement, source_run)
    if digest(base.encode()) != spec["base_sha256"]:
        raise ValueError("Builder base differs from planner revision")
    proposal["source_run"] = json.dumps({"builder_run": source_run,
                                          "specification": digest(json.dumps(spec, sort_keys=True).encode())},
                                         sort_keys=True)
    return {"specification": spec, "proposal": proposal, "approval": approval_digest(proposal),
            "diff": inspect(proposal)}


def apply_change(staged, supplied_approval, *, project, root):
    proposal = staged["proposal"]
    if stage_change(staged["specification"], base=proposal["base"], replacement=proposal["replacement"],
                    source_run=json.loads(proposal["source_run"])["builder_run"]) != staged:
        raise ValueError("Staged proposal or specification changed")
    path = proposal["path"]
    if path.endswith(".py"):
        compile(proposal["replacement"], path, "exec")
        verification = "python_compile_passed"
    elif path.endswith(".json"):
        json.loads(proposal["replacement"])
        verification = "json_parse_passed"
    else:
        raise ValueError("No deterministic verifier for this file type")
    rollback = apply(proposal, supplied_approval, project=project, root=root)
    return {"verification": verification, "rollback": rollback, "rollback_approval": approval_digest(rollback)}

