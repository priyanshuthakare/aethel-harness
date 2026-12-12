"""Run the fixed upstream one-task pilot with a single explicit plan approval."""

import hashlib
import io
import json
import os
import pwd
import shutil
import signal
import socket
import sys
import tempfile
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from auth_check import check as check_auth
from candidate_guard import LAYOUT_READMES, SKILL, RejectedAdapter, scaffold, validate_adapter
from guard_check import HERE, ROOT, install_probe_runtime

from src.aethel.admission_broker import admission_sockets
from src.aethel.credential_check import LINUX_CODEX, NATIVE_RUNTIME
from src.aethel.experiment_plan import (BENCHMARK, SEED_TEXT, TRAIN_TASK, experiment_plan,
                                       require_auth_evidence, require_probe_evidence)
from src.aethel.session_gate import SessionGate

def normalize_template_readmes(template):
    # Harness² writes its stubs with LF. Use the same bytes in Hermit's fixed-file reference.
    for name in sorted(LAYOUT_READMES):
        path = template / name
        data = path.read_bytes()
        canonical = data.replace(b"\r\n", b"\n")
        if canonical != data:
            path.write_bytes(canonical)


def configure(case, control, login_root, ledger_dir, plan):
    import hermit
    import yaml
    from hermit.config import Config

    seed = case / "seed"
    template = Path(hermit.__file__).parent / "adapter" / "templates" / "harness2_codex"
    normalize_template_readmes(template)
    shutil.copytree(template, seed, ignore=shutil.ignore_patterns("__pycache__"))
    for filename in ("AGENTS.md", "ADAPTER.md"):
        (seed / filename).write_text(SEED_TEXT + "\n", encoding="utf-8")
    fixed = scaffold(seed)
    validate_adapter(seed, fixed)

    task = next(item for item in json.loads((BENCHMARK / "train/tasks.json").read_text(encoding="utf-8"))
                if item["id"] == TRAIN_TASK)
    expected = json.loads((BENCHMARK / "private/train.json").read_text(encoding="utf-8"))[TRAIN_TASK]
    (case / "tasks.jsonl").write_text(json.dumps(task) + "\n", encoding="utf-8")
    (case / "stream.txt").write_text(TRAIN_TASK + "\n", encoding="utf-8")
    (case / "private" / "expected.json").write_text(json.dumps({TRAIN_TASK: expected}), encoding="utf-8")
    shutil.copyfile(HERE / "stage_budget.py", case / "stage_budget.py")
    shutil.copyfile(HERE / "phase2_judge.py", case / "private" / "judge.py")
    source = yaml.safe_load((case / "run.yaml").read_text(encoding="utf-8"))
    hosts = plan["model_egress_hosts"]
    source["environment"] = {"runner": "sandbox", "network": "allowlist",
                             "allowed_hosts": hosts, "read": [str(control)],
                             "packages": ["packaging"]}
    source["agent"].setdefault("params", {}).update(login_root=str(login_root))
    source["agent"]["codex"].update(bin=str(control / "acting"), plan_dir=str(login_root / "plan"))
    source["evolver"]["params"].update(
        claude_bin=str(control / "editor"), login_root=str(login_root),
        proposer="stage_budget.py:ReservedProposer",
        plan_dir=str(login_root / "plan"),
        probe_absent=[str(case / "private"), str(BENCHMARK), str(ledger_dir), str(login_root)],
    )
    source["sandbox"]["evolver"]["allowed_hosts"] = hosts
    source["trainer"].update(resume_mode="disable")
    path = case / "authorized-pilot.yaml"
    path.write_text(yaml.safe_dump(source, sort_keys=False), encoding="utf-8")
    config = Config.load(path)
    settings = config.data
    actor, editor = settings["agent"]["params"], settings["evolver"]["params"]
    if (settings["sandbox"]["enforce"] != "required"
            or not settings["sandbox"]["enabled"]
            or actor["login"] != "chatgpt" or editor["login"] != "chatgpt"
            or actor["model"] != plan["model"] or editor["model"] != plan["model"]
            or actor.get("login_root") != str(login_root) or editor.get("login_root") != str(login_root)
            or editor["k"] != 1 or settings["agent"]["concurrency"] != 1
            or settings["trainer"]["epochs"] != 1 or settings["data"]["step_size"] != 1):
        raise ValueError("The generated configuration differs from the approved pilot")
    return config, fixed


def guarded_trainer(config, fixed):
    from hermit.common import RunOutput
    from hermit.isolate import SandboxedAgent
    from hermit.trainer.trainer import Trainer

    class ReadOnlyScaffoldPipeline:
        def __init__(self, pipeline, checkout):
            self.pipeline = pipeline
            self.checkout = checkout

        def refuses(self, needs):
            return self.pipeline.refuses(needs)

        def __call__(self, task, adapter, needs=None):
            try:
                if adapter is None:
                    raise RejectedAdapter("The pilot requires an upstream adapter")
                validate_adapter(adapter, fixed, trusted_checkout=self.checkout)
            except (RejectedAdapter, OSError) as error:
                reason = str(error) if isinstance(error, RejectedAdapter) else type(error).__name__
                return RunOutput(output=None, extra={"session_failed": f"candidate rejected by the pilot gate: {reason}"})
            return self.pipeline(task, adapter, needs=needs)

    class PilotTrainer(Trainer):
        def _snapshot_adapter(self, source):
            if source == self.ws.adapter:
                # The upstream baseline retry needs the same commit exported without Git metadata.
                source = self.run_dir / "rollout_adapter"
            return super()._snapshot_adapter(source)

        def _tools(self, cancel, agent=None):
            tools = super()._tools(cancel, agent)
            check = tools["check_spec"]
            original = check.fn

            def guarded_check(path=None, _snapshot=None):
                take = _snapshot or self._snapshot_adapter

                def validated_snapshot(target):
                    snapshot = take(target)
                    try:
                        validate_adapter(snapshot, fixed)
                    except (RejectedAdapter, OSError):
                        shutil.rmtree(snapshot, ignore_errors=True)
                        raise
                    return snapshot

                try:
                    return original(path=path, _snapshot=validated_snapshot)
                except RejectedAdapter as error:
                    return {"passed": False, "issues": [{"path": "", "check": 1, "problem": str(error)}]}

            check.fn = guarded_check
            return tools

        def _prepare(self):
            super()._prepare()
            if not isinstance(self.pipeline, SandboxedAgent):
                raise ValueError("The pilot requires Harness²'s native sandboxed pipeline")
            self.pipeline.sandbox.probe_absent += [BENCHMARK, self.config.path("private/expected.json")]
            self.pipeline = ReadOnlyScaffoldPipeline(self.pipeline, Path(self.checkout))

    return PilotTrainer(config)


def prepare_shims(control, codex, case, plan, *, live, port=None, read_only=False, roles=("acting", "editor")):
    release = control / "release"
    for subdir in ("bin", "codex-resources"):
        (release / subdir).mkdir(parents=True)
    local_codex = release / "bin" / "codex"
    local_bwrap = release / "codex-resources" / "bwrap"
    for old, new in ((codex, local_codex),
                     (codex.parent.parent / "codex-resources" / "bwrap", local_bwrap)):
        shutil.copyfile(old, new)
        new.chmod(0o500)
    for name in ("credential_probe.py", "exec_config_probe.py"):
        shutil.copyfile(HERE / name, control / name)
    shim = (HERE / "guarded_codex.py").read_text(encoding="utf-8")
    for role in roles:
        path = control / role
        path.write_text("#!/usr/bin/python3\n" + shim, encoding="utf-8")
        path.chmod(0o500)
    descriptor = control / "probe.json"
    descriptor.write_text(json.dumps({
        "mode": "approved-pilot" if live else "fixture" if port is not None else "offline", "model": plan["model"], "plan_sha256": plan["plan_sha256"],
        "private": str(case / "private"), "workspaces": str(case), "codex": str(local_codex),
        "port": port, "read_only": read_only,
    }), encoding="utf-8")
    descriptor.chmod(0o400)


def pilot_home():
    home = Path(pwd.getpwuid(os.getuid()).pw_dir).resolve()
    return home, Path(os.environ.get("CODEX_HOME", home / ".codex")).expanduser().resolve()


def approved_run_root(home, plan):
    storage = (home / ".local" / "state" / "aethel" / "pilots").resolve()
    if not storage.is_relative_to(home):
        raise ValueError("The pilot output directory must stay inside the Linux account home")
    storage.mkdir(mode=0o700, parents=True, exist_ok=True)
    metadata = storage.stat()
    if metadata.st_uid != os.getuid() or metadata.st_mode & 0o077:
        raise ValueError("The pilot output directory must be private to the Linux account")
    run = storage / plan["plan_sha256"]
    try:
        run.mkdir(mode=0o700)
    except FileExistsError as error:
        raise ValueError("This approved plan already has a pilot directory. Inspect its report.") from error
    return run


def stop_at_deadline(signum, frame):
    raise TimeoutError("The approved pilot deadline expired")


def collect_upstream(trainer, run):
    from hermit.redact import redact_tree

    destination = run / "upstream"
    source_root = Path(trainer.run_dir).resolve()
    paths = ("summary.json", "steps.jsonl", "step_0001/step_result.json",
             "step_0001/output/harness2.json", "step_0001/output/report.md")
    for path in paths:
        source = source_root / path
        if (source.is_symlink() or not source.is_file() or not source.resolve().is_relative_to(source_root)
                or source.stat().st_size > 2 * 1024 * 1024):
            continue
        target = destination / path
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
    if destination.exists():
        redact_tree(destination)
    records = destination / "steps.jsonl"
    if records.is_file():
        return [json.loads(line)["status"] for line in records.read_text(encoding="utf-8").splitlines()
                if line.strip()]
    return []


def collect_candidates(trainer, run, fixed):
    from hermit.redact import redact_text
    from hermit.sandbox import read_regular
    from phase2_judge import measure

    root = Path(trainer.run_dir).resolve()
    seed = validate_adapter(trainer.config.path("seed"), fixed)
    executions = root / "step_0001/output/h2/executions"
    expected_path = trainer.config.path("private/expected.json")
    expected = json.loads(expected_path.read_text(encoding="utf-8"))[TRAIN_TASK]
    changes, metrics = {}, {}
    for execution in sorted(executions.glob("*/*/*")):
        label = execution.name
        if label not in {"base1", "inv1", "dom1", "agg1"} or not execution.resolve().is_relative_to(root):
            continue
        raw = read_regular(execution / "run.json", 1 << 20)
        if raw:
            item = json.loads(raw)
            metrics[label] = measure(item.get("output"), expected)
            metrics[label].update(wall_seconds=item.get("wall_s"), execution_failed=item.get("status") == "error")
            trace = read_regular(execution / "log" / "agent-codex.jsonl", 1 << 20)
            if trace is not None:
                tool_calls = 0
                for line in trace.splitlines():
                    try:
                        event = json.loads(line)
                    except ValueError:
                        continue
                    if isinstance(event, dict) and event.get("type") == "item.completed":
                        item = event.get("item")
                        if isinstance(item, dict) and item.get("type") in {
                            "command_execution", "mcp_tool_call", "web_search",
                        }:
                            tool_calls += 1
                metrics[label]["tool_calls_observed"] = tool_calls
        adapter = execution / "adapter"
        if not adapter.is_dir():
            continue
        try:
            files = validate_adapter(adapter, fixed)
        except (RejectedAdapter, OSError):
            continue
        editable = {name: data for name, data in files.items() if name not in fixed}
        if any(redact_text(data.decode("utf-8")) != data.decode("utf-8") for data in editable.values()):
            continue
        changes[label] = {name: hashlib.sha256(data).hexdigest() for name, data in editable.items()
                          if seed.get(name) != data}
        if changes[label]:
            for name, data in files.items():
                target = run / "candidates" / label / name
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(fixed.get(name, data))
    return changes, metrics


def collect_experience(trainer, run):
    from hermit.redact import redact_text
    from hermit.sandbox import read_regular

    root = Path(trainer.run_dir).resolve()
    library = root / "step_0001/state/library"
    files = []
    for path in sorted(library.glob("agg/*/harnesses/*/EXPERIENCE.md")):
        entry = path.parent
        domain = entry.parent.parent
        sources = [domain / "INDEX.md", path, entry / "harness" / "AGENTS.md"]
        sources.extend(item for item in (entry / "harness").glob(".agents/skills/*/SKILL.md")
                       if SKILL.fullmatch(item.relative_to(entry / "harness").as_posix()))
        for source in sources:
            if not source.resolve().is_relative_to(root):
                continue
            content = read_regular(source, 64 * 1024)
            if content is None:
                continue
            target = run / "library" / source.relative_to(library)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(redact_text(content), encoding="utf-8")
            files.append(target.relative_to(run).as_posix())
    return files


def run_trainer(trainer, control, ledger, run, plan, fixed, *, rehearse=False):
    report = {"plan_sha256": plan["plan_sha256"], "run_directory": str(run)}
    result = None
    previous = signal.signal(signal.SIGALRM, stop_at_deadline)
    signal.alarm(120 if rehearse else plan["max_wall_seconds"])
    try:
        with admission_sockets(control, ledger, serialize=True), (run / "trainer.log").open("w", encoding="utf-8") as log:
            try:
                with redirect_stdout(log), redirect_stderr(log):
                    result = trainer.train()
            except (Exception, SystemExit, KeyboardInterrupt) as error:
                log.write(f"\nThe trainer stopped: {type(error).__name__}\n")
                report["trainer_error"] = type(error).__name__
                if rehearse:
                    report["trainer_error_detail"] = str(error)[:500]
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, previous)
    report["admissions"] = ledger.counts()
    report["upstream_summary_present"] = isinstance(result, dict)
    report["upstream_step_statuses"] = collect_upstream(trainer, run)
    changes, report["evaluation_metrics"] = collect_candidates(trainer, run, fixed)
    report["distinct_adapters"] = [label for label, files in changes.items() if files]
    report["candidate_content_changes"] = changes
    report["experience_artifacts"] = collect_experience(trainer, run)
    if rehearse:
        completed = ledger.completed_counts()
        method_report = run / "upstream" / "step_0001" / "output" / "harness2.json"
        details = json.loads(method_report.read_text(encoding="utf-8")) if method_report.is_file() else {}
        fixture = (completed == plan["session_caps"]
                   and report["upstream_step_statuses"] == ["done"]
                   and len(details.get("stages", [])) == 3
                   and all(not stage["fell_back"] for stage in details["stages"])
                   and details.get("selection", {}).get("ok") is True
                   and bool(details.get("library", {}).get("added"))
                   and any(path.endswith("/EXPERIENCE.md") for path in report["experience_artifacts"])
                   and "agg1" in report.get("distinct_adapters", [])
                   and all(not v["active"] for v in report["admissions"].values()))
        passed = fixture and report["upstream_summary_present"]
        report.update(model_sessions=0, completed_role_probes=completed, fixture_verified=fixture,
                      status="rehearsal_passed" if passed else "rehearsal_failed")
        if not passed and method_report.is_file():
            details = json.loads(method_report.read_text(encoding="utf-8"))
            report["role_errors"] = {
                stage["label"]: str(stage["error"])[-500:]
                for stage in details["stages"] if stage.get("error")
            }
            report["run_errors"] = {
                label: str(attempt["error"])[-500:]
                for label, attempt in details["runs"].items() if attempt.get("error")
            }
    else:
        finished = (report["upstream_step_statuses"] == ["done"]
                    and report["upstream_summary_present"]
                    and all(item["issued"] and not item["active"] for item in report["admissions"].values()))
        report["status"] = "finished" if finished else "stopped"
    (run / "report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report


def main():
    if sys.version_info[:2] != (3, 12):
        raise ValueError("The native pilot runtime requires Python 3.12")
    codex, archive = (Path(value).resolve(strict=True) for value in sys.argv[1:3])
    if codex != (ROOT / LINUX_CODEX).resolve() or archive != (ROOT / NATIVE_RUNTIME).resolve():
        raise ValueError("Use the native runtime files identified in the pilot plan")
    plan = experiment_plan()
    preview = sys.argv[3:] == ["--preview"]
    preflight = sys.argv[3:] == ["--preflight"]
    rehearse = sys.argv[3:] == ["--rehearse"]
    live = not (preview or preflight or rehearse)
    linux_user = pwd.getpwuid(os.getuid()).pw_name
    if live:
        if len(sys.argv) != 5 or sys.argv[3] != plan["plan_sha256"]:
            raise ValueError("Explicit approval of the current plan digest is required")
        evidence = (ROOT / sys.argv[4]).resolve()
        if not evidence.is_relative_to(ROOT):
            raise ValueError("Pilot evidence must stay inside the workspace")
        require_probe_evidence(evidence, plan)
        require_auth_evidence(evidence, plan, linux_user)
    if live or preflight:
        if check_auth(codex)["status"] != "chatgpt_file_login_ready":
            raise ValueError("Sign in to Codex as the ordinary WSL user before launching the pilot")
        home, code_home = pilot_home()
    with tempfile.TemporaryDirectory(prefix="aethel-pilot-", dir="/var/tmp") as scratch:
        root = Path(scratch)
        if preview or rehearse:
            home, code_home = root / "home", root / "home" / ".codex"
            home.mkdir()
        dependencies = install_probe_runtime(archive, root / "runtime")
        sys.path[:0] = [str(path) for path in dependencies]
        control, login_root = root / "control", root / "login"
        control.mkdir(mode=0o700)
        login_root.mkdir(mode=0o700)
        os.environ.clear()
        os.environ.update({
            "PATH": f"{codex.parent}:{codex.parent.parent / 'codex-resources'}:/usr/bin:/bin",
            "HOME": str(home), "CODEX_HOME": str(code_home), "LANG": "C.UTF-8",
            "PYTHONPATH": os.pathsep.join(map(str, dependencies)), "PYTHONDONTWRITEBYTECODE": "1",
            "GIT_AUTHOR_NAME": "Aethel", "GIT_AUTHOR_EMAIL": "aethel@localhost",
            "GIT_COMMITTER_NAME": "Aethel", "GIT_COMMITTER_EMAIL": "aethel@localhost",
        })
        run = approved_run_root(home, plan) if live else root / "report"
        case = root / "case"
        shutil.copytree(HERE / "one_task", case, ignore=shutil.ignore_patterns("__pycache__"))
        editor_tmp = case / "tmp"
        editor_tmp.mkdir(mode=0o700)
        os.environ["TMPDIR"] = tempfile.tempdir = str(editor_tmp)
        config, fixed = configure(case, control, login_root, run / "ledger", plan)
        if rehearse:
            run.mkdir(mode=0o700)
            settings = config.data
            settings["agent"]["params"].pop("login")
            settings["evolver"]["params"].pop("login")
            settings["environment"].update(network="no-network", allowed_hosts=[])
            settings["sandbox"]["evolver"]["allowed_hosts"] = []
            (case / "private" / "answer.json").write_text("dummy protected file", encoding="utf-8")
            with socket.create_server(("127.0.0.1", 0)) as listener:
                prepare_shims(control, codex, case, plan, live=False, port=listener.getsockname()[1])
                ledger = SessionGate.create(run / "ledger", wall_seconds=120)
                report = run_trainer(guarded_trainer(config, fixed), control, ledger, run, plan, fixed, rehearse=True)
            report.pop("run_directory")
            return report
        prepare_shims(control, codex, case, plan, live=live)
        if preflight:
            from hermit.settings_check import run_check

            output = io.StringIO()
            with redirect_stdout(output), redirect_stderr(output):
                passed = run_check(config, probe=False, log=lambda line: print(line, file=output))
            if not passed:
                problems = [line for line in output.getvalue().splitlines() if "[PROBLEM]" in line]
                raise ValueError(f"Hermit no-probe check failed: {'; '.join(problems)}")
            return {"status": "authenticated_preflight_passed", "linux_user": linux_user,
                    "plan_sha256": plan["plan_sha256"], "model_sessions": 0}
        trainer = guarded_trainer(config, fixed)
        if preview:
            try:
                trainer._prepare()
            except SystemExit as error:
                message = str(error)
                issues = message.partition("train refuses to start: ")[2].split("; ")
                if not issues or any("there is no Codex login" not in issue for issue in issues):
                    raise ValueError(f"Hermit preview reported a setup blocker: {message}") from error
            else:
                raise ValueError("The sterile preview unexpectedly passed the Trainer login gate")
            finally:
                trainer._close_sandboxes()
            return {"status": "configuration_verified", "plan_sha256": plan["plan_sha256"],
                    "method": trainer.spec.name, "fixed_scaffold_files": len(fixed),
                    "upstream_login_gate": "verified", "model_sessions": 0,
                    "authenticated_launch_verified": False}
        ledger = SessionGate.create(run / "ledger", wall_seconds=plan["max_wall_seconds"])
        return run_trainer(trainer, control, ledger, run, plan, fixed)

if __name__ == "__main__":
    try:
        print(json.dumps(main()))
    except (OSError, ValueError, RuntimeError) as error:
        print(str(error), file=sys.stderr)
        raise SystemExit(1)

