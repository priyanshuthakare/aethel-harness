"""Host transport and WSL outer-isolation checks for Antigravity and OpenCode."""

import json
import os
import subprocess
import threading
import time
import uuid
from pathlib import Path

from .backends import linux_location
from .codex import Codex, environment
from .context import ROOT
from .credential_check import (
    LINUX_ANTIGRAVITY, LINUX_ANTIGRAVITY_SHA256, LINUX_CODEX, NATIVE_RUNTIME,
)
from .model_inventory import wsl_command
from .wsl_codex import CONTROL, native_path

ANTIGRAVITY_HOSTS = (
    "daily-cloudcode-pa.googleapis.com",
    "cloudcode-pa.googleapis.com",
    "oauth2.googleapis.com",
    "accounts.google.com",
    "generativelanguage.googleapis.com",
)
OPENCODE_PROVIDER_HOSTS = {
    "opencode": ("opencode.ai",),
    "openai": ("api.openai.com", "chatgpt.com", "auth.openai.com"),
    "anthropic": ("api.anthropic.com", "console.anthropic.com"),
    "google": ("generativelanguage.googleapis.com", "oauth2.googleapis.com"),
    "nvidia": ("integrate.api.nvidia.com",),
    "agentrouter": ("agentrouter.org",),
    "zenmux": ("zenmux.ai",),
    "moonshotai": ("api.moonshot.cn", "api.moonshot.ai"),
}
BACKEND_PROOFS = {
    "antigravity": ROOT / ".aethel/security/wsl-antigravity.json",
    "opencode": ROOT / ".aethel/security/wsl-opencode.json",
}
BACKEND_RUNNERS = {
    "antigravity": "integrations/hermit/antigravity_runner.py",
    "opencode": "integrations/hermit/opencode_runner.py",
}


def backend_fingerprint(name):
    if name not in BACKEND_RUNNERS:
        raise ValueError("Unknown isolated backend")
    from .verified_cache import fingerprint_files

    bwrap = (ROOT / LINUX_CODEX).parent.parent / "codex-resources" / "bwrap"
    paths = [
        ROOT / NATIVE_RUNTIME,
        ROOT / "integrations/hermit/runner_common.py",
        ROOT / BACKEND_RUNNERS[name],
        ROOT / "src/aethel/wsl_backends.py",
        ROOT / "src/aethel/wsl_target.py",
        ROOT / ".aethel/wsl.json",
        ROOT / "src/aethel/agent_events.py",
        ROOT / "src/aethel/session_gate.py",
        ROOT / "src/aethel/backends.py",
        bwrap,
    ]
    if name == "opencode":
        paths.extend([
            ROOT / "src/aethel/context.py",
            ROOT / "src/aethel/acp_controller.py",
            ROOT / "src/aethel/acp_opencode.py",
            ROOT / "src/aethel/acp_turn.py",
            ROOT / "integrations/hermit/acp_opencode.py",
            ROOT / "integrations/hermit/acp_stdio.py",
        ])
    elif name == "antigravity":
        paths.extend([
            ROOT / LINUX_ANTIGRAVITY,
            ROOT / "src/aethel/antigravity_profile.py",
            ROOT / "integrations/hermit/agy_acp_probe.py",
        ])
    return fingerprint_files([path for path in paths if path.is_file()])


def backend_proof_ready(name):
    if name not in BACKEND_PROOFS or not linux_location(name):
        return False
    try:
        report = json.loads(BACKEND_PROOFS[name].read_text(encoding="utf-8"))
        if report.get("status") != "verified" or report.get("fingerprint") != backend_fingerprint(name):
            return False
        if name == "antigravity":
            return (report.get("executable") or {}).get("sha256") == LINUX_ANTIGRAVITY_SHA256
        return True
    except (ValueError, OSError):
        return False


def backend_credential_isolated(name):
    """Return True only when staged credentials cannot be read by agent-controlled same-UID tools."""
    if name == "codex":
        return True
    if not backend_proof_ready(name):
        return False
    if name == "opencode":
        try:
            report = json.loads(BACKEND_PROOFS["opencode"].read_text(encoding="utf-8"))
            return bool(((report.get("checks") or {}).get("plan_tool_policy") or {}).get("ok"))
        except (ValueError, OSError):
            return False
    if name == "antigravity":
        try:
            report = json.loads(BACKEND_PROOFS["antigravity"].read_text(encoding="utf-8"))
            return bool(((report.get("checks") or {}).get("same_uid_credential_isolation") or {}).get("verified"))
        except (ValueError, OSError):
            return False
    return False


def wsl_antigravity_auth():
    linux_bin = linux_location("antigravity")
    if not linux_bin:
        return {"status": "linux_binary_missing"}
    try:
        proc = subprocess.run(wsl_command([linux_bin, "login", "--status"]), cwd=ROOT, env=environment(),
                              stdin=subprocess.DEVNULL, capture_output=True, timeout=25, check=False)
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return {"status": "unavailable"}
    text = (proc.stdout + proc.stderr).decode(errors="replace").replace("\0", "").strip()
    if proc.returncode == 0:
        account = None
        marker = "signed in as "
        low = text.lower()
        if marker in low:
            idx = low.index(marker) + len(marker)
            tail = text[idx:].split("(", 1)[0].strip().rstrip(".")
            if tail:
                account = tail[:80]
        return {"status": "signed_in", "account": account}
    return {"status": "isolated_login_required"}


def wsl_opencode_auth():
    linux_bin = linux_location("opencode")
    if not linux_bin:
        return {"status": "linux_binary_missing", "providers": [], "credential_count": 0}
    try:
        proc = subprocess.run(wsl_command([linux_bin, "--pure", "auth", "list"]), cwd=ROOT, env=environment(),
                              stdin=subprocess.DEVNULL, capture_output=True, timeout=25, check=False)
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return {"status": "unavailable", "providers": [], "credential_count": None}
    if proc.returncode != 0:
        return {"status": "unavailable", "providers": [], "credential_count": None}
    from .backends import _parse_opencode_auth

    output = proc.stdout.decode(errors="replace").replace("\0", "")
    configured, env_vars, cred_count = _parse_opencode_auth(output)
    status = "configured" if (configured or (cred_count and cred_count > 0)) else "no_wsl_credentials"
    return {
        "status": status,
        "providers": configured,
        "environment_credentials": env_vars,
        "credential_count": cred_count or 0,
    }


def wsl_batch_auth():
    """Query Codex, Antigravity, and OpenCode WSL auth in a single WSL invocation."""
    codex_bin = linux_location("codex")
    if os.name == "nt":
        from .model_inventory import wsl_command

        try:
            proc = subprocess.run(
                wsl_command(["/usr/bin/python3", "integrations/hermit/wsl_auth_probe.py"]),
                cwd=ROOT, env=environment(), stdin=subprocess.DEVNULL, capture_output=True, timeout=45, check=False,
            )
            if proc.returncode == 0:
                return json.loads(proc.stdout.replace(b"\0", b""))
        except (OSError, ValueError, subprocess.TimeoutExpired):
            pass
    return {
        "codex": {"status": "available" if codex_bin else "linux_binary_missing"},
        "antigravity": wsl_antigravity_auth(),
        "opencode": wsl_opencode_auth(),
    }


def wsl_auth_status(name):
    if name == "antigravity":
        return wsl_antigravity_auth()["status"]
    if name == "opencode":
        return wsl_opencode_auth()["status"]
    linux_bin = linux_location(name)
    return "available" if linux_bin else "linux_binary_missing"


def backend_runner_command(name):
    return wsl_command(["/usr/bin/python3", BACKEND_RUNNERS[name]])


def check_backend_isolation(name):
    if name not in BACKEND_RUNNERS:
        raise ValueError("Unsupported backend isolation check")
    linux_bin = linux_location(name)
    if not linux_bin:
        hint = (
            "Install Linux agy in WSL2, sign in headlessly via "
            "`aethel providers connect antigravity --wsl`, "
            "then re-run `aethel providers check antigravity`."
            if name == "antigravity" else
            "Stage Linux opencode at upstream/opencode-linux/bin/opencode (or in WSL2), "
            "authorize a subscription provider via `opencode auth login`, "
            "then re-run `aethel providers check opencode`."
        )
        return {
            "backend": name,
            "status": "linux_binary_missing",
            "verified": False,
            "live_enabled": False,
            "fingerprint": backend_fingerprint(name),
            "next_step": hint,
        }
    try:
        process = subprocess.run(backend_runner_command(name), cwd=ROOT, env=environment(),
                                 input=b'{"mode":"probe"}\n', capture_output=True, timeout=90, check=False)
    except subprocess.TimeoutExpired as error:
        raise ValueError(f"The protected {name} isolation probe exceeded its wall-clock limit") from error
    if process.returncode:
        raise ValueError(f"The protected {name} isolation probe could not run")
    result = json.loads(process.stdout.replace(b"\0", b""))
    if result.get("status") != "verified" or result.get("fingerprint") != backend_fingerprint(name):
        raise ValueError(f"Protected {name} probe failed: {result}")
    proof_path = BACKEND_PROOFS[name]
    proof_path.parent.mkdir(parents=True, exist_ok=True)
    proof_path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    return result


class _WslStreamBackend:
    name = ""
    model_provider = ""
    default_quota_group = None

    def __init__(self, model, effort=None, on_event=None, *, native_session=None, allowed_providers=()):
        self.model = model
        self.effort = effort
        self.on_event = on_event
        self.native_session = native_session
        self.allowed_providers = list(allowed_providers)
        self.workspace_free = False

    def execute(self, workspace, profile, prompt, timeout, cancelled):
        baseline = {
            "provider": self.name,
            "backend": self.name,
            "model_provider": self.model_provider,
            "quota_group": self.default_quota_group,
            "model": self.model,
            "reasoning_effort": self.effort,
            "sessions": 0,
            "backend_metadata": {self.name: {"host": "wsl_isolated"}},
        }
        if not backend_proof_ready(self.name):
            return dict(baseline, status="sandbox_error",
                        error=f"Run aethel providers check {self.name} after installing the WSL Linux binary")
        launch_id = uuid.uuid4().hex
        timeout = min(timeout, 720)
        request = {
            "workspace": native_path(workspace),
            "prompt": prompt,
            "id": launch_id,
            "model": self.model,
            "effort": self.effort,
            "native_session": self.native_session,
            "allowed_providers": self.allowed_providers,
            "workspace_free": bool(self.workspace_free),
            "timeout": timeout,
        }
        CONTROL.mkdir(mode=0o700, parents=True, exist_ok=True)
        stop_path = CONTROL / launch_id
        kwargs = {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if os.name == "nt" else {"start_new_session": True}
        started = time.monotonic()
        process = subprocess.Popen(backend_runner_command(self.name), cwd=ROOT, env=environment(),
                                   stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, **kwargs)
        t_spawned = time.monotonic()
        report = {}

        def read():
            for line in process.stdout:
                try:
                    row = json.loads(line.replace(b"\0", b""))
                except (ValueError, UnicodeError):
                    continue
                if not isinstance(row, dict):
                    continue
                if row.get("kind") == "report" and isinstance(row.get("data"), dict):
                    report.update(row["data"])
                elif row.get("kind") == "event" and self.on_event:
                    self.on_event(row["data"])

        thread = threading.Thread(target=read, daemon=True)
        thread.start()
        stopping = None
        try:
            try:
                process.stdin.write(json.dumps(request).encode() + b"\n")
                process.stdin.close()
                while process.poll() is None:
                    if cancelled() or time.monotonic() - started >= timeout + 12:
                        stopping = "cancelled" if cancelled() else "timeout"
                        break
                    try:
                        process.wait(timeout=0.05)
                    except subprocess.TimeoutExpired:
                        pass
            except KeyboardInterrupt:
                stopping = "cancelled"
            except BrokenPipeError:
                pass
            if stopping and process.poll() is None:
                stop_path.touch()
                try:
                    process.wait(timeout=12)
                except subprocess.TimeoutExpired:
                    Codex.stop(process)
            process.wait(timeout=5)
            thread.join(timeout=2)
        finally:
            if process.poll() is None:
                stop_path.touch()
                Codex.stop(process)
            stop_path.unlink(missing_ok=True)
        t_done = time.monotonic()
        merged = dict(baseline, status="provider_error") | report
        if stopping:
            merged["status"] = stopping
        host_ms = {
            "host_process_spawn_ms": round((t_spawned - started) * 1000, 2),
            "host_wall_ms": round((t_done - started) * 1000, 2),
        }
        timings = {**(merged.get("timings") or {}), **host_ms}
        runner_ms = timings.get("runner_wall_ms")
        if isinstance(runner_ms, (int, float)) and 0 <= runner_ms <= host_ms["host_wall_ms"]:
            # WSL process launch and frame transport, excluding the child runner interval.
            timings["wsl_startup_ms"] = round(host_ms["host_wall_ms"] - runner_ms, 2)
        native_ms = timings.get("native_cli_wall_ms")
        if isinstance(native_ms, (int, float)) and 0 <= native_ms <= host_ms["host_wall_ms"]:
            timings["host_outside_native_ms"] = round(host_ms["host_wall_ms"] - native_ms, 2)
        merged["timings"] = timings
        return merged


class WslAntigravity(_WslStreamBackend):
    name = "antigravity"
    model_provider = "google"
    default_quota_group = "google-antigravity"


class WslOpenCode(_WslStreamBackend):
    name = "opencode"
    model_provider = "selected_per_model"
    default_quota_group = "unassigned"


class PersistentWslOpenCode:
    """Long-lived WSL OpenCode ACP worker wrapping AcpSessionController across turns."""

    def __init__(self, idle_ttl: float = 180.0, *, allow_fallback: bool = True):
        self._idle_ttl = idle_ttl
        self._allow_fallback = allow_fallback
        self._lock = threading.Lock()
        self._process = None
        self._project: str | None = None
        self._workspace: Path | None = None
        self._session_id: str | None = None
        self._config_sig: str | None = None
        self._active_thread = False
        self._last_used = 0.0
        self._last_model: str | None = None
        self._last_effort: str | None = None
        self._last_workspace_free: bool | None = None
        self._reaper: threading.Timer | None = None

    def _schedule_reaper(self) -> None:
        if self._reaper is not None:
            self._reaper.cancel()
            self._reaper = None
        if self._process is None:
            return
        timer = threading.Timer(self._idle_ttl + 1.0, self._reap_if_idle)
        timer.daemon = True
        self._reaper = timer
        timer.start()

    def _reap_if_idle(self) -> None:
        if not self._lock.acquire(blocking=False):
            return
        try:
            if self._process is not None and (time.monotonic() - self._last_used) >= self._idle_ttl:
                self.close()
        finally:
            self._lock.release()

    def has_active_thread(self, workspace, model, effort, *, scope_key: str | None = None,
                          workspace_free: bool | None = None) -> bool:
        with self._lock:
            return bool(
                self._process is not None
                and self._process.poll() is None
                and self._active_thread
                and self._workspace == Path(workspace).resolve()
                and self._last_model == model
                and self._last_effort == effort
                and (scope_key is None or self._config_sig == scope_key)
                and (workspace_free is None or self._last_workspace_free == workspace_free)
                and (time.monotonic() - self._last_used) < self._idle_ttl
            )

    def scope(self, project: str, workspace: Path, session_id: str | None, *, config_sig: str | None = None) -> None:
        ws = Path(workspace).resolve()
        if (self._project != project or self._workspace != ws or
                (config_sig is not None and self._config_sig is not None and config_sig != self._config_sig) or
                (session_id and self._session_id and session_id != self._session_id)):
            self.close()
        self._project = project
        self._workspace = ws
        self._session_id = session_id
        if config_sig is not None:
            self._config_sig = config_sig

    def for_turn(self, model: str, effort: str | None = None, on_event=None, *, allowed_providers=()):
        return _PersistentOpenCodeTurnAdapter(self, model, effort, on_event, allowed_providers=allowed_providers)

    def _ensure_worker(self):
        if self._process is not None:
            if self._process.poll() is None and (time.monotonic() - self._last_used) < self._idle_ttl:
                return self._process
            self.close()
        cmd = wsl_command(["/usr/bin/python3", "integrations/hermit/opencode_runner.py", "--acp-server"])
        kwargs = {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if os.name == "nt" else {"start_new_session": True}
        self._process = subprocess.Popen(
            cmd, cwd=ROOT, env=environment(), stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL, **kwargs,
        )
        self._active_thread = False
        self._last_used = time.monotonic()
        return self._process

    def preflight(self, workspace, *, model: str, effort: str | None = None,
                  allowed_providers=(), timeout: int = 90, cancelled=lambda: False):
        return self.execute_turn(
            workspace, "execution", "preflight", timeout, cancelled,
            model=model, effort=effort, on_event=None,
            allowed_providers=allowed_providers, workspace_free=False, preflight_only=True,
        )

    def execute_turn(self, workspace, profile, prompt, timeout, cancelled, *,
                     model, effort, on_event, allowed_providers, workspace_free=False,
                     preflight_only=False):
        baseline = {
            "provider": "opencode", "backend": "opencode", "model_provider": "selected_per_model",
            "quota_group": "unassigned", "model": model, "reasoning_effort": effort, "sessions": 0,
        }
        if not backend_proof_ready("opencode"):
            return dict(baseline, status="sandbox_error",
                        error="Run aethel providers check opencode after installing the WSL Linux binary")
        launch_id = uuid.uuid4().hex
        timeout = min(timeout, 720)
        CONTROL.mkdir(mode=0o700, parents=True, exist_ok=True)
        stop_path = CONTROL / launch_id
        with self._lock:
            t0 = time.monotonic()
            deadline = t0 + timeout
            if cancelled() or time.monotonic() >= deadline:
                return dict(baseline, status="cancelled" if cancelled() else "timeout")
            proc = self._ensure_worker()
            t_spawned = time.monotonic()
            remaining = deadline - t_spawned
            if cancelled() or remaining <= 0:
                self.close()
                return dict(baseline, status="cancelled" if cancelled() else "timeout")
            request = {
                "mode": "acp_turn",
                "project": self._project or "default",
                "workspace": native_path(workspace),
                "prompt": prompt,
                "id": launch_id,
                "model": model,
                "effort": effort,
                "allowed_providers": list(allowed_providers),
                "workspace_free": bool(workspace_free),
                "preflight_only": bool(preflight_only),
                "scope_sig": self._config_sig or "",
                "timeout": max(1, min(720, int(remaining))),
            }
            report = {}
            dispatched = {"value": False}
            report_ready = threading.Event()

            def _wait_turn():
                while True:
                    line = proc.stdout.readline()
                    if not line:
                        report_ready.set()
                        return
                    try:
                        row = json.loads(line.replace(b"\0", b""))
                    except (ValueError, UnicodeError):
                        continue
                    if not isinstance(row, dict):
                        continue
                    if row.get("kind") == "dispatched":
                        dispatched["value"] = True
                    elif row.get("kind") == "event" and on_event:
                        on_event(row["data"])
                    elif row.get("kind") == "report" and isinstance(row.get("data"), dict):
                        report.update(row["data"])
                        report_ready.set()
                        return

            waiter = threading.Thread(target=_wait_turn, daemon=True)
            waiter.start()
            stopping = None
            try:
                proc.stdin.write((json.dumps(request) + "\n").encode("utf-8"))
                proc.stdin.flush()
                while not report_ready.is_set():
                    if proc.poll() is not None:
                        break
                    if cancelled() or time.monotonic() >= deadline:
                        stopping = "cancelled" if cancelled() else "timeout"
                        stop_path.touch()
                        report_ready.wait(timeout=2.0)
                        break
                    report_ready.wait(timeout=0.05)
                waiter.join(timeout=2.0)
            except (OSError, BrokenPipeError):
                report = {}
            finally:
                stop_path.unlink(missing_ok=True)
                self._last_used = time.monotonic()
            if not report:
                self.close()
                if stopping:
                    return dict(baseline, sessions=1 if dispatched["value"] else 0, status=stopping)
                if dispatched["value"]:
                    return dict(
                        baseline, sessions=1, status="provider_error",
                        error="OpenCode ACP worker exited after turn dispatch; refusing duplicate retry.",
                    )
                if not self._allow_fallback or preflight_only:
                    return dict(
                        baseline, sessions=0, status="provider_error",
                        error="OpenCode ACP worker failed before dispatch; strict ACP mode forbids one-shot fallback.",
                    )
                remaining = deadline - time.monotonic()
                if cancelled() or remaining <= 0:
                    return dict(baseline, sessions=0, status="cancelled" if cancelled() else "timeout")
                fallback = WslOpenCode(model, effort, on_event, allowed_providers=allowed_providers)
                fallback.workspace_free = bool(workspace_free)
                return fallback.execute(workspace, profile, prompt, max(1, int(remaining)), cancelled)
            if report.get("status") == "completed" or (preflight_only and report.get("status") == "preflight_ok"):
                self._active_thread = True
                self._last_model = model
                self._last_effort = effort
                self._last_workspace_free = bool(workspace_free)
            else:
                self._active_thread = False
                if stopping:
                    report["status"] = stopping
            self._schedule_reaper()
            t_done = time.monotonic()
            merged = dict(baseline) | report
            merged["timings"] = {
                **(merged.get("timings") or {}),
                "host_process_spawn_ms": round((t_spawned - t0) * 1000, 2),
                "host_wall_ms": round((t_done - t0) * 1000, 2),
            }
            return merged

    def close(self) -> None:
        if self._reaper is not None:
            self._reaper.cancel()
            self._reaper = None
        proc = self._process
        self._process = None
        self._active_thread = False
        if proc is None:
            return
        try:
            if proc.poll() is None and proc.stdin:
                proc.stdin.write(b'{"mode":"close"}\n')
                proc.stdin.flush()
                proc.stdin.close()
                proc.wait(timeout=2)
        except (OSError, subprocess.TimeoutExpired):
            Codex.stop(proc)


class _PersistentOpenCodeTurnAdapter:
    name = "opencode"

    def __init__(self, controller: PersistentWslOpenCode, model: str, effort: str | None,
                 on_event, *, allowed_providers=()):
        self._controller = controller
        self.model = model
        self.effort = effort
        self.on_event = on_event
        self.allowed_providers = list(allowed_providers)
        self.workspace_free = False

    def execute(self, workspace, profile, prompt, timeout, cancelled):
        return self._controller.execute_turn(
            workspace, profile, prompt, timeout, cancelled,
            model=self.model, effort=self.effort, on_event=self.on_event,
            allowed_providers=self.allowed_providers, workspace_free=self.workspace_free,
        )
