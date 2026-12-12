"""Exercise pinned Hermit's actual role launch paths using an offline guard."""

import json
import os
import shutil
import socket
import sys
import tarfile
import tempfile
from pathlib import Path
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))

from src.aethel.admission_broker import admission_sockets
from src.aethel.session_gate import SessionGate


def install_probe_runtime(archive, destination):
    allowed = ("usr/local/lib/python3.12/site-packages", "opt/hermit/hermit")
    with tarfile.open(archive) as source:
        files = source.getmembers()
        if any(not any(member.name == path or member.name.startswith(path + "/")
                       for path in allowed) for member in files):
            raise ValueError("The local Hermit runtime archive contains an unexpected path")
        source.extractall(destination, members=files, filter="data")
    return [destination / "opt" / "hermit", destination / allowed[0]]


def reports(paths, role):
    failures = []
    for path in paths:
        if not path.is_file():
            continue
        for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
            if line.startswith("Aethel launch blocked:"):
                failures.append(line[:850])
                continue
            try:
                report = json.loads(line)
            except ValueError:
                continue
            if isinstance(report, dict) and report.get("aethel_guard_probe") == role:
                return report
    detail = "; ".join(failures)[-1200:] or "no guarded probe event"
    raise ValueError(f"Hermit {role} path did not reach the guarded sandbox: {detail}")


def guarded_paths(root, source, codex, control, workspaces, mode):
    import yaml
    from harness2.core.spec import ChannelSpec
    from hermit.agent.evolver.methods.harness2_upstream.channel import FrameworkProposer
    from hermit.agent.evolver.methods.harness2_upstream.evolver import Harness2UpstreamEvolver
    from hermit.config import Config
    from hermit.isolate import SandboxedAgent
    from hermit.sandbox import AllowlistProxy, Sandbox

    case = root / "case"
    shutil.copytree(source, case)
    config_path = case / "guard-probe.yaml"
    original = yaml.safe_load((case / "run.yaml").read_text(encoding="utf-8"))
    original.pop("start_from", None)
    allowed_hosts = ["chatgpt.com", "auth.openai.com"] if mode == "egress-check" else []
    original["environment"] = {
        "runner": "sandbox", "network": "no-network", "read": [str(control)],
    }
    if allowed_hosts:
        original["environment"].update(network="allowlist", allowed_hosts=allowed_hosts)
    original["agent"]["codex"]["bin"] = str(control / "acting")
    original["agent"]["codex"]["timeout_s"] = 24
    original["agent"]["timeout_min"] = 0.5
    original["evolver"]["params"]["claude_bin"] = str(control / "editor")
    original["sandbox"]["evolver"]["allowed_hosts"] = allowed_hosts
    config_path.write_text(yaml.safe_dump(original, sort_keys=False), encoding="utf-8")
    config = Config.load(config_path)
    # Neither upstream role may provision a real authentication file in this run.
    config.data["agent"]["params"].pop("login", None)
    actor = SandboxedAgent(config, "acting", records=None, work_root=workspaces / "acting")
    task = json.loads((case / "tasks.jsonl").read_text(encoding="utf-8"))
    actual_hosts = actor.allow_proxy.hosts if actor.allow_proxy else set()
    if actual_hosts != set(allowed_hosts) or actor.sandbox.network != "isolated":
        actor.close()
        raise ValueError("The actor's network grants differ from the probe plan")
    try:
        actor(task, None)
    except RuntimeError as error:
        raise ValueError(f"The upstream acting worker stopped: {str(error)[-1800:]}") from error
    finally:
        actor.close()
    acting = reports([*workspaces.rglob("agent-codex.jsonl"),
                      *case.rglob("worker.log")], "acting")

    settings = dict(config.data["evolver"]["params"])
    settings.pop("login", None)
    settings["probe_absent"] = [str(root / "private"), str(root / "ledger")]
    proxy = AllowlistProxy(allowed_hosts) if allowed_hosts else None
    sandbox = Sandbox(readable=[control], writable=[workspaces],
                      env_allow=[], network="allowlist" if proxy else "no-network",
                      allow=allowed_hosts, proxy_url=proxy.url if proxy else None,
                      enforce="required")
    ctx = SimpleNamespace(sandbox=sandbox, params=settings)
    editor_box = Harness2UpstreamEvolver._sandbox(ctx)
    Harness2UpstreamEvolver._assert_hidden(editor_box, str(control / "editor"),
                                             [root / "private", root / "ledger"])
    editor = workspaces / "editor"
    editor.mkdir()
    proposer = FrameworkProposer(
        spec=ChannelSpec("claude_cli", settings["model"], effort=settings["effort"], timeout=24),
        audit_dir=root / "audit", attempts=1, params=settings, sandbox=editor_box,
    )
    try:
        proposer._codex_cli(editor, "Offline launcher probe", "Follow the experiment constraints.", 24)
    finally:
        editor_box.close()
        sandbox.close()
        if proxy is not None:
            proxy.close()
    editing = reports([editor / ".session.out", editor / ".session.err"], "editor")
    return {"acting": acting, "editor": editing}


def main():
    if sys.version_info[:2] != (3, 12):
        raise ValueError("The pinned native probe runtime requires Python 3.12")
    codex = Path(sys.argv[1]).resolve(strict=True)
    archive = Path(sys.argv[2]).resolve(strict=True)
    mode = "closed-exec" if "--closed-exec" in sys.argv[3:] else "offline"
    if "--egress-check" in sys.argv[3:]:
        mode = "egress-check"
    with tempfile.TemporaryDirectory(prefix="aethel-guard-", dir="/var/tmp") as scratch:
        root = Path(scratch)
        dependency_paths = install_probe_runtime(archive, root / "runtime")
        sys.path[:0] = [str(path) for path in dependency_paths]
        os.environ.clear()
        os.environ.update({
            "PATH": f"{codex.parent}:{codex.parent.parent / 'codex-resources'}:/usr/bin:/bin",
            "HOME": str(root / "home"),
            "CODEX_HOME": str(root / "home" / ".codex"),
            "LANG": "C.UTF-8",
            "PYTHONPATH": os.pathsep.join(map(str, dependency_paths)),
            "PYTHONDONTWRITEBYTECODE": "1",
        })
        (root / "home").mkdir()
        workspaces, private, control = (root / name for name in ("work", "private", "control"))
        for path in (workspaces, private, control):
            path.mkdir(mode=0o700)
        (private / "answer.json").write_text("dummy protected answer", encoding="utf-8")
        # Hermit binds the pinned editor executable's installation read-only.
        # Stage the CLI and bundled sandbox alongside the two guard entry points.
        release = control / "release"
        for subdir in ("bin", "codex-resources"):
            (release / subdir).mkdir(parents=True)
        bundled_bwrap = codex.parent.parent / "codex-resources" / "bwrap"
        shutil.copyfile(codex, release / "bin" / "codex")
        shutil.copyfile(bundled_bwrap, release / "codex-resources" / "bwrap")
        codex = release / "bin" / "codex"
        codex.chmod(0o500)
        (release / "codex-resources" / "bwrap").chmod(0o500)
        for helper in ("credential_probe.py", "exec_config_probe.py"):
            shutil.copyfile(HERE / helper, control / helper)
        shim = (HERE / "guarded_codex.py").read_text(encoding="utf-8")
        for role in ("acting", "editor"):
            launch = control / role
            launch.write_text("#!/usr/bin/python3\n" + shim, encoding="utf-8")
            launch.chmod(0o500)
        gate = SessionGate.create(root / "ledger", wall_seconds=120)
        with socket.create_server(("127.0.0.1", 0)) as listener, admission_sockets(control, gate):
            (control / "probe.json").write_text(json.dumps({
                "mode": mode, "port": listener.getsockname()[1], "model": "gpt-6.2-sol",
                "private": str(private), "workspaces": str(workspaces), "codex": str(codex),
            }), encoding="utf-8")
            results = guarded_paths(root, HERE / "one_task", codex, control, workspaces, mode)
        counts = gate.counts()
        if any(info["issued"] != 1 or info["active"] for info in counts.values()):
            raise ValueError(f"Unexpected admissions from the actual role launchers: {counts}")
    return {"scope": "Pinned Hermit actor worker and Harness² Codex editor channel",
            "mode": mode, "roles": results, "admissions": counts, "model_sessions": 0, "live_ready": False}


if __name__ == "__main__":
    try:
        print(json.dumps(main()))
    except (OSError, RuntimeError, ValueError) as error:
        print(str(error), file=sys.stderr)
        raise SystemExit(1)

