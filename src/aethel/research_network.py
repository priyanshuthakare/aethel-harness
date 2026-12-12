"""Exercise Hermit's actual CONNECT proxy on a disposable internal network."""

import json
import shutil
import subprocess
import uuid

from .hermit_backend import pins

IMAGE = "aethel-codex-experiment:0.177.1"
ALLOWED = ("chatgpt.com:443", "auth.openai.com:443")
CONTAINER_POLICY = (
    "--rm", "--pull", "never", "--read-only", "--cap-drop", "ALL",
    "--security-opt", "no-new-privileges", "--user", "65534:65534",
    "--pids-limit", "32", "--memory", "192m", "--cpus", "1",
)
PROBE = r"""
import json
import socket
import sys
import time
from pathlib import Path

proxy = sys.argv[1]
deadline = time.monotonic() + 8
while True:
    try:
        with socket.create_connection((proxy, 3128), timeout=1):
            break
    except OSError:
        if time.monotonic() >= deadline:
            raise
        time.sleep(0.2)

def request(head):
    with socket.create_connection((proxy, 3128), timeout=2) as sock:
        sock.sendall(head)
        with sock.makefile("rb") as response:
            return int(response.readline(256).split()[1])

routes = Path("/proc/net/route").read_text().splitlines()[1:]
default_route = any(row.split()[1] == "00000000" for row in routes)
denied = request(b"CONNECT example.invalid:443 HTTP/1.1\r\nHost: example.invalid\r\n\r\n")
other_method = request(b"GET / HTTP/1.1\r\nHost: chatgpt.com\r\n\r\n")
print(json.dumps({"default_ipv4_route": default_route,
                  "unlisted_connect_status": denied, "plain_http_status": other_method}))
if default_route or denied != 403 or other_method != 403:
    raise SystemExit(1)
"""


def _docker(executable, *args, timeout=20):
    try:
        return subprocess.run([executable, *args], capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=timeout, check=False)
    except subprocess.TimeoutExpired as exc:
        raise ValueError(f"Docker {args[0]} did not finish within {timeout} seconds") from exc


def _required(result, operation):
    if result.returncode:
        raise ValueError(f"{operation} failed: {result.stderr.strip()[-600:]}")
    return result.stdout.strip()


def network_check():
    docker = shutil.which("docker")
    if not docker:
        raise ValueError("Docker is required for the offline network check")
    metadata = json.loads(_required(
        _docker(docker, "image", "inspect", "--format", "{{json .}}", IMAGE),
        "Inspect the research image",
    ))
    lock = pins()
    labels = metadata.get("Config", {}).get("Labels") or {}
    if (metadata.get("Os") != "linux"
            or labels.get("org.opencontainers.image.revision") != lock["codex"]["commit"]
            or labels.get("org.aethel.hermit.revision") != lock["hermit"]["commit"]):
        raise ValueError("The research image does not match the upstream pins")
    image = metadata["Id"]
    suffix = uuid.uuid4().hex[:12]
    network, proxy, worker = (f"aethel-netcheck-{name}-{suffix}" for name in ("net", "proxy", "worker"))
    version = _required(_docker(docker, "run", *CONTAINER_POLICY, "--network", "none",
                                image, "codex", "--version"), "Verify the research Codex binary")
    cleanup = []

    def remove(kind, name):
        try:
            args = ("network", "rm", name) if kind == "network" else ("rm", "-f", name)
            result = _docker(docker, *args, timeout=8)
            if result.returncode and "not found" not in result.stderr.lower() and "no such" not in result.stderr.lower():
                cleanup.append(f"{kind} {name}")
        except (OSError, ValueError):
            cleanup.append(f"{kind} {name}")

    try:
        _required(_docker(docker, "network", "create", "--internal", network), "Create the internal test network")
        _required(_docker(docker, "run", "-d", *CONTAINER_POLICY, "--name", proxy, "--network", network,
                          image, "python", "-u", "/opt/hermit/egress_proxy.py", "3128", *ALLOWED),
                  "Start the upstream egress proxy")
        result = _docker(docker, "run", *CONTAINER_POLICY, "--name", worker, "--network", network,
                         image, "python", "-c", PROBE, proxy)
        if result.returncode:
            raise ValueError(f"Internal network test failed: {(result.stdout + result.stderr).strip()[-700:]}")
        checks = json.loads(result.stdout)
    finally:
        remove("container", worker)
        remove("container", proxy)
        remove("network", network)
        if cleanup:
            raise ValueError(f"Temporary Docker resources requiring cleanup: {', '.join(cleanup)}")
    return {"image": image, "codex_version": version, "allowed_connect": list(ALLOWED),
            **checks, "model_sessions": 0}

