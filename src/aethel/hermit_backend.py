"""Run fixed upstream demos in a disposable, offline Linux container."""

import json
import shutil
import subprocess
import tomllib
import uuid

from .context import ROOT

LOCK_PATH = ROOT / "integrations" / "hermit" / "upstream.lock.toml"
TIME_LIMIT = 150


def pins():
    with LOCK_PATH.open("rb") as source:
        return tomllib.load(source)


def image_status():
    upstream = pins()
    hermit = upstream["hermit"]["commit"]
    harness2 = upstream["harness2"]["commit"]
    tag = f"aethel-hermit:{hermit[:7]}"
    result = {"image": tag, "image_id": None, "hermit": hermit, "harness2": harness2}
    docker = shutil.which("docker")
    if not docker:
        return dict(result, status="docker_missing")
    try:
        image = subprocess.run([docker, "image", "inspect", "--format", "{{json .}}", tag],
                               capture_output=True, timeout=8, check=False)
        if image.returncode:
            return dict(result, status="image_unavailable")
        metadata = json.loads(image.stdout)
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return dict(result, status="docker_unavailable")
    labels = metadata.get("Config", {}).get("Labels") or {}
    if (labels.get("org.opencontainers.image.revision") != hermit
            or labels.get("org.aethel.harness2.revision") != harness2
            or metadata.get("Os") != "linux"):
        return dict(result, status="pin_mismatch")
    identifier = metadata.get("Id")
    if not isinstance(identifier, str) or not identifier.startswith("sha256:"):
        return dict(result, status="image_id_missing")
    return dict(result, status="available", image_id=identifier)


def container_args(docker, image, output, name, demo):
    if demo not in {"hermit", "harness2", "prepare"}:
        raise ValueError("Unknown upstream demo")
    if any(character in str(output) for character in (",", "\n", "\r", '"')):
        raise ValueError("The demo output path contains characters unsupported by Docker mounts")
    return [
        docker, "run", "--rm", "--pull", "never", "--name", name, "--init",
        "--network", "none", "--read-only", "--cap-drop", "ALL",
        "--security-opt", "no-new-privileges", "--user", "65534:65534",
        "--pids-limit", "96", "--memory", "768m", "--cpus", "1",
        "--tmpfs", "/tmp:rw,noexec,nosuid,nodev,size=96m,mode=1777",
        "--mount", f"type=bind,source={output},target=/out", image, demo,
    ]


def run_demo(state, demo):
    status = image_status()
    if status["status"] != "available":
        raise ValueError(f"Hermit demo unavailable ({status['status']}). See docs/HERMIT.md.")
    docker = shutil.which("docker")
    run_id = uuid.uuid4().hex
    name = f"aethel-demo-{run_id}"
    output = (state.root / "hermit" / run_id).resolve()
    output.mkdir(mode=0o700, parents=True)
    args = container_args(docker, status["image_id"], output, name, demo)
    log = output / "run.log"
    try:
        with log.open("wb") as stream:
            process = subprocess.run(args, stdout=stream, stderr=subprocess.STDOUT,
                                     timeout=TIME_LIMIT, check=False)
    except (KeyboardInterrupt, subprocess.TimeoutExpired) as exc:
        try:
            subprocess.run([docker, "stop", "--time", "2", name], capture_output=True,
                           timeout=8, check=False)
        except (OSError, subprocess.TimeoutExpired):
            pass
        raise ValueError(f"Upstream demo interrupted. Run log: {log}") from exc
    if process.returncode:
        raise ValueError(f"Upstream demo exited {process.returncode}. Run log: {log}")
    result_path = output / "result.json"
    if not result_path.is_file():
        raise ValueError(f"Upstream demo did not write its report. Run log: {log}")
    return {"run_id": run_id, "output": str(output), "image_id": status["image_id"],
            "result": json.loads(result_path.read_text(encoding="utf-8"))}

