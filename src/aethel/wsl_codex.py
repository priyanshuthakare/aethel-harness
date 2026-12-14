"""Host transport for the protected Linux Codex backend."""

import hashlib
import json
import os
import subprocess
import threading
import time
import uuid
from pathlib import Path

from .codex import PROFILES, VERIFIED_DEFAULT_MODEL, Codex, environment
from .context import ROOT
from .wsl_target import target
from .credential_check import LINUX_CODEX, NATIVE_RUNTIME
from .model_inventory import wsl_command

EFFORTS = {None, "none", "minimal", "low", "medium", "high", "xhigh", "max", "ultra", "persistent"}
HOSTS = ("chatgpt.com", "auth.openai.com")
PROOF = ROOT / ".aethel/security/wsl-codex.json"
CONTROL = ROOT / ".aethel/turn-control"
STARTUP_TIMEOUT = 120
INPUTS = (LINUX_CODEX, NATIVE_RUNTIME, "src/aethel/__init__.py", "src/aethel/wsl_target.py", "src/aethel/model_inventory.py",
          "src/aethel/credential_check.py", "integrations/hermit/runner_common.py",
          "integrations/hermit/agent_runner.py", "integrations/hermit/codex_app_runner.py",
          "integrations/hermit/auth_check.py", "integrations/hermit/guarded_codex.py",
          "integrations/hermit/guard_check.py", "integrations/hermit/credential_probe.py",
          "integrations/hermit/exec_config_probe.py",
          "src/aethel/wsl_codex.py", "src/aethel/agent_events.py", "src/aethel/session_gate.py")


def fingerprint(*, timings=None, executable_digests=None):
    from .verified_cache import hash_file

    digest = hashlib.sha256(json.dumps(target(), sort_keys=True).encode())
    binary = ROOT / LINUX_CODEX
    executables = (binary, binary.with_name("codex-code-mode-host"),
                   binary.parent.parent / "codex-resources" / "bwrap")
    for path in [*(ROOT / value for value in INPUTS), *executables[1:]]:
        started = time.monotonic()
        sha256 = hash_file(path)
        digest.update(bytes.fromhex(sha256))
        if executable_digests is not None and path in executables:
            executable_digests[path] = sha256
        if timings is not None and path == binary:
            timings["executable_verify_ms"] = round((time.monotonic() - started) * 1000, 2)
    return digest.hexdigest()


def native_path(path):
    path = Path(path).resolve(strict=True)
    if os.name == "nt":
        if len(path.drive) != 2 or path.drive[1] != ":":
            raise ValueError("Protected WSL execution requires a local Windows drive path")
        return "/mnt/" + path.drive[0].lower() + path.as_posix()[2:]
    return str(path)


def runner_command():
    return wsl_command(["/usr/bin/python3", "integrations/hermit/agent_runner.py"])


def proof_ready():
    try:
        report = json.loads(PROOF.read_text(encoding="utf-8"))
        return report.get("status") == "verified" and report.get("fingerprint") == fingerprint()
    except (ValueError, OSError):
        return False


def check_isolation():
    try:
        process = subprocess.run(runner_command(), cwd=ROOT, env=environment(), input=b'{"mode":"probe"}\n',
                                 capture_output=True, timeout=90, check=False)
    except subprocess.TimeoutExpired as error:
        raise ValueError("The protected Codex isolation probe exceeded its wall-clock limit") from error
    if process.returncode:
        raise ValueError("The protected Codex isolation probe could not run")
    result = json.loads(process.stdout.replace(b"\0", b""))
    if result.get("status") != "verified" or result.get("fingerprint") != fingerprint():
        raise ValueError(f"Protected Codex probe failed: {result}")
    PROOF.parent.mkdir(parents=True, exist_ok=True)
    PROOF.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    return result


class WslCodex:
    name = "codex"

    def __init__(self, model=None, effort=None, on_event=None):
        self.model = model or VERIFIED_DEFAULT_MODEL
        self.effort = effort
        self.on_event = on_event

    def execute(self, workspace, profile, prompt, timeout, cancelled):
        effort = self.effort or PROFILES[profile] or "medium"
        baseline = {"provider": "codex", "backend": "codex", "model_provider": "openai",
                    "quota_group": "chatgpt", "model": self.model, "reasoning_effort": effort,
                    "sessions": 0, "backend_metadata": {"codex": {"host": "wsl_isolated"}}}
        if not proof_ready():
            return dict(baseline, status="sandbox_error", error="Run aethel providers check codex first")
        launch_id = uuid.uuid4().hex
        timeout = min(timeout, 720)
        request = {"workspace": native_path(workspace), "prompt": prompt, "id": launch_id,
                   "model": self.model, "effort": effort, "timeout": timeout}
        CONTROL.mkdir(mode=0o700, parents=True, exist_ok=True)
        stop_path = CONTROL / launch_id
        kwargs = {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if os.name == "nt" else {"start_new_session": True}
        process = subprocess.Popen(runner_command(), cwd=ROOT, env=environment(), stdin=subprocess.PIPE,
                                   stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, **kwargs)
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
        started = time.monotonic()
        t_spawned = time.monotonic()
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
        merged = dict(baseline, **{"status": stopping or "provider_error"}) | report
        merged["timings"] = {
            **(merged.get("timings") or {}),
            "host_process_spawn_ms": round((t_spawned - started) * 1000, 2),
            "host_wall_ms": round((t_done - started) * 1000, 2),
            "warm_session": False,
        }
        return merged


class PersistentWslCodex:
    """Scoped warm WSL app-server controller for an interactive session with one-shot fallback."""

    def __init__(self, *, idle_ttl: float = 300.0, allow_fallback: bool = True,
                 startup_timeout: int = STARTUP_TIMEOUT):
        if type(startup_timeout) is not int or not 1 <= startup_timeout <= STARTUP_TIMEOUT:
            raise ValueError("Invalid Codex startup timeout")
        self._startup_timeout = startup_timeout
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
        self._last_model = None
        self._last_effort = None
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

    def has_active_thread(self, workspace, model, effort, *, scope_key: str | None = None) -> bool:
        with self._lock:
            return bool(
                self._process is not None
                and self._process.poll() is None
                and self._active_thread
                and self._workspace == Path(workspace).resolve()
                and self._last_model == model
                and self._last_effort == effort
                and (scope_key is None or self._config_sig == scope_key)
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

    def for_turn(self, model=None, effort=None, on_event=None, *, strict=False):
        return _PersistentTurnAdapter(self, model or VERIFIED_DEFAULT_MODEL, effort, on_event, strict=strict)

    def prewarm(self, workspace, *, model=VERIFIED_DEFAULT_MODEL, effort="medium", timeout=75):
        """Initialize the scoped protected worker without starting a native model turn."""
        return self.execute_turn(workspace, "execution", "model-free preflight", timeout, lambda: False,
                                 model=model, effort=effort, on_event=None, prewarm=True)

    def _ensure_worker(self):
        if self._process is not None:
            if self._process.poll() is None and (time.monotonic() - self._last_used) < self._idle_ttl:
                return self._process
            self.close()
        cmd = wsl_command(["/usr/bin/python3", "integrations/hermit/codex_app_runner.py"])
        kwargs = {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if os.name == "nt" else {"start_new_session": True}
        self._process = subprocess.Popen(
            cmd, cwd=ROOT, env=environment(), stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL, **kwargs,
        )
        self._active_thread = False
        self._last_used = time.monotonic()
        return self._process

    def execute_turn(self, workspace, profile, prompt, timeout, cancelled, *, model, effort, on_event,
                     strict=False, prewarm=False):
        startup_started = time.monotonic()
        startup_budget = min(timeout, STARTUP_TIMEOUT) if prewarm else self._startup_timeout
        startup_deadline = startup_started + startup_budget
        if not proof_ready():
            return {
                "provider": "codex", "backend": "codex", "model_provider": "openai",
                "quota_group": "chatgpt", "model": model, "reasoning_effort": effort or "medium",
                "sessions": 0, "status": "sandbox_error", "error": "Run aethel providers check codex first",
            }
        effort_val = effort or PROFILES[profile] or "medium"
        launch_id = uuid.uuid4().hex
        timeout = min(timeout, 720)
        CONTROL.mkdir(mode=0o700, parents=True, exist_ok=True)
        stop_path = CONTROL / launch_id
        with self._lock:
            t0 = time.monotonic()
            deadline = startup_deadline
            if cancelled() or time.monotonic() >= deadline:
                return {
                    "provider": "codex", "backend": "codex", "model_provider": "openai",
                    "quota_group": "chatgpt", "model": model, "reasoning_effort": effort_val,
                    "sessions": 0, "status": "cancelled" if cancelled() else "timeout",
                }
            proc = self._ensure_worker()
            t_spawned = time.monotonic()
            remaining = deadline - t_spawned
            if cancelled() or remaining <= 0:
                self.close()
                return {
                    "provider": "codex", "backend": "codex", "model_provider": "openai",
                    "quota_group": "chatgpt", "model": model, "reasoning_effort": effort_val,
                    "sessions": 0, "status": "cancelled" if cancelled() else "timeout",
                }
            request = {
                "mode": "prewarm" if prewarm else "turn", "workspace": native_path(workspace), "prompt": prompt,
                "id": launch_id, "model": model, "effort": effort_val,
                "timeout": timeout if not prewarm else 10,
                "startup_timeout": max(1, int(remaining)),
            }
            report = {}
            dispatched = {"value": False}
            report_ready = threading.Event()
            worker_ready = threading.Event()
            turn_started = None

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
                    if row.get("kind") == "ready" and row.get("id") == launch_id:
                        worker_ready.set()
                    elif row.get("kind") == "dispatched":
                        dispatched["value"] = True
                    elif row.get("kind") == "event" and on_event:
                        on_event(row["data"])
                    elif row.get("kind") == "report" and isinstance(row.get("data"), dict):
                        report.update(row["data"])
                        report_ready.set()
                        return

            waiter = threading.Thread(target=_wait_turn, daemon=True)
            stopping = None
            try:
                proc.stdin.write((json.dumps(request) + "\n").encode("utf-8"))
                proc.stdin.flush()
                waiter.start()
                while not report_ready.is_set():
                    if proc.poll() is not None:
                        break
                    if cancelled() or time.monotonic() >= deadline:
                        stopping = "cancelled" if cancelled() else "timeout"
                        stop_path.touch()
                        report_ready.wait(timeout=2.0)
                        break
                    if worker_ready.is_set() and turn_started is None and not prewarm:
                        turn_started = time.monotonic()
                        deadline = turn_started + timeout
                        proc.stdin.write((json.dumps({"mode": "go", "id": launch_id}) + "\n").encode("utf-8"))
                        proc.stdin.flush()
                    report_ready.wait(timeout=0.05)
                waiter.join(timeout=2.0)
            except KeyboardInterrupt:
                stopping = "cancelled"
                stop_path.touch()
                report_ready.wait(timeout=2.0)
            except (OSError, BrokenPipeError):
                report = {}
            finally:
                if stopping:
                    self.close()
                stop_path.unlink(missing_ok=True)
                self._last_used = time.monotonic()
            if not report:
                self.close()
                if stopping:
                    return {
                        "provider": "codex", "backend": "codex", "model_provider": "openai",
                        "quota_group": "chatgpt", "model": model, "reasoning_effort": effort_val,
                        "sessions": 1 if dispatched["value"] else 0, "status": stopping,
                    }
                if dispatched["value"]:
                    # Never silently retry an uncertain already-started turn in a fresh bounded session.
                    return {
                        "provider": "codex", "backend": "codex", "model_provider": "openai",
                        "quota_group": "chatgpt", "model": model, "reasoning_effort": effort_val,
                        "sessions": 1, "status": "provider_error",
                        "error": "App-server worker exited after turn dispatch; refusing duplicate retry.",
                    }
                if strict or prewarm or not self._allow_fallback:
                    return {
                        "provider": "codex", "backend": "codex", "model_provider": "openai",
                        "quota_group": "chatgpt", "model": model, "reasoning_effort": effort_val,
                        "sessions": 0, "status": "provider_error",
                        "error": "Persistent Codex app-server failed before dispatch; strict persistent mode forbids one-shot fallback.",
                    }
                remaining = timeout if turn_started is None else deadline - time.monotonic()
                if cancelled() or remaining <= 0:
                    return {
                        "provider": "codex", "backend": "codex", "model_provider": "openai",
                        "quota_group": "chatgpt", "model": model, "reasoning_effort": effort_val,
                        "sessions": 0, "status": "cancelled" if cancelled() else "timeout",
                    }
                return WslCodex(model, effort_val, on_event).execute(
                    workspace, profile, prompt, max(1, int(remaining)), cancelled,
                )
            if stopping:
                return {**report, "status": stopping}
            if prewarm:
                self._active_thread = self._active_thread and report.get("active_thread") is True
            elif report.get("status") == "completed":
                self._active_thread = True
                self._last_model = model
                self._last_effort = effort_val
            else:
                self._active_thread = False
            self._schedule_reaper()
            t_done = time.monotonic()
            report.setdefault("provider", "codex")
            report.setdefault("backend", "codex")
            report.setdefault("model_provider", "openai")
            report.setdefault("quota_group", "chatgpt")
            report.setdefault("model", model)
            report.setdefault("reasoning_effort", effort_val)
            if dispatched["value"]:
                report["sessions"] = max(1, report.get("sessions", 0))
            report["timings"] = {
                **(report.get("timings") or {}),
                "host_startup_ms": round(((turn_started or t_done) - startup_started) * 1000, 2),
                "host_process_spawn_ms": round((t_spawned - t0) * 1000, 2),
                "host_wall_ms": round((t_done - t0) * 1000, 2),
            }
            return report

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


class _PersistentTurnAdapter:
    name = "codex"

    def __init__(self, controller: PersistentWslCodex, model: str, effort: str | None, on_event, *, strict=False):
        self._controller = controller
        self.model = model
        self.effort = effort
        self.on_event = on_event
        self.strict = strict

    def execute(self, workspace, profile, prompt, timeout, cancelled):
        return self._controller.execute_turn(
            workspace, profile, prompt, timeout, cancelled,
            model=self.model, effort=self.effort, on_event=self.on_event, strict=self.strict,
        )

