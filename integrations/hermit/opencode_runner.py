"""Bounded read-only OpenCode turn using the pinned WSL outer sandbox."""

import fcntl
import hashlib
import itertools
import json
import os
import re
import select
import shutil
import stat
import subprocess
import sys
import tempfile
import time
from collections import deque
from pathlib import Path

from guard_check import ROOT
from runner_common import (
    _safe_private_cache_base, cached_runtime, copy_workspace, emit, receipt, run_outer_probe,
    stage_bwrap, stage_verified_executable, supervise, workspace_source,
)
from src.aethel.acp_controller import AcpSessionController
from src.aethel.agent_events import AgentEvents, terminal_text
from src.aethel.backends import MODEL_ID, SESSION_ID, linux_location
from src.aethel.context import is_workspace_free_greeting
from src.aethel.credential_check import NATIVE_RUNTIME
from src.aethel.session_gate import SessionGate
from src.aethel.wsl_backends import OPENCODE_PROVIDER_HOSTS, backend_fingerprint

ACP_IDLE_TTL_SECONDS = 180.0


OPENCODE_KEEP_ENV = ("OPENCODE_CONFIG_CONTENT", "OPENCODE_PERMISSION", "OPENCODE_DISABLE_MODELS_FETCH")
FREE_TIER_CATALOG_ENV = {"OPENCODE_DISABLE_MODELS_FETCH": "1"}
READ_ONLY_PERMISSION = {
    "bash": "deny",
    "edit": "deny",
    "write": "deny",
    "patch": "deny",
    "webfetch": "deny",
    "websearch": "deny",
    "task": "deny",
    "skill": "deny",
    "external_directory": "deny",
    "read": {
        "*": "allow",
        "*/.local/*": "deny",
        "*/.config/*": "deny",
        "*/cli-home/*": "deny",
        "*auth.json*": "deny",
        "*token*": "deny",
        "*.env*": "deny",
    },
    "glob": {"*": "allow", "*/.local/*": "deny", "*/cli-home/*": "deny", "*auth.json*": "deny"},
    "grep": {"*": "allow", "*/.local/*": "deny", "*/cli-home/*": "deny", "*auth.json*": "deny"},
}


# Aethel owns the session objective. Avoid a separate provider request to label it.
OPENCODE_CONFIG = {"permission": READ_ONLY_PERMISSION, "agent": {"title": {"disable": True}}}
MUSE_TEST_MODEL = "opencode/muse-ember-1.1-free"
MUSE_TEST_PROMPT = "Reply with OK"
MUSE_RESPONSES_API = "https://opencode.ai/inference/openai/v1"
MUSE_TEST_CONFIG = {
    **OPENCODE_CONFIG,
    "provider": {"opencode": {"models": {"muse-ember-1.1-free": {
        "name": "Muse Ember 1.1 Free",
        "provider": {"npm": "@ai-sdk/openai", "api": MUSE_RESPONSES_API},
        "cost": {"input": 0, "output": 0},
    }}}},
}

_LOG_STAGES = (
    (b"loaded inline config", "config_ready"),
    (b"provider initialized", "provider_ready"),
    (b"using bundled provider", "bundled_sdk"),
    (b"message=stream", "model_stream_started"),
    (b"background dependency install failed", "background_dependency_install_failed"),
    (b"registry.npmjs.org", "npm_registry_mentioned"),
    (b'message="stream error"', "model_stream_error"),
    (b"econnreset", "connection_reset"),
    (b"etimedout", "network_timeout"),
    (b"unable_to_verify_leaf_signature", "certificate_verification_failed"),
)
_EXTRA_SECRET_RE = re.compile(
    r"([?&](?:key|api[-_]?key|token|access_token)=)[^&\s\"']+"
    r"|(\b(?:authorization|x-api-key)\s*[:=]\s*(?:bearer\s+)?)[^\s,;\"']+",
    re.IGNORECASE,
)
_HTTP_STATUS_RE = re.compile(r"\b(?:40[013489]|429|50[0234]|524)\b")
_RELEVANT_LOG_MARKERS = (
    b"level=error",
    b"level=warn",
    b"error=",
    b"error.error=",
    b"retry",
    b"backoff",
    b"status=",
    b"statuscode",
    b"freeusagelimit",
    b"ai_apicallerror",
    b"creating instance",
    b"bootstrapping",
    b"loaded custom config",
    b"message=init",
    b"setup connection",
    b"global event connected",
    b"message=loop",
    b"message=process",
    b"llm runtime selected",
)
_RATE_LIMIT_RETRY_MARKERS = (
    "freeusagelimiterror",
    "free usage limit",
    "gousagelimiterror",
    "usage limit",
    "rate limit",
    "rate_limit",
    "rate-limit",
    "rate increased too quickly",
    "too many requests",
    "too_many_requests",
    "resource exhausted",
    "resource_exhausted",
    "quota exceeded",
)
_RATE_LIMIT_STATUS_RE = re.compile(r"\b429\b")
_TRANSIENT_RETRY_MARKERS = (
    "overloaded",
    "service unavailable",
    "service_unavailable",
    "internal server error",
    "at capacity",
)
_TRANSIENT_STATUS_RE = re.compile(r"\b(?:500|502|503|504|524)\b")
_MAX_NATIVE_LOG_LINES = 64


def redact_native_log_line(raw):
    text = raw.decode("utf-8", errors="replace") if isinstance(raw, (bytes, bytearray)) else str(raw)
    cleaned = terminal_text(_EXTRA_SECRET_RE.sub(lambda m: f"{m.group(1) or m.group(2)}[redacted]", text))
    return " ".join(cleaned.splitlines()).strip()[:512]


def is_relevant_native_log_line(raw):
    line = raw.lower() if isinstance(raw, bytes) else str(raw).lower().encode("utf-8", errors="replace")
    if any(marker in line for marker, _ in _LOG_STAGES) or any(marker in line for marker in _RELEVANT_LOG_MARKERS):
        return True
    return bool(_HTTP_STATUS_RE.search(line.decode("ascii", errors="ignore")))


def _parse_logfmt_fields(text: str) -> dict[str, str]:
    """Parse top-level logfmt key=value pairs without inspecting nested quoted payloads as keys."""
    fields: dict[str, str] = {}
    i, n = 0, len(text)
    while i < n:
        while i < n and text[i].isspace():
            i += 1
        if i >= n:
            break
        eq = text.find("=", i)
        sp = i
        while sp < n and not text[sp].isspace():
            sp += 1
        if eq == -1 or eq > sp or eq == i:
            # Bare token; advance past any quoted span if needed, otherwise skip token.
            i = sp
            continue
        key = text[i:eq]
        i = eq + 1
        if i < n and text[i] == '"':
            i += 1
            buf = []
            while i < n:
                ch = text[i]
                if ch == "\\" and i + 1 < n:
                    buf.append(text[i + 1])
                    i += 2
                elif ch == '"':
                    i += 1
                    break
                else:
                    buf.append(ch)
                    i += 1
            fields[key] = "".join(buf)
        else:
            start = i
            while i < n and not text[i].isspace():
                i += 1
            fields[key] = text[start:i]
    return fields


def detect_retry_abort(raw):
    """Match only structured level=ERROR 'stream error' lines and inspect only their error field."""
    text = redact_native_log_line(raw)
    fields = _parse_logfmt_fields(text)
    if fields.get("level") != "ERROR" or fields.get("message") != "stream error":
        return None
    detail = (fields.get("error.error") or fields.get("error") or "").strip()
    if not detail:
        return None
    detail_low = detail.lower()
    if _RATE_LIMIT_STATUS_RE.search(detail_low) or any(marker in detail_low for marker in _RATE_LIMIT_RETRY_MARKERS):
        return "usage_limit", f"rate limited: {detail[:200]}"
    if _TRANSIENT_STATUS_RE.search(detail_low) or any(marker in detail_low for marker in _TRANSIENT_RETRY_MARKERS):
        return "provider_error", f"upstream retry aborted: {detail[:200]}"
    return None


def trace_native_line(raw, stages):
    line = raw.lower()
    for marker, label in _LOG_STAGES:
        if marker in line and (not stages or stages[-1] != label):
            stages.append(label)


def _scan_native_logs(home, cursor=None):
    """Return file offsets, fixed stage labels, and bounded redacted log lines from untrusted logs."""
    offsets, stages = {}, []
    lines = deque(maxlen=_MAX_NATIVE_LOG_LINES)
    directory = None
    directory_flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    try:
        directory = os.open(home, directory_flags)
        for component in (".local", "share", "opencode", "log"):
            child = os.open(component, directory_flags, dir_fd=directory)
            os.close(directory)
            directory = child
        with os.scandir(directory) as entries:
            names = sorted(entry.name for entry in itertools.islice(entries, 32)
                           if entry.name.endswith(".log"))[-4:]
        for name in names:
            try:
                flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
                with os.fdopen(os.open(name, flags, dir_fd=directory), "rb") as stream:
                    info = os.fstat(stream.fileno())
                    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_uid != os.getuid():
                        continue
                    identity = (info.st_dev, info.st_ino)
                    offsets[identity] = info.st_size
                    if cursor is None:
                        continue
                    offset = cursor.get(identity, 0)
                    if offset > info.st_size:
                        offset = 0
                    stream.seek(max(offset, info.st_size - 64 * 1024))
                    for line in stream.read(info.st_size - stream.tell()).splitlines():
                        trace_native_line(line, stages)
                        if is_relevant_native_log_line(line):
                            redacted = redact_native_log_line(line)
                            if redacted:
                                lines.append(redacted)
            except OSError:
                continue
    except OSError:
        pass
    finally:
        if directory is not None:
            os.close(directory)
    return offsets, stages[-32:], list(lines)


def _validated_opencode_proof():
    """Load and validate the pinned OpenCode isolation probe receipt."""
    proof = json.loads((ROOT / ".aethel/security/wsl-opencode.json").read_text(encoding="utf-8"))
    if (proof.get("status") != "verified" or proof.get("fingerprint") != backend_fingerprint("opencode")
            or proof.get("kernel") != os.uname().release or not isinstance(proof.get("executable"), dict)
            or not ((proof.get("checks") or {}).get("plan_tool_policy") or {}).get("ok")):
        raise ValueError("The live OpenCode sandbox differs from the verified isolation probe")
    return proof


def _make_stderr_collector(stages, lines, abort_state):
    """Build a bounded stderr callback that records stages, redacted errors/retries, and first retry abort."""
    def on_stderr(raw):
        trace_native_line(raw, stages)
        if is_relevant_native_log_line(raw):
            redacted = redact_native_log_line(raw)
            if redacted:
                lines.append(redacted)
        retry_abort = detect_retry_abort(raw)
        if retry_abort and not abort_state["triggered"]:
            abort_state.update(status=retry_abort[0], error=retry_abort[1], triggered=True)

    return on_stderr


def native_log_snapshot(home, cursor=None):
    """Return file offsets and fixed stage labels from bounded, untrusted logs."""
    offsets, stages, _ = _scan_native_logs(home, cursor)
    return offsets, stages


def read_request():
    raw = sys.stdin.buffer.readline(100000)
    request = json.loads(raw)
    if request.get("mode") == "probe":
        return request
    run_id, prompt, model, effort = (request.get(key) for key in ("id", "prompt", "model", "effort"))
    native_session = request.get("native_session")
    allowed = request.get("allowed_providers") or []
    workspace_free = request.get("workspace_free", False)
    if (not isinstance(run_id, str) or len(run_id) != 32 or any(c not in "0123456789abcdef" for c in run_id)
            or not isinstance(prompt, str) or not 0 < len(prompt) <= 9000
            or not isinstance(model, str) or not MODEL_ID.fullmatch(model) or "/" not in model
            or (effort is not None and not isinstance(effort, str))
            or (native_session is not None and (not isinstance(native_session, str) or not SESSION_ID.fullmatch(native_session)))
            or not isinstance(allowed, list)
            or type(workspace_free) is not bool
            or type(request.get("timeout")) is not int or not 10 <= request["timeout"] <= 720):
        raise ValueError("Invalid bounded OpenCode turn request")
    return request


def _provision_opencode_auth(home_dir: Path, cli_home: Path, provider_id: str) -> bool:
    """Free-tier opencode requires zero credentials; non-free WSL providers copy only owner-only regular auth.json."""
    if provider_id == "opencode":
        return True
    uid = os.geteuid()
    auth_dir = home_dir / ".local" / "share" / "opencode"
    auth_src = auth_dir / "auth.json"
    if (home_dir / ".local").is_symlink() or (home_dir / ".local" / "share").is_symlink() or auth_dir.is_symlink() or auth_src.is_symlink():
        return False
    try:
        dir_meta = auth_dir.lstat()
        if not stat.S_ISDIR(dir_meta.st_mode) or dir_meta.st_uid != uid or (dir_meta.st_mode & 0o077):
            return False
        fd = os.open(auth_src, os.O_RDONLY | os.O_NOFOLLOW)
    except OSError:
        return False
    try:
        meta = os.fstat(fd)
        if not stat.S_ISREG(meta.st_mode) or meta.st_uid != uid or meta.st_nlink != 1 or (meta.st_mode & 0o077):
            return False
        with os.fdopen(fd, "rb") as src:
            fd = -1
            payload = src.read(262144)
    finally:
        if fd >= 0:
            os.close(fd)
    dst = cli_home / ".local" / "share" / "opencode" / "auth.json"
    dst.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    dfd = os.open(dst, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(dfd, "wb") as out:
        out.write(payload)
    return True


def _verify_opencode_plan_policy(Sandbox, staged_oc: Path, work: Path, cli_home: Path, outer_env: dict) -> dict:
    """Verify inside bwrap that OPENCODE_CONFIG_CONTENT disables shell/write tools and auth.json reads."""
    box = Sandbox(network="no-network", enforce="required", env_allow=[], framework=False,
                  probe_absent=[ROOT / ".aethel", ROOT / "benchmarks"])
    try:
        args, env = box.wrap(
            [str(staged_oc), "debug", "agent", "plan"],
            readable=[work, staged_oc], writable=[cli_home], env=outer_env,
            keep=list(OPENCODE_KEEP_ENV), home=cli_home, chdir=work,
        )
        proc = subprocess.run(args, env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=20, check=False)
    finally:
        box.close()
    if proc.returncode != 0:
        return {"ok": False, "error": f"exit {proc.returncode}"}
    try:
        agent_cfg = json.loads(proc.stdout)
    except ValueError:
        return {"ok": False, "error": "invalid_json"}
    tools = agent_cfg.get("tools") or {}
    perms = agent_cfg.get("permission") or []
    read_auth_denied = any(
        isinstance(p, dict) and p.get("permission") == "read" and p.get("pattern") == "*auth.json*" and p.get("action") == "deny"
        for p in perms
    )
    ok = (
        tools.get("bash") is False
        and tools.get("edit") is False
        and tools.get("write") is False
        and tools.get("webfetch") is False
        and read_auth_denied
    )
    return {"ok": ok, "bash": tools.get("bash"), "edit": tools.get("edit"), "write": tools.get("write"), "read_auth_denied": read_auth_denied}


def stage_opencode(source, fallback, proof=None):
    """Use the exact executable verified by the probe, with a private atomic cache."""
    return stage_verified_executable(
        source, fallback, name="opencode", proof=proof,
        cache_dir=_safe_private_cache_base(os.geteuid()),
    )


def stage_turn_workspace(request, work, interrupted):
    if request.get("model") == MUSE_TEST_MODEL:
        if (request["prompt"] != MUSE_TEST_PROMPT or request.get("native_session")
                or request.get("effort") is not None):
            raise ValueError("Muse Ember is restricted to the standalone greeting fixture")
        workspace_source(request["workspace"])
        return 0, "empty_greeting"
    workspace_free = request.get("workspace_free") is True or (
        "workspace_free" not in request and is_workspace_free_greeting(request["prompt"])
    )
    if workspace_free:
        if not is_workspace_free_greeting(request["prompt"]):
            raise ValueError("A workspace-free turn requires an exact conversational greeting")
        workspace_source(request["workspace"])
        return 0, "empty_greeting"
    if not request.get("native_session") and is_workspace_free_greeting(request["prompt"]):
        workspace_source(request["workspace"])
        return 0, "empty_greeting"
    return copy_workspace(request["workspace"], work, interrupted), "snapshot"


def _verify_bundled_free_catalog(Sandbox, binary, work, home, outer_env):
    from src.aethel.backends import _parse_opencode_verbose

    box = Sandbox(network="no-network", enforce="required", env_allow=[], framework=False)
    model_id = "opencode/deepseek-v4.1-flash-free"
    try:
        args, env = box.wrap([str(binary), "--pure", "models", "opencode", "--verbose"],
                             readable=[work, binary], writable=[home],
                             env={**outer_env, **FREE_TIER_CATALOG_ENV,
                                  "OPENCODE_CONFIG_CONTENT": json.dumps(MUSE_TEST_CONFIG)},
                             keep=list(OPENCODE_KEEP_ENV), home=home, chdir=work)
        proc = subprocess.run(args, env=env, stdin=subprocess.DEVNULL,
                              capture_output=True, text=True, timeout=20, check=False)
    except subprocess.TimeoutExpired:
        return {"ok": False, "model": model_id, "error": "catalog_timeout"}
    finally:
        box.close()
    models = dict(_parse_opencode_verbose(proc.stdout))
    cost = (models.get(model_id) or {}).get("cost") or {}
    muse = models.get(MUSE_TEST_MODEL) or {}
    muse_cost = muse.get("cost") or {}
    muse_api = muse.get("api") or {}
    return {"ok": proc.returncode == 0 and cost.get("input") == cost.get("output") == 0,
            "model": model_id, "exit_code": proc.returncode, "network": "none", "model_starts": 0,
            "muse_test_model": {
                "ok": (proc.returncode == 0 and muse_cost.get("input") == muse_cost.get("output") == 0
                       and muse_api.get("npm") == "@ai-sdk/openai" and muse_api.get("url") == MUSE_RESPONSES_API),
                "model": MUSE_TEST_MODEL, "api": muse_api,
            }}


def run_in_sandbox(request, root, deadline):
    from hermit.sandbox import AllowlistProxy, Sandbox

    probe = request.get("mode") == "probe"
    t_stage0 = time.monotonic()
    bin_dir = stage_bwrap(root / "release")
    host_path = f"{bin_dir}:/usr/bin:/bin"
    os.environ["PATH"] = host_path
    cli_home, work = root / "cli-home", root / "work"
    cli_home.mkdir(mode=0o700, exist_ok=True)
    work.mkdir(mode=0o700, exist_ok=True)
    home_dir = Path.home().resolve()
    perm_json = json.dumps(READ_ONLY_PERMISSION, ensure_ascii=True)
    config = MUSE_TEST_CONFIG if request.get("model") == MUSE_TEST_MODEL else OPENCODE_CONFIG
    cfg_json = json.dumps(config, ensure_ascii=True)
    outer_env = {
        "PATH": host_path, "HOME": str(cli_home), "XDG_CONFIG_HOME": str(cli_home / ".config"),
        "XDG_DATA_HOME": str(cli_home / ".local/share"), "LANG": "C.UTF-8",
        "OPENCODE_CONFIG_CONTENT": cfg_json, "OPENCODE_PERMISSION": perm_json,
    }
    oc_bin = linux_location("opencode")
    if not oc_bin:
        return {"status": "provider_unavailable", "sessions": 0}
    bwrap_stage_ms = round((time.monotonic() - t_stage0) * 1000, 2)

    if probe:
        staged_oc, executable, _ = stage_opencode(oc_bin, bin_dir)
        probe_result = run_outer_probe(
            root, OPENCODE_PROVIDER_HOSTS["opencode"], backend_fingerprint("opencode"), outer_env,
            binary_check=(staged_oc, ["--version"]), binary_file_only=True,
        )
        probe_result["executable"] = executable
        probe_result.setdefault("checks", {})["bundled_free_catalog"] = _verify_bundled_free_catalog(
            Sandbox, staged_oc, work, cli_home, outer_env,
        )
        policy_check = _verify_opencode_plan_policy(Sandbox, staged_oc, work, cli_home, outer_env)
        probe_result.setdefault("checks", {})["plan_tool_policy"] = policy_check
        catalog = probe_result["checks"]["bundled_free_catalog"]
        if not policy_check.get("ok") or not catalog["ok"] or not catalog["muse_test_model"]["ok"]:
            probe_result["status"] = "sandbox_probe_failed"
        return probe_result

    t_proof0 = time.monotonic()
    proof = _validated_opencode_proof()
    proof_check_ms = round((time.monotonic() - t_proof0) * 1000, 2)
    t_binary0 = time.monotonic()
    staged_oc, _, binary_cache_status = stage_opencode(oc_bin, bin_dir, proof["executable"])
    binary_staging_ms = round((time.monotonic() - t_binary0) * 1000, 2)

    provider_id = request["model"].split("/", 1)[0]
    hosts = OPENCODE_PROVIDER_HOSTS.get(provider_id)
    if provider_id == "opencode":
        outer_env.update(FREE_TIER_CATALOG_ENV)
    if not hosts or (provider_id != "opencode" and provider_id not in request.get("allowed_providers", [])):
        raise ValueError("Selected OpenCode provider is not authorized for sandboxed egress")
    t_auth0 = time.monotonic()
    if not _provision_opencode_auth(home_dir, cli_home, provider_id):
        return {"status": "authentication_required", "sessions": 0}
    auth_broker_ms = round((time.monotonic() - t_auth0) * 1000, 2)

    stop_path = ROOT / ".aethel/turn-control" / request["id"]
    abort_state = {"status": None, "error": None, "triggered": False}
    interrupted = lambda: stop_path.exists() or time.monotonic() >= deadline or abort_state["triggered"]
    t_copy0 = time.monotonic()
    copied, workspace_mode = stage_turn_workspace(request, work, interrupted)
    workspace_copy_ms = round((time.monotonic() - t_copy0) * 1000, 2)
    run_dir = receipt(request["id"])
    remaining = deadline - time.monotonic()
    if remaining <= 0 or interrupted():
        raise TimeoutError("Deadline reached before session admission")
    t_adm0 = time.monotonic()
    ledger = SessionGate.create(run_dir / "ledger", remaining, limits={"acting": 1, "editor": 0})
    ledger_setup_ms = round((time.monotonic() - t_adm0) * 1000, 2)
    t_sandbox0 = time.monotonic()
    proxy = AllowlistProxy(list(hosts), log=run_dir / "network.jsonl")
    box = Sandbox(network="allowlist", allow=list(hosts), proxy_url=proxy.url, enforce="required",
                  env_allow=[], framework=False,
                  probe_absent=[run_dir, home_dir / ".local/share/opencode", ROOT / ".aethel", ROOT / "benchmarks"])
    events = AgentEvents("opencode", lambda event: emit({"kind": "event", "data": event}))
    command = [
        str(staged_oc), "run", "--pure", "--print-logs", "--log-level", "DEBUG", "--agent", "plan", "--format", "json", "--dir", str(work),
        "--model", request["model"],
        *(["--variant", request["effort"]] if request["effort"] else []),
        *(["--session", request["native_session"]] if request.get("native_session") else []),
        "--", request["prompt"],
    ]
    token = None
    status = "failed"
    lock = (run_dir.parent / "execution.lock").open("a")
    t_clean0 = time.monotonic()
    try:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return {"status": "execution_slot_busy", "sessions": 0, "ledger": str(ledger.path)}
        args, env = box.wrap(command, readable=[work, staged_oc], writable=[cli_home],
                             env=outer_env, keep=list(OPENCODE_KEEP_ENV), home=cli_home, chdir=work)
        sandbox_setup_ms = round((time.monotonic() - t_sandbox0) * 1000, 2)
        t_reserve0 = time.monotonic()
        token, _ = ledger.reserve("acting")
        admission_ms = round((time.monotonic() - t_reserve0) * 1000, 2)
        stderr_stages = deque(maxlen=32)
        stderr_lines = deque(maxlen=_MAX_NATIVE_LOG_LINES)
        on_cli_stderr = _make_stderr_collector(stderr_stages, stderr_lines, abort_state)

        result = None
        try:
            result, status = supervise(args, env, request["prompt"], interrupted, stop_path, events,
                                       on_stderr=on_cli_stderr)
            if abort_state["triggered"]:
                result["status"] = abort_state["status"]
                result["error"] = abort_state["error"]
                result["native_retry_aborted"] = True
                status = "failed"
        finally:
            _, native_log_stages, native_log_lines = _scan_native_logs(cli_home, {})
            if result is not None:
                result["native_log_stages"] = native_log_stages
                result["native_log_lines"] = native_log_lines
                result["native_stderr_stages"] = list(stderr_stages.copy())
                result["native_stderr_lines"] = list(stderr_lines.copy())
        t_clean0 = time.monotonic()
    finally:
        try:
            box.close()
            proxy.close()
            shutil.rmtree(cli_home, ignore_errors=True)
        finally:
            try:
                if token:
                    ledger.finish(token, status)
            finally:
                lock.close()
    cleanup_ms = round((time.monotonic() - t_clean0) * 1000, 2)
    timings = dict(result.get("timings") or {})
    timings.update({
        "binary_staging_ms": binary_staging_ms,
        "binary_cache_status": binary_cache_status,
        "bwrap_stage_ms": bwrap_stage_ms,
        "proof_check_ms": proof_check_ms,
        "ledger_setup_ms": ledger_setup_ms,
        "workspace_copy_ms": workspace_copy_ms,
        "auth_broker_ms": auth_broker_ms,
        "sandbox_setup_ms": sandbox_setup_ms,
        "admission_acquire_ms": admission_ms if token else 0.0,
        "cleanup_ms": cleanup_ms,
    })
    result["timings"] = timings
    result.update(ledger=str(ledger.path), admissions=ledger.counts(), sessions=1,
                  staged_files=copied, workspace_mode=workspace_mode)
    return result


class _PerTurnGate:
    """Delegate SessionGate.reserve/finish cleanly to the current turn's fresh ledger."""

    def __init__(self):
        self._current = None

    def bind(self, ledger):
        self._current = ledger

    def reserve(self, role):
        if self._current is None:
            raise RuntimeError("No active per-turn admission ledger bound")
        return self._current.reserve(role)

    def finish(self, token, outcome):
        if self._current is not None:
            self._current.finish(token, outcome)


def _workspace_signature(source: Path) -> str:
    h = hashlib.sha256()
    source = Path(source).resolve()
    count = 0
    for directory, dirs, names in os.walk(source, followlinks=False):
        root = Path(directory)
        dirs[:] = sorted(d for d in dirs if not d.startswith(".") and d not in {
            "node_modules", "vendor", "upstream", "build", "dist", "target", "__pycache__", "benchmarks", "private"
        } and not (root / d).is_symlink())
        for name in sorted(names):
            p = root / name
            if name.startswith("."):
                continue
            try:
                st = p.lstat()
            except OSError:
                continue
            h.update(f"{p.relative_to(source)}:{st.st_mtime_ns}:{st.st_size}\n".encode())
            count += 1
            if count >= 2000:
                break
    return h.hexdigest()


def _opencode_auth_signature(home_dir: Path, provider_id: str) -> str:
    if provider_id == "opencode":
        return "free"
    auth_src = home_dir / ".local" / "share" / "opencode" / "auth.json"
    try:
        st = auth_src.lstat()
        return f"{st.st_mtime_ns}:{st.st_size}"
    except OSError:
        return "missing"


class _AcpWorkerState:
    """Owns one sandboxed workspace snapshot, proxy, and AcpSessionController."""

    def __init__(self, *, hosts, source_ws, source_sig, workspace_mode, copied, tmp, cli_home, work,
                 proxy, controller, gate, scope, runtime_metrics, stderr_stages, stderr_lines, abort_state):
        self.hosts = tuple(hosts)
        self.source_ws = source_ws
        self.source_sig = source_sig
        self.workspace_mode = workspace_mode
        self.copied = copied
        self.tmp = tmp
        self.cli_home = cli_home
        self.work = work
        self.proxy = proxy
        self.controller = controller
        self.gate = gate
        self.scope = scope
        self.runtime_metrics = runtime_metrics
        self.stderr_stages = stderr_stages
        self.stderr_lines = stderr_lines
        self.abort_state = abort_state

    def close(self):
        try:
            self.controller.close()
        except Exception:
            pass
        try:
            self.proxy.close()
        except Exception:
            pass
        shutil.rmtree(self.cli_home, ignore_errors=True)
        try:
            self.tmp.cleanup()
        except OSError:
            pass


def _valid_acp_request(req: dict) -> bool:
    run_id, prompt, model, effort = (req.get(k) for k in ("id", "prompt", "model", "effort"))
    allowed = req.get("allowed_providers") or []
    return (
        isinstance(run_id, str) and len(run_id) == 32 and all(c in "0123456789abcdef" for c in run_id)
        and isinstance(prompt, str) and 0 < len(prompt) <= 9000
        and isinstance(model, str) and bool(MODEL_ID.fullmatch(model)) and "/" in model
        and (effort is None or isinstance(effort, str))
        and isinstance(allowed, list)
        and type(req.get("timeout")) is int and 10 <= req["timeout"] <= 720
    )


def acp_server_main():
    os.umask(0o077)
    if os.geteuid() == 0:
        raise ValueError("Run protected OpenCode as an ordinary WSL account")
    with tempfile.TemporaryDirectory(prefix="aethel-ocrt-", dir="/var/tmp") as fallback:
        t_rt0 = time.monotonic()
        rt_metrics = {}
        packages = cached_runtime(ROOT / NATIVE_RUNTIME, Path(fallback), metrics=rt_metrics)
        rt_metrics["runtime_prepare_ms"] = round((time.monotonic() - t_rt0) * 1000, 2)
        sys.path[:0] = [str(p) for p in packages]
        from hermit.sandbox import AllowlistProxy, Sandbox
        from acp_opencode import make_initializer, make_scope, sandbox_env, transport_factory
        home_dir = Path.home().resolve()
        worker: _AcpWorkerState | None = None
        last_activity = time.monotonic()
        try:
            while True:
                ready, _, _ = select.select([sys.stdin.buffer], [], [], 15.0)
                if not ready:
                    if (time.monotonic() - last_activity) >= ACP_IDLE_TTL_SECONDS:
                        break
                    continue
                raw = sys.stdin.buffer.readline()
                if not raw:
                    break
                if not raw.strip():
                    continue
                last_activity = time.monotonic()
                req = json.loads(raw)
                mode = req.get("mode", "acp_turn")
                if mode == "close":
                    break
                if mode == "ping":
                    emit({"kind": "pong", "alive": bool(worker and worker.controller.alive),
                          "session_id": worker.controller.session_id if worker else None})
                    continue
                if not _valid_acp_request(req):
                    emit({"kind": "report", "data": {"status": "sandbox_error", "error": "Invalid ACP turn request", "sessions": 0}})
                    continue
                try:
                    t_turn0 = time.monotonic()
                    t_proof0 = time.monotonic()
                    proof = _validated_opencode_proof()
                    proof_check_ms = round((time.monotonic() - t_proof0) * 1000, 2)

                    oc_bin = linux_location("opencode")
                    if not oc_bin:
                        emit({"kind": "report", "data": {"status": "provider_unavailable", "sessions": 0}})
                        continue
                    t_bin0 = time.monotonic()
                    staged_oc, _, binary_cache_status = stage_opencode(oc_bin, Path(fallback), proof["executable"])
                    binary_staging_ms = round((time.monotonic() - t_bin0) * 1000, 2)

                    provider_id = req["model"].split("/", 1)[0]
                    hosts = OPENCODE_PROVIDER_HOSTS.get(provider_id)
                    if not hosts or (provider_id != "opencode" and provider_id not in req.get("allowed_providers", [])):
                        raise ValueError("Selected OpenCode provider is not authorized for sandboxed egress")

                    workspace_free = req.get("workspace_free") is True or (
                        "workspace_free" not in req and is_workspace_free_greeting(req["prompt"])
                    )
                    if workspace_free and not is_workspace_free_greeting(req["prompt"]):
                        raise ValueError("A workspace-free turn requires an exact conversational greeting")
                    ws_mode = "empty_greeting" if workspace_free else "snapshot"
                    source_ws = str(workspace_source(req["workspace"]))
                    source_sig = "empty_greeting" if workspace_free else _workspace_signature(Path(source_ws))
                    auth_sig = _opencode_auth_signature(home_dir, provider_id)
                    policy_digest = hashlib.sha256(json.dumps({
                        "fingerprint": proof["fingerprint"],
                        "provider": provider_id,
                        "allowed": sorted(req.get("allowed_providers", [])),
                        "auth": auth_sig,
                        "scope_sig": req.get("scope_sig") or "",
                    }, sort_keys=True).encode()).hexdigest()

                    stop_path = ROOT / ".aethel/turn-control" / req["id"]
                    deadline = t_turn0 + req["timeout"]
                    abort_state = worker.abort_state if worker is not None else {"status": None, "error": None, "triggered": False}
                    abort_state.update(status=None, error=None, triggered=False)
                    interrupted = lambda a=abort_state, sp=stop_path, dl=deadline: (
                        sp.exists() or time.monotonic() >= dl or a["triggered"]
                    )

                    warm_reused = False
                    workspace_copy_ms = 0.0
                    sandbox_setup_ms = 0.0
                    auth_broker_ms = 0.0
                    need_rebuild = (
                        worker is None
                        or worker.hosts != tuple(hosts)
                        or worker.workspace_mode != ws_mode
                        or worker.source_ws != source_ws
                        or worker.source_sig != source_sig
                    )
                    if need_rebuild:
                        if worker is not None:
                            worker.close()
                            worker = None
                        tmp = tempfile.TemporaryDirectory(prefix="aethel-ocacp-", dir="/var/tmp")
                        root = Path(tmp.name)
                        bin_dir = stage_bwrap(root / "release")
                        host_path = f"{bin_dir}:/usr/bin:/bin"
                        os.environ["PATH"] = host_path
                        cli_home, work = root / "cli-home", root / "work"
                        cli_home.mkdir(mode=0o700, exist_ok=True)
                        work.mkdir(mode=0o700, exist_ok=True)
                        t_au0 = time.monotonic()
                        if not _provision_opencode_auth(home_dir, cli_home, provider_id):
                            tmp.cleanup()
                            emit({"kind": "report", "data": {"status": "authentication_required", "sessions": 0}})
                            continue
                        auth_broker_ms = round((time.monotonic() - t_au0) * 1000, 2)
                        t_cp0 = time.monotonic()
                        copied, ws_mode = stage_turn_workspace(req, work, interrupted)
                        workspace_copy_ms = round((time.monotonic() - t_cp0) * 1000, 2)
                        t_sb0 = time.monotonic()
                        base_log_dir = Path.home().resolve() / ".local/state/aethel/ordinary-turns"
                        base_log_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
                        proxy = AllowlistProxy(list(hosts), log=base_log_dir / "ocacp-network.jsonl")
                        outer_env = sandbox_env(cli_home, host_path)
                        if provider_id == "opencode":
                            outer_env.update(FREE_TIER_CATALOG_ENV)
                        probe_absent = [home_dir / ".local/share/opencode", ROOT / ".aethel", ROOT / "benchmarks"]
                        stderr_stages = deque(maxlen=32)
                        stderr_lines = deque(maxlen=_MAX_NATIVE_LOG_LINES)
                        on_acp_stderr = _make_stderr_collector(stderr_stages, stderr_lines, abort_state)

                        factory = transport_factory(
                            Sandbox, staged_oc, work, cli_home, outer_env,
                            probe_absent=probe_absent, allow_hosts=hosts, proxy_url=proxy.url,
                            on_stderr=on_acp_stderr,
                        )
                        gate = _PerTurnGate()
                        scope = make_scope(req.get("project") or "default", work, source_sig, req["model"], policy_digest)
                        active_holder = [scope]
                        controller = AcpSessionController(
                            factory, make_initializer(work),
                            scope=scope, current_scope=lambda h=active_holder: h[0],
                            gate=gate, idle_ttl=ACP_IDLE_TTL_SECONDS,
                        )
                        controller._scope_holder = active_holder  # type: ignore[attr-defined]
                        sandbox_setup_ms = round((time.monotonic() - t_sb0) * 1000, 2)
                        worker = _AcpWorkerState(
                            hosts=hosts, source_ws=source_ws, source_sig=source_sig, workspace_mode=ws_mode,
                            copied=copied, tmp=tmp, cli_home=cli_home, work=work, proxy=proxy,
                            controller=controller, gate=gate, scope=scope, runtime_metrics=rt_metrics,
                            stderr_stages=stderr_stages, stderr_lines=stderr_lines, abort_state=abort_state,
                        )
                    else:
                        next_scope = make_scope(req.get("project") or "default", worker.work, source_sig, req["model"], policy_digest)
                        warm_reused = bool(worker.controller.alive and worker.controller.session_id and next_scope == worker.scope)
                        worker.scope = next_scope
                        worker.controller._scope_holder[0] = next_scope  # type: ignore[attr-defined]
                        worker.controller.rebind(next_scope)

                    run_dir = receipt(req["id"])
                    remaining = deadline - time.monotonic()
                    if remaining <= 0 or interrupted():
                        raise TimeoutError("Deadline reached before session admission")
                    t_adm0 = time.monotonic()
                    ledger = SessionGate.create(run_dir / "ledger", remaining, limits={"acting": 1, "editor": 0})
                    worker.gate.bind(ledger)
                    ledger_setup_ms = round((time.monotonic() - t_adm0) * 1000, 2)
                    lock = (run_dir.parent / "execution.lock").open("a")
                    events = AgentEvents("opencode", lambda ev: emit({"kind": "event", "data": ev}))
                    try:
                        try:
                            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                        except BlockingIOError:
                            emit({"kind": "report", "data": {"status": "execution_slot_busy", "sessions": 0, "ledger": str(ledger.path)}})
                            continue
                        log_cursor, _, _ = _scan_native_logs(worker.cli_home)
                        worker.stderr_stages.clear()
                        worker.stderr_lines.clear()
                        t_disp0 = time.monotonic()
                        if req.get("preflight_only") is True:
                            session_id = worker.controller.ensure_session()
                            t_done = time.monotonic()
                            rep = {
                                "status": "preflight_ok",
                                "alive": bool(worker.controller.alive),
                                "acp_session_id": session_id,
                                "sessions": 0,
                                "timings": {
                                    "acp_init_ms": round((t_done - t_disp0) * 1000, 2),
                                },
                            }
                        else:
                            acp_res = worker.controller.execute_turn(
                                req["prompt"], deadline=deadline, cancelled=interrupted,
                                on_notification=lambda frame: events.feed(json.dumps(frame, ensure_ascii=True)),
                                on_dispatch=lambda: emit({"kind": "dispatched", "id": req["id"]}),
                            )
                            events.feed(json.dumps({"result": acp_res}, ensure_ascii=True))
                            t_done = time.monotonic()
                            rep = events.result(0)
                    except (TimeoutError, OSError, ValueError, RuntimeError, subprocess.TimeoutExpired) as exc:
                        rep = events.result(1)
                        if isinstance(exc, (TimeoutError, subprocess.TimeoutExpired)):
                            rep["status"] = "cancelled" if stop_path.exists() else "timeout"
                        elif rep.get("status") in (None, "completed"):
                            rep["status"] = "provider_error"
                        rep["error"] = terminal_text(str(exc) or type(exc).__name__)
                        t_done = time.monotonic()
                    finally:
                        worker.gate.bind(None)
                        lock.close()
                    if worker.abort_state["triggered"]:
                        rep["status"] = worker.abort_state["status"]
                        rep["error"] = worker.abort_state["error"]
                        rep["native_retry_aborted"] = True
                    _, rep["native_log_stages"], rep["native_log_lines"] = _scan_native_logs(worker.cli_home, log_cursor)
                    rep["native_stderr_stages"] = list(worker.stderr_stages.copy())
                    rep["native_stderr_lines"] = list(worker.stderr_lines.copy())
                    timings = dict(rep.get("timings") or {})
                    timings.update({
                        "warm_session": warm_reused,
                        "runtime_prepare_ms": 0.0 if warm_reused else rt_metrics["runtime_prepare_ms"],
                        "binary_staging_ms": binary_staging_ms,
                        "binary_cache_status": binary_cache_status,
                        "proof_check_ms": proof_check_ms,
                        "ledger_setup_ms": ledger_setup_ms,
                        "workspace_copy_ms": workspace_copy_ms,
                        "auth_broker_ms": auth_broker_ms,
                        "sandbox_setup_ms": sandbox_setup_ms,
                        "cli_exit_ms": round((t_done - t_disp0) * 1000, 2),
                        "runner_wall_ms": round((time.monotonic() - t_turn0) * 1000, 2),
                    })
                    rep["timings"] = timings
                    rep.update(
                        ledger=str(ledger.path), admissions=ledger.counts(),
                        sessions=0 if req.get("preflight_only") is True else 1,
                        staged_files=worker.copied, workspace_mode=worker.workspace_mode,
                        acp_session_id=worker.controller.session_id,
                    )
                    (run_dir / "report.json").write_text(json.dumps(rep, indent=2) + "\n", encoding="utf-8")
                    emit({"kind": "report", "data": rep})
                except (OSError, ValueError, RuntimeError, subprocess.TimeoutExpired) as error:
                    err_rep = {
                        "status": "timeout" if isinstance(error, (TimeoutError, subprocess.TimeoutExpired)) else "sandbox_error",
                        "error": terminal_text(str(error) or type(error).__name__),
                        "sessions": 0,
                    }
                    if worker is not None:
                        _, err_rep["native_log_stages"], err_rep["native_log_lines"] = _scan_native_logs(worker.cli_home, {})
                        err_rep["native_stderr_stages"] = list(worker.stderr_stages.copy())
                        err_rep["native_stderr_lines"] = list(worker.stderr_lines.copy())
                        worker.close()
                        worker = None
                    emit({"kind": "report", "data": err_rep})
                last_activity = time.monotonic()
        finally:
            if worker is not None:
                worker.close()


def main():
    if "--acp-server" in sys.argv[1:]:
        acp_server_main()
        return
    started = time.monotonic()
    request = read_request()
    deadline = started + request.get("timeout", 65)
    os.umask(0o077)
    if os.geteuid() == 0:
        raise ValueError("Run protected OpenCode as an ordinary WSL account")
    with tempfile.TemporaryDirectory(prefix="aethel-oc-", dir="/var/tmp") as path:
        root = Path(path)
        t_rt0 = time.monotonic()
        runtime_metrics = {}
        packages = cached_runtime(ROOT / NATIVE_RUNTIME, root / "runtime", metrics=runtime_metrics)
        runtime_metrics["runtime_prepare_ms"] = round((time.monotonic() - t_rt0) * 1000, 2)
        sys.path[:0] = [str(p) for p in packages]
        result = run_in_sandbox(request, root, deadline)
    result.setdefault("timings", {}).update(
        runtime_metrics, runner_wall_ms=round((time.monotonic() - started) * 1000, 2),
    )
    if result.get("ledger"):
        run_dir = Path(result["ledger"]).parent.parent
        (run_dir / "report.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    emit(result if request.get("mode") == "probe" else {"kind": "report", "data": result})


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, RuntimeError, subprocess.TimeoutExpired) as error:
        emit({"kind": "report", "data": {"status": "timeout" if isinstance(error, (TimeoutError, subprocess.TimeoutExpired))
              else "sandbox_error", "error_type": type(error).__name__}})
