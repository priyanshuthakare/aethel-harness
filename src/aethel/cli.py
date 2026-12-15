"""Aethel's project-local command line."""

import argparse
import hashlib
import os
import json
import sqlite3
import sys
import uuid
from pathlib import Path

from . import __version__
from .agent_service import run_turn, select_opencode_provider, settings
from .backends import BACKENDS, NativeCLI
from .calibration import calibration_plan
from .codex import PROFILES
from .context import ROOT, catalog
from .credential_check import check_credentials, check_hermit_guard, check_linux_auth, run_hermit_pilot
from .experiment_plan import experiment_plan
from .hermit_backend import image_status, run_demo
from .installer import install as install_launcher, status as launcher_status, uninstall as uninstall_launcher
from .learning import CAUSES, CATEGORIES, TEMPLATES, VERDICTS, Learning, Thresholds, evaluation
from .registry import Registry
from .research_network import network_check
from .runtime import project_id
from .beta import doctor
from .session_gate import check_budget
from .sessions import Sessions
from .smoke_plan import smoke_plan
from .wsl_backends import check_backend_isolation
from .wsl_codex import check_isolation
from .state import KINDS, STATUSES, State


def id_arg(parser):
    parser.add_argument("id")
    return parser


def _antigravity_readiness(report):
    from .antigravity_profile import readiness
    from .wsl_backends import BACKEND_PROOFS, backend_proof_ready, linux_location

    proof = {}
    if backend_proof_ready("antigravity"):
        try:
            proof = json.loads(BACKEND_PROOFS["antigravity"].read_bytes())
        except (OSError, ValueError):
            pass
    return {"antigravity_readiness": readiness(
        proof, authenticated=(report.get("wsl_auth_status") or report.get("auth_state")) == "signed_in",
        discovered=bool(linux_location("antigravity")),
    )}


def parser():
    cli = argparse.ArgumentParser(prog="aethel", description="Local subscription-backed agent workspace")
    cli.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    cli.add_argument("--state", type=Path, default=ROOT / ".aethel", help="Local state directory")
    cwd = Path.cwd().resolve()
    scope = hashlib.sha256(os.fsencode(os.path.normcase(str(cwd)))).hexdigest()[:16]
    cli.add_argument("--project", default="default" if cwd == ROOT else "dir-" + scope,
                     help="Project scope for runs and memory (defaults to the current directory)")
    cli.add_argument("--json", action="store_true", help="Emit compact JSON")
    commands = cli.add_subparsers(dest="command")
    tui_cmd = commands.add_parser("interactive", help="Open the persistent terminal session")
    tui_cmd.add_argument("--plain", action="store_true", help="Use the plain line REPL instead of the Textual TUI")
    for name in ("doctor", "init", "status"):
        commands.add_parser(name)
    isolate = commands.add_parser(
        "isolate-status",
        help="Read existing WSL isolation proof readiness (no live probe)",
    )
    isolate.add_argument("--backend", choices=BACKENDS, default="codex")
    isolate.add_argument(
        "--proof",
        type=Path,
        help="Optional proof JSON path (defaults to .aethel/security/wsl-codex.json)",
    )
    context_cmd = commands.add_parser(
        "context",
        help="Harness-owned tool-output index (context-mode algorithms)",
    )
    context_actions = context_cmd.add_subparsers(dest="action", required=True)
    context_present = context_actions.add_parser("present", help="Index or passthrough tool output")
    context_present.add_argument("--db", type=Path, required=True)
    context_present.add_argument("--call-id", required=True)
    context_present.add_argument("--file", type=Path, required=True)
    context_search = context_actions.add_parser("search", help="Search indexed tool output")
    context_search.add_argument("--db", type=Path, required=True)
    context_search.add_argument("--query", required=True)
    context_search.add_argument("--limit", type=int, default=5)
    evolve = commands.add_parser("evolve", help="Inspect or explicitly approve the fixed Harness² pilot")
    pilot_mode = evolve.add_mutually_exclusive_group()
    pilot_mode.add_argument("--plan", action="store_true")
    pilot_mode.add_argument("--preview", action="store_true", help="Validate the installed Trainer without a model")
    pilot_mode.add_argument("--preflight", action="store_true", help="Check the signed-in account without a task probe")
    pilot_mode.add_argument("--rehearse", action="store_true", help="Run the real Trainer path without credentials or model traffic")
    pilot_mode.add_argument("--approve-plan", metavar="SHA256", help="Authorize one live run of the exact plan")
    evolve.add_argument("--linux-user", help="Ordinary WSL account for an approved pilot")
    commands.add_parser("skills").add_subparsers(dest="action", required=True).add_parser("list")
    configuration = commands.add_parser("config").add_subparsers(dest="action", required=True)
    configuration.add_parser("validate")
    configuration.add_parser("show")
    providers = commands.add_parser("providers").add_subparsers(dest="action", required=True)
    providers.add_parser("list")
    providers.add_parser("status").add_argument("backend", nargs="?", choices=BACKENDS)
    providers.add_parser("doctor").add_argument("backend", nargs="?", choices=BACKENDS)
    connect = providers.add_parser("connect")
    connect.add_argument("backend", choices=BACKENDS)
    connect.add_argument("--wsl", action="store_true", help="Run isolated WSL login where supported")
    providers.add_parser("check").add_argument("backend", choices=BACKENDS)
    providers.add_parser("usage").add_argument("backend", choices=BACKENDS)
    oc_select = providers.add_parser("select-opencode", help="Select an authorized OpenCode provider")
    oc_select.add_argument("provider_id")
    oc_select.add_argument("--allow-metered", action="store_true", help="Explicitly authorize metered API billing")
    smoke = providers.add_parser("smoke-plan")
    smoke.add_argument("backend", choices=BACKENDS)
    smoke.add_argument("--model")
    providers.add_parser("approve-smoke").add_argument("digest")
    model_list = commands.add_parser("models").add_subparsers(dest="action", required=True).add_parser("list")
    model_list.add_argument("--provider", choices=BACKENDS, default="codex")
    model_list.add_argument("--refresh", action="store_true", help="Bypass metadata cache and query native CLI")
    launcher = commands.add_parser("launcher", help="Manage reversible user-level CLI launchers").add_subparsers(dest="action", required=True)
    for act in ("status", "install", "uninstall"):
        sub = launcher.add_parser(act)
        if act != "status":
            sub.add_argument("--dry-run", action="store_true")
            sub.add_argument("--wsl", action="store_true")
            sub.add_argument("--no-windows", action="store_true")
    sessions = commands.add_parser("sessions").add_subparsers(dest="action", required=True)
    sessions.add_parser("list")
    sessions.add_parser("create").add_argument("objective")
    id_arg(sessions.add_parser("rename")).add_argument("name")
    id_arg(sessions.add_parser("inspect"))
    id_arg(sessions.add_parser("handoff"))
    continuation = id_arg(commands.add_parser("resume", help="Send a new turn using a local session handoff"))
    continuation.add_argument("task", nargs="?")
    continuation.add_argument("--provider", choices=BACKENDS)
    continuation.add_argument("--model")
    continuation.add_argument("--reasoning")
    hermit = commands.add_parser("hermit", help="Check or run fixed upstream offline demos")
    offline = hermit.add_subparsers(dest="action", required=True)
    offline.add_parser("status")
    offline.add_parser("offline")
    offline.add_parser("harness2-demo")
    offline.add_parser("prepare")
    offline.add_parser("network-check").add_argument("--native", action="store_true")
    offline.add_parser("budget-check")
    offline.add_parser("guard-check")
    offline.add_parser("exec-check")
    offline.add_parser("auth-check").add_argument("--linux-user")
    offline.add_parser("credential-check").add_argument("--nested", action="store_true")
    execute = commands.add_parser("run", help="Submit one read-only Codex turn")
    execute.add_argument("task")
    execute.add_argument("--workspace", type=Path)
    execute.add_argument("--provider", choices=BACKENDS)
    execute.add_argument("--model")
    execute.add_argument("--reasoning")
    execute.add_argument("--profile", choices=PROFILES, default="execution")
    execute.add_argument("--timeout", type=int)
    execute.add_argument("--skill", action="append", default=[])
    execute.add_argument("--require-tool", action="append", default=[], help="Require a verified native tool name")
    execute.add_argument("--expect-answer", help="Require this exact final answer after trimming whitespace")
    execute.add_argument("--no-memory", action="store_true")
    execute.add_argument("--category", choices=CATEGORIES)
    execute.add_argument("--template", choices=TEMPLATES, help="Apply a local task template")
    commands.add_parser("templates", help="List ordinary task templates")
    runs = commands.add_parser("runs").add_subparsers(dest="action", required=True)
    runs.add_parser("list")
    id_arg(runs.add_parser("inspect"))
    id_arg(runs.add_parser("cancel"))
    feedback = id_arg(runs.add_parser("feedback", help="Record explicit user feedback"))
    feedback.add_argument("verdict", choices=VERDICTS)
    feedback.add_argument("--cause", choices=CAUSES, default="unknown")
    feedback.add_argument("--note", default="")
    feedback.add_argument("--provenance", required=True)
    assess = id_arg(runs.add_parser("evaluate", help="Record an assessment against explicit criteria"))
    assess.add_argument("--score", type=float)
    assess.add_argument("--schema", choices=("valid", "invalid"))
    assess.add_argument("--constraints-met", type=int)
    assess.add_argument("--constraints-total", type=int)
    assess.add_argument("--source", required=True)
    assess.add_argument("--provenance", required=True)
    learning = commands.add_parser("learn", help="Review local evidence and prepare baseline plans")
    analysis = learning.add_subparsers(dest="action", required=True)
    for action in ("list", "inspect"):
        view = analysis.add_parser(action)
        if action == "inspect":
            id_arg(view)
        view.add_argument("--correctness", type=float, default=1.0)
        view.add_argument("--repeats", type=int, default=2)
        view.add_argument("--similarity", type=float, default=0.5)
        view.add_argument("--tool-errors", type=int, default=2)
        view.add_argument("--slow-seconds", type=float, default=120)
        view.add_argument("--session-budget", type=int, default=8)
    analysis.add_parser("plan", help="Prepare a training-split baseline plan without execution").add_argument("task", nargs="+")
    proposal = id_arg(analysis.add_parser("propose", help="Stage a routing change from missing-skill feedback"))
    proposal.add_argument("--skill", required=True)
    proposal.add_argument("--keyword", required=True)
    memory = commands.add_parser("memory").add_subparsers(dest="action", required=True)
    add = memory.add_parser("add")
    add.add_argument("body")
    add.add_argument("--kind", choices=KINDS, default="semantic")
    add.add_argument("--status", choices=STATUSES, default="unverified")
    add.add_argument("--source", required=True)
    add.add_argument("--provenance", required=True)
    add.add_argument("--tag", action="append", default=[])
    add.add_argument("--sensitivity", choices=("private", "restricted"), default="private")
    add.add_argument("--ttl-days", type=int)
    search = memory.add_parser("search")
    search.add_argument("query")
    search.add_argument("--kind", choices=KINDS)
    search.add_argument("--verified", action="store_true")
    memory.add_parser("export")
    id_arg(memory.add_parser("delete"))
    adapters = commands.add_parser("adapters").add_subparsers(dest="action", required=True)
    adapters.add_parser("list")
    adapters.add_parser("stage").add_argument("file", type=Path)
    id_arg(adapters.add_parser("export"))
    diff = adapters.add_parser("diff")
    diff.add_argument("before")
    diff.add_argument("after")
    for action in ("promote", "rollback"):
        id_arg(adapters.add_parser(action)).add_argument("--approve", action="store_true", required=True)
    id_arg(commands.add_parser("evaluate", help="Compare candidate skill routing with the active adapter"))
    return cli


def memory_command(state, project, args):
    if args.action == "add":
        return {"id": state.put_memory(project, args.kind, args.body, args.source, args.provenance,
                                       args.tag, args.status, args.sensitivity, args.ttl_days)}
    if args.action == "search":
        return state.memory(project, args.query, kind=args.kind, verified=args.verified)
    if args.action == "delete":
        if not state.delete_memory(project, args.id):
            raise ValueError("Memory ID was not found in this project")
        return {"deleted": args.id}
    return state.memory(project, limit=None)


def adapter_command(registry, project, args):
    if args.action == "list":
        return {"active": registry.active(project), "versions": registry.list()}
    if args.action == "stage":
        with args.file.open(encoding="utf-8") as source:
            data = source.read(7001)
        if len(data) > 7000:
            raise ValueError("Adapter exceeds the size limit")
        return {"candidate": registry.stage(project, json.loads(data))}
    if args.action == "export":
        return registry.export(args.id)
    if args.action == "diff":
        before, after = registry.export(args.before), registry.export(args.after)
        return {skill: {"before": before.get(skill), "after": after.get(skill)}
                for skill in sorted(before.keys() | after.keys()) if before.get(skill) != after.get(skill)}
    return registry.deploy(project, args.id, args.action)


def dispatch(args):
    project = project_id(args.project)
    if args.command == "isolate-status":
        from .isolate_status import status_for_backend

        return status_for_backend(args.backend, proof_path=args.proof)
    if args.command == "context":
        from .context_budget import ContextBudgetStore, load_constants

        store = ContextBudgetStore(args.db, load_constants())
        try:
            if args.action == "present":
                text = args.file.read_text(encoding="utf-8", errors="replace")
                presented = store.present_tool_result(args.call_id, text)
                return {
                    "call_id": args.call_id,
                    "input_bytes": len(text.encode("utf-8", errors="replace")),
                    "presented_bytes": len(presented.encode("utf-8", errors="replace")),
                    "presented": presented,
                }
            hits = store.search(args.query, limit=args.limit)
            return {"query": args.query, "hits": hits}
        finally:
            store.close()
    if args.command == "doctor":
        return doctor()
    if args.command == "skills":
        return catalog()
    if args.command == "templates":
        return TEMPLATES
    if args.command == "launcher":
        if args.action == "status":
            return launcher_status()
        if args.action == "install":
            return install_launcher(dry_run=args.dry_run, windows=not args.no_windows, wsl=args.wsl)
        return uninstall_launcher(dry_run=args.dry_run, windows=not args.no_windows, wsl=args.wsl)
    if args.command == "models":
        config = settings(State(args.state)) if args.state.exists() else {"allowed_opencode_providers": []}
        return NativeCLI(args.provider).models(
            detailed=True,
            refresh=args.refresh,
            use_cache=not args.refresh,
            allowed_opencode_providers=config.get("allowed_opencode_providers", []),
        )
    if args.command == "providers":
        if args.action == "check":
            res = check_isolation() if args.backend == "codex" else check_backend_isolation(args.backend)
            from . import provider_cache

            provider_cache.invalidate(args.backend)
            return res
        if args.action == "usage":
            return NativeCLI(args.backend).usage()
        if args.action == "select-opencode":
            return select_opencode_provider(State(args.state), args.provider_id, allow_metered=args.allow_metered)
        if args.action == "smoke-plan":
            return smoke_plan(args.backend, args.model)
        if args.action == "approve-smoke":
            plan = smoke_plan("codex")
            if args.digest != plan["plan_sha256"]:
                raise ValueError("The approval must match the exact current Codex smoke plan")
            from .wsl_codex import proof_ready

            state = State(args.state)
            smoke_project = "aethel-smoke"
            if not proof_ready() or Registry(state).selected(smoke_project) != ("seed", {}):
                raise ValueError("The smoke plan requires verified WSL isolation and the seed adapter")
            receipt = state.root / "smoke-approvals" / args.digest
            receipt.mkdir(mode=0o700, parents=True, exist_ok=False)
            (receipt / "plan.json").write_text(json.dumps(plan, indent=2), encoding="utf-8")
            return run_turn(state, smoke_project, plan["task"], workspace=ROOT / plan["workspace"],
                            backend="codex", model=plan["model"], effort=plan["reasoning"],
                            timeout=plan["deadline_seconds"], category="software", memory=False)
        if args.action == "connect":
            outcome = NativeCLI(args.backend).connect(wsl=args.wsl)
            if args.wsl and outcome.get("login_command_exit_code") == 0 and args.backend == "antigravity":
                from .agent_service import enable_backend

                enable_backend(State(args.state), "antigravity")
            return outcome
        cfg = settings(State(args.state)) if args.state.exists() else None
        if args.action == "doctor":
            from .wsl_backends import wsl_batch_auth

            names = (args.backend,) if args.backend else BACKENDS
            batch = wsl_batch_auth() if len(names) > 1 else {}
            reports = [NativeCLI(name).diagnostics(config=cfg, wsl_auth_hint=batch.get(name)) for name in names]
            for report in reports:
                if report["backend"] == "antigravity":
                    report.update(_antigravity_readiness(report))
            return reports
        names = BACKENDS if args.action == "list" or not args.backend else (args.backend,)
        reports = []
        batch = {}
        if args.action == "status" and len(names) > 1:
            from .wsl_backends import wsl_batch_auth

            batch = wsl_batch_auth()
        for name in names:
            backend = NativeCLI(name)
            report = backend.capabilities(
                include_wsl_auth=(args.action == "status"), config=cfg, wsl_auth_hint=batch.get(name),
            )
            if args.action == "status":
                report["authentication"] = ({"status": report["wsl_auth_status"]} if name == "codex" else backend.auth())
            if name == "antigravity":
                report.update(_antigravity_readiness(report))
            reports.append(report)
        return reports
    if args.command == "evolve":
        if args.plan:
            return experiment_plan()
        if args.preview:
            return run_hermit_pilot(preview=True, approval=None, linux_user=None, evidence=args.state)
        if args.preflight or args.rehearse:
            report = run_hermit_pilot(preview=False, preflight=args.preflight, rehearse=args.rehearse,
                                      approval=None, linux_user=args.linux_user, evidence=args.state)
            state = State(args.state)
            mode = "rehearsal" if args.rehearse else "preflight"
            directory = state.root / f"pilot-{mode}-{uuid.uuid4().hex}"
            directory.mkdir(mode=0o700)
            output = directory / "result.json"
            output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
            return dict(report, report_path=str(output))
        if args.approve_plan:
            plan = experiment_plan()
            if args.approve_plan != plan["plan_sha256"]:
                raise ValueError("Approval must match the current plan digest")
            raise ValueError("The fixed benchmark pilot is closed. A future live plan needs a measured learning opportunity.")
        raise ValueError("Live training requires explicit approval. Use aethel evolve --plan or --preview.")
    if args.command == "hermit":
        if args.action == "status":
            return image_status()
        if args.action == "network-check" and not args.native:
            return network_check()
        if args.action == "budget-check":
            state = State(args.state)
            return check_budget(state.root / f"budget-check-{uuid.uuid4().hex}")
        if args.action == "credential-check":
            return check_credentials(nested=args.nested)
        if args.action == "auth-check":
            return check_linux_auth(args.linux_user)
        if args.action in ("guard-check", "exec-check", "network-check"):
            fingerprint = experiment_plan()["plan_sha256"] if args.action != "guard-check" else None
            report = check_hermit_guard(closed_exec=args.action == "exec-check",
                                       native_egress=args.action == "network-check")
            if fingerprint is not None:
                report["plan_sha256"] = fingerprint
            state = State(args.state)
            directory = state.root / f"{args.action}-{uuid.uuid4().hex}"
            directory.mkdir(mode=0o700)
            output = directory / "result.json"
            output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
            return dict(report, report_path=str(output))
        demo = {"offline": "hermit", "harness2-demo": "harness2", "prepare": "prepare"}[args.action]
        return run_demo(State(args.state), demo)
    state = State(args.state)
    if args.command == "memory":
        return memory_command(state, project, args)
    if args.command == "sessions":
        sessions = Sessions(state, project)
        if args.action == "create":
            return sessions.get(sessions.create(Path.cwd().resolve(), args.objective))
        if args.action == "rename":
            return sessions.rename(args.id, args.name)
        if args.action == "list":
            return sessions.list()
        if args.action == "handoff":
            return sessions.handoff(args.id)
        return {"session": sessions.get(args.id), "turns": sessions.turns(args.id)}
    if args.command == "resume":
        if args.task is None:
            return Sessions(state, project).handoff(args.id)
        return run_turn(state, project, args.task, session=args.id, backend=args.provider,
                        model=args.model, effort=args.reasoning)
    if args.command == "config" and args.action == "show":
        return settings(state)
    if args.command == "learn":
        if args.action == "plan":
            return calibration_plan(Registry(state), project, args.task)
        if args.action == "propose":
            return Learning(state, project).propose_route(args.id, args.skill, args.keyword, Registry(state))
        limits = Thresholds(args.correctness, args.repeats, args.similarity, args.tool_errors,
                            args.slow_seconds, args.session_budget)
        learning = Learning(state, project)
        return learning.inspect(args.id, limits) if args.action == "inspect" else learning.list(limits)
    if args.command == "runs":
        if args.action == "feedback":
            return Learning(state, project).record(args.id, "feedback", "user", args.provenance,
                                                   {"verdict": args.verdict, "cause": args.cause, "note": args.note})
        if args.action == "evaluate":
            schema = None if args.schema is None else args.schema == "valid"
            metrics = evaluation(args.score, schema, args.constraints_met, args.constraints_total)
            return Learning(state, project).record(args.id, "evaluation", args.source, args.provenance, metrics)
        if args.action == "list":
            return state.runs(project)
        if args.action == "cancel":
            if not state.cancel(project, args.id):
                raise ValueError("No cancellable run uses that ID in this project")
            return {"cancellation_requested": args.id}
        matches = state.runs(project, args.id)
        if not matches:
            raise ValueError("Run ID was not found in this project")
        return dict(matches[0], evidence_records=Learning(state, project).records(args.id))
    registry = Registry(state)
    if args.command == "adapters":
        return adapter_command(registry, project, args)
    if args.command == "evaluate":
        return registry.evaluate(project, args.id)
    version, routes = registry.selected(project)
    if args.command == "run":
        return run_turn(state, project, args.task, workspace=args.workspace, backend=args.provider,
                        model=args.model, effort=args.reasoning, profile=args.profile, timeout=args.timeout,
                        skills=args.skill, memory=not args.no_memory,
                        required_tools=args.require_tool, expected_answer=args.expect_answer,
                        category=args.category or args.template or "general", template=TEMPLATES.get(args.template))
    if args.command == "config":
        settings(state)
        for skill in catalog():
            if not (ROOT / "harness" / "skills" / skill / "SKILL.md").is_file():
                raise ValueError(f"Skill missing: {skill}")
        return {"valid": True, "active_adapter": version, "profiles": PROFILES, "sandbox": "read-only"}
    return {"state": str(state.root), "project": project, "active_adapter": version}


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        resume_prompt = args.command == "resume" and args.task is None and sys.stdin.isatty() and not args.json
        if args.command is None or args.command == "interactive" or resume_prompt:
            from .interactive import interactive

            state = State(args.state)
            default = settings(state)["backend"]
            return interactive(state, project_id(args.project), backend=(args.provider or default) if resume_prompt else default,
                               session=args.id if resume_prompt else None,
                               plain=bool(getattr(args, "plain", False)))
        result = dispatch(args)
    except (ValueError, OSError, sqlite3.Error) as exc:
        error = {"error": str(exc)}
        if args.json:
            print(json.dumps(error))
        else:
            print(f"aethel: {exc}", file=sys.stderr)
        return 1
    if args.command == "doctor":
        if args.json:
            print(json.dumps(result))
        else:
            for check in result["checks"]:
                marker = "OK" if check["ok"] else "FIX" if check["required"] else "INFO"
                print(f"{marker:4}  {check['check']}  {check['fix']}".rstrip())
        return int(not result["ready"])
    print(json.dumps(result, ensure_ascii=True, indent=None if args.json else 2))
    if args.command == "evolve":
        if args.approve_plan:
            return int(result["status"] != "finished")
        if args.rehearse:
            return int(result["status"] != "rehearsal_passed")
    if args.command == "providers":
        if args.action == "connect":
            return int(result["login_command_exit_code"] != 0)
        if args.action == "approve-smoke":
            return int(result["status"] != "completed")
    return int(args.command in {"run", "resume"} and "status" in result and result["status"] != "completed")

