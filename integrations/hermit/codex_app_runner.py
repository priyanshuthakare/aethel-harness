"""Warm isolated Codex App-Server worker inside the pinned WSL outer sandbox.

Preserves identical bwrap/AllowlistProxy/cli-home isolation, protected options,
and per-turn SessionGate(acting=1, editor=0) leases while eliminating repeated
WSL/tar/bwrap/thread startup overhead across turns and streaming real deltas
via `item/agentMessage/delta`.
"""

import fcntl
import hashlib
import json
import os
import queue
import select
import signal
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

from guard_check import ROOT
from auth_check import check as check_auth
from guarded_codex import protected_options
from runner_common import cached_runtime, copy_workspace, emit, receipt, stage_codex_release, workspace_signature
from src.aethel import __version__
from src.aethel.agent_events import AgentEvents, terminal_text
from src.aethel.backends import MODEL_ID
from src.aethel.credential_check import NATIVE_RUNTIME
from src.aethel.session_gate import SessionGate
from src.aethel.wsl_target import identity
from src.aethel.wsl_codex import EFFORTS, HOSTS, STARTUP_TIMEOUT, fingerprint

IDLE_TTL_SECONDS = 180.0


class AuthenticationRequired(OSError):
    pass


def startup_remaining(deadline, stop_path):
    remaining = deadline - time.monotonic()
    if remaining <= 0 or stop_path.exists():
        raise TimeoutError("Codex startup interrupted before admission")
    return remaining


def _auth_signature() -> str:
    """Return mtime/size metadata of host ~/.codex/auth.json without reading token bytes."""
    auth_path = Path.home() / ".codex" / "auth.json"
    try:
        st = auth_path.lstat()
        return f"{st.st_mtime_ns}:{st.st_size}"
    except OSError:
        return "missing"


class _SandboxedAppServer:
    """Manages one sandboxed `codex app-server --stdio` child inside bwrap + AllowlistProxy."""

    def __init__(self, workspace, digests, deadline, stop_path):
        self.proc = self.box = self.proxy = self._tmp = None
        try:
            self._start(workspace, digests, deadline, stop_path)
        except BaseException:
            self.close()
            raise

    def _start(self, workspace, digests, deadline, stop_path):
        from hermit.agent.base import login as codex_login
        from hermit.sandbox import AllowlistProxy, Sandbox

        t_sb0 = time.monotonic()
        self.workspace = str(Path(workspace).resolve(strict=True))
        self.auth_sig = _auth_signature()
        self._tmp = tempfile.TemporaryDirectory(prefix="aethel-appsrv-", dir="/var/tmp")
        root = Path(self._tmp.name)
        release, staging = stage_codex_release(
            root, digests, lambda: startup_remaining(deadline, stop_path),
        )
        self.binary_staging = staging
        self.cli = release / "bin/codex"
        auth_started = time.monotonic()
        if check_auth(self.cli, timeout=min(30, startup_remaining(deadline, stop_path)))["status"] != "chatgpt_file_login_ready":
            startup_remaining(deadline, stop_path)
            raise AuthenticationRequired("ChatGPT file login required")
        self.auth_check_ms = round((time.monotonic() - auth_started) * 1000, 2)
        self.cli_home, self.work, private = root / "cli-home", root / "work", root / "private"
        for d in (self.cli_home, self.work, private):
            d.mkdir(mode=0o700)
        t_cp0 = time.monotonic()
        digest = hashlib.sha256()
        self.copied = copy_workspace(self.workspace, self.work,
                                     lambda: stop_path.exists() or time.monotonic() >= deadline, digest=digest)
        self.ws_sig = digest.hexdigest()
        self.workspace_copy_ms = round((time.monotonic() - t_cp0) * 1000, 2)
        host_path = f"{release / 'codex-resources'}:/usr/bin:/bin"
        os.environ["PATH"] = host_path
        outer_env = {"PATH": host_path, "HOME": str(self.cli_home), "CODEX_HOME": str(self.cli_home), "LANG": "C.UTF-8"}
        blocked = [self.cli_home, private, ROOT / ".aethel", ROOT / "benchmarks"]
        base_dir = Path.home() / ".local/state/aethel/ordinary-turns"
        base_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.login_root = base_dir / "shared-login"
        t_au0 = time.monotonic()
        codex_login.prepare(self.login_root, self.cli_home)
        self.auth_broker_ms = round((time.monotonic() - t_au0) * 1000, 2)

        log_dir = base_dir
        proxy_started = time.monotonic()
        self.proxy = AllowlistProxy(list(HOSTS), log=log_dir / "appsrv-network.jsonl")
        self.box = Sandbox(
            network="allowlist", allow=list(HOSTS), proxy_url=self.proxy.url, enforce="required",
            env_allow=[], framework=False, probe_absent=[ROOT / ".aethel", ROOT / "benchmarks"],
        )
        opts = protected_options(self.cli, {}, blocked, read_only=True)
        cmd = [str(self.cli), "app-server", "--stdio", "-c", "analytics.enabled=false",
               "-c", "features.shell_snapshot=false", "-c", "allow_login_shell=false", *opts]
        args, env = self.box.wrap(cmd, readable=[self.work, release], writable=[self.cli_home],
                                  env=outer_env, home=self.cli_home, keep=["CODEX_HOME"], chdir=self.work)
        self.sandbox_proxy_ms = round((time.monotonic() - proxy_started) * 1000, 2)
        self.sandbox_setup_ms = round((time.monotonic() - t_sb0) * 1000, 2)

        t_sp0 = time.monotonic()
        startup_remaining(deadline, stop_path)
        self.proc = subprocess.Popen(
            args, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.PIPE, start_new_session=True,
        )
        self.cli_spawn_ms = round((time.monotonic() - t_sp0) * 1000, 2)
        self._msg_id = 0
        self._rpc_queues: dict[int, queue.Queue] = {}
        self._active_events: AgentEvents | None = None
        self._turn_done = threading.Event()
        self._active_turn_id: str | None = None
        self._thread_id: str | None = None
        self._thread_model: str | None = None
        self._thread_effort: str | None = None
        self._last_outcome: str | None = None
        self._lock = threading.Lock()
        self._reader = threading.Thread(target=self._read_loop, daemon=True)
        self._reader.start()

        # Perform JSON-RPC initialize handshake (zero model sessions).
        t_init = time.monotonic()
        init_res = self._rpc("initialize", {"clientInfo": {"name": "aethel", "title": "Aethel", "version": __version__}},
                             timeout=min(30, startup_remaining(deadline, stop_path)))
        if "error" in init_res:
            raise RuntimeError(f"App-server initialize failed: {init_res['error']}")
        self._notify("initialized", {})
        self.init_ms = round((time.monotonic() - t_init) * 1000, 2)

    def _read_loop(self):
        for raw in iter(lambda: self.proc.stdout.readline(1 << 20), b""):
            try:
                msg = json.loads(raw)
            except (ValueError, UnicodeError):
                continue
            if not isinstance(msg, dict):
                continue
            mid = msg.get("id")
            if mid is not None and mid in self._rpc_queues:
                self._rpc_queues[mid].put(msg)
                continue
            method = msg.get("method")
            params = msg.get("params") if isinstance(msg.get("params"), dict) else {}
            if method == "turn/started" and isinstance(params.get("turn"), dict):
                self._active_turn_id = params["turn"].get("id")
            if self._active_events is not None:
                self._active_events.feed(raw)
            if method == "turn/completed":
                self._turn_done.set()

    def _send(self, payload: dict):
        data = (json.dumps(payload, ensure_ascii=True) + "\n").encode("utf-8")
        self.proc.stdin.write(data)
        self.proc.stdin.flush()

    def _notify(self, method: str, params: dict):
        self._send({"method": method, "params": params})

    def _rpc(self, method: str, params: dict, *, timeout: float = 30.0) -> dict:
        with self._lock:
            self._msg_id += 1
            mid = self._msg_id
            q: queue.Queue = queue.Queue()
            self._rpc_queues[mid] = q
            self._send({"id": mid, "method": method, "params": params})
        try:
            return q.get(timeout=timeout)
        except queue.Empty as error:
            raise TimeoutError(f"Codex {method} timed out") from error
        finally:
            self._rpc_queues.pop(mid, None)

    def alive(self) -> bool:
        return self.proc.poll() is None

    def matches(self, workspace: str, auth_sig: str) -> bool:
        try:
            resolved = str(Path(workspace).resolve(strict=True))
        except OSError:
            return False
        return (
            resolved == self.workspace
            and auth_sig == self.auth_sig
            and self.alive()
            and workspace_signature(resolved, lambda: False) == self.ws_sig
        )

    def prepare_thread(self, model, effort, deadline, stop_path):
        if (self._thread_id is not None and self._thread_model == model
                and self._thread_effort == effort and self._last_outcome in (None, "completed")):
            return 0.0
        started = time.monotonic()
        res = self._rpc("thread/start", {
            "model": model,
            "cwd": str(self.work),
            "approvalPolicy": "never",
            "ephemeral": True,
        }, timeout=min(30, startup_remaining(deadline, stop_path)))
        config = res.get("result") or {}
        policy = config.get("sandbox") or {}
        active = config.get("activePermissionProfile") or {}
        if active.get("id") != "aethel-probe" or policy.get("type") != "readOnly" or policy.get("networkAccess") is not False:
            raise ValueError("App Server thread did not retain the protected workspace profile")
        thread_id = (config.get("thread") or {}).get("id")
        if not thread_id:
            raise RuntimeError("thread/start did not return a thread id")
        self._thread_id = thread_id
        self._thread_model = model
        self._thread_effort = effort
        self._last_outcome = None
        return round((time.monotonic() - started) * 1000, 2)

    def run_turn(self, request: dict, startup_metrics: dict) -> dict:
        from hermit.agent.base import login as codex_login

        run_id = request["id"]
        prompt = request["prompt"]
        model = request["model"]
        effort = request["effort"]
        timeout = request["timeout"]
        deadline = time.monotonic() + timeout
        stop_path = ROOT / ".aethel/turn-control" / run_id
        interrupted = lambda: stop_path.exists() or time.monotonic() >= deadline

        t_adm0 = time.monotonic()
        run_dir = receipt(run_id)
        remaining = deadline - time.monotonic()
        if remaining <= 0 or interrupted():
            raise TimeoutError("Deadline reached before session admission")
        ledger = SessionGate.create(run_dir / "ledger", remaining, limits={"acting": 1, "editor": 0})
        lock = (run_dir.parent / "execution.lock").open("a")
        events = AgentEvents("codex", lambda event: emit({"kind": "event", "data": event}))
        self._active_events = events
        self._turn_done.clear()
        self._active_turn_id = None
        token = None
        outcome = "failed"
        stopped = None
        try:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                return {"status": "execution_slot_busy", "sessions": 0, "ledger": str(ledger.path)}
            if interrupted():
                raise TimeoutError("Deadline reached before session admission")
            events.native_id(self._thread_id)
            token, _ = ledger.reserve("acting")
            emit({"kind": "dispatched", "id": run_id})
            admission_ms = round((time.monotonic() - t_adm0) * 1000, 2)
            t_req0 = time.monotonic()
            start_res = self._rpc("turn/start", {
                "threadId": self._thread_id,
                "input": [{"type": "text", "text": prompt}],
                "model": model,
                **({"effort": effort} if effort else {}),
            }, timeout=min(20.0, max(1.0, deadline - time.monotonic())))
            turn = (start_res.get("result") or {}).get("turn") or {}
            self._active_turn_id = turn.get("id") or self._active_turn_id
            while not self._turn_done.is_set():
                if not self.alive():
                    break
                if interrupted():
                    stopped = "cancelled" if stop_path.exists() else "timeout"
                    if self._thread_id and self._active_turn_id:
                        try:
                            self._rpc("turn/interrupt", {"threadId": self._thread_id, "turnId": self._active_turn_id}, timeout=5.0)
                        except Exception:
                            pass
                    self._turn_done.wait(timeout=1.5)
                    break
                self._turn_done.wait(timeout=0.05)
            t_done = time.monotonic()
            result = events.result(0 if self.alive() and not stopped else 1)
            if stopped:
                result["status"] = stopped
            outcome = {"completed": "completed", "timeout": "timed_out", "cancelled": "interrupted"}.get(
                result["status"], "failed"
            )
            self._last_outcome = outcome
            if outcome == "completed":
                codex_login.keep_refreshed(self.login_root, self.cli_home)
        finally:
            self._active_events = None
            if token:
                ledger.finish(token, outcome)
            lock.close()
        timings = dict(result.get("timings") or {})
        timings.update({
            **startup_metrics,
            "admission_acquire_ms": admission_ms if token else 0.0,
            "native_turn_wall_ms": round((t_done - t_req0) * 1000, 2),
            "provider_dispatch_to_completion_ms": round((t_done - t_req0) * 1000, 2)
            if result["status"] == "completed" else None,
        })
        result["timings"] = timings
        result.update(ledger=str(ledger.path), admissions=ledger.counts(), sessions=1, staged_files=self.copied)
        (run_dir / "report.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
        return result

    def close(self):
        try:
            if self.proc is not None and self.proc.poll() is None:
                try:
                    self.proc.stdin.close()
                except OSError:
                    pass
                try:
                    self.proc.wait(timeout=1.5)
                except subprocess.TimeoutExpired:
                    os.killpg(self.proc.pid, signal.SIGKILL)
                    self.proc.wait(timeout=2)
        except OSError:
            pass
        for resource, cleanup in ((self.box, "close"), (self.proxy, "close"), (self._tmp, "cleanup")):
            if resource is not None:
                try:
                    getattr(resource, cleanup)()
                except OSError:
                    pass


def _valid_turn_request(req: dict) -> bool:
    run_id, prompt, model, effort = (req.get(k) for k in ("id", "prompt", "model", "effort"))
    return (
        isinstance(run_id, str) and len(run_id) == 32 and all(c in "0123456789abcdef" for c in run_id)
        and isinstance(prompt, str) and 0 < len(prompt) <= 9000
        and isinstance(model, str) and bool(MODEL_ID.fullmatch(model))
        and effort in EFFORTS
        and type(req.get("timeout")) is int and 10 <= req["timeout"] <= 720
        and type(req.get("startup_timeout")) is int and 1 <= req["startup_timeout"] <= STARTUP_TIMEOUT
    )


def main():
    os.umask(0o077)
    if os.geteuid() == 0:
        raise ValueError("Run protected Codex as an ordinary WSL account")
    with tempfile.TemporaryDirectory(prefix="aethel-rtfallback-", dir="/var/tmp") as fallback:
        t_rt0 = time.monotonic()
        runtime_metrics = {}
        packages = cached_runtime(ROOT / NATIVE_RUNTIME, Path(fallback), metrics=runtime_metrics)
        runtime_ms = round((time.monotonic() - t_rt0) * 1000, 2)
        sys.path[:0] = [str(p) for p in packages]
        worker: _SandboxedAppServer | None = None
        last_activity = time.monotonic()
        try:
            while True:
                ready, _, _ = select.select([sys.stdin.buffer], [], [], 15.0)
                if not ready:
                    if (time.monotonic() - last_activity) >= IDLE_TTL_SECONDS:
                        break
                    continue
                raw = sys.stdin.buffer.readline()
                if not raw:
                    break
                if not raw.strip():
                    continue
                last_activity = time.monotonic()
                req = json.loads(raw)
                mode = req.get("mode", "turn")
                if mode == "close":
                    break
                if mode == "ping":
                    emit({"kind": "pong", "alive": bool(worker and worker.alive())})
                    continue
                if mode not in ("turn", "prewarm") or not _valid_turn_request(req):
                    emit({"kind": "report", "data": {"status": "sandbox_error", "error": "Invalid turn request", "sessions": 0}})
                    continue
                try:
                    request_started = time.monotonic()
                    deadline = request_started + req["startup_timeout"]
                    stop_path = ROOT / ".aethel/turn-control" / req["id"]
                    prewarm = mode == "prewarm"
                    proof_timings = {}
                    executable_digests = {}
                    verify_started = time.monotonic()
                    proof = json.loads((ROOT / ".aethel/security/wsl-codex.json").read_text(encoding="utf-8"))
                    if (proof.get("status") != "verified"
                            or proof.get("fingerprint") != fingerprint(timings=proof_timings, executable_digests=executable_digests)
                            or proof.get("kernel") != os.uname().release or proof.get("identity") != identity()):
                        emit({"kind": "report", "data": {"status": "sandbox_error", "error": "Sandbox proof outdated", "sessions": 0}})
                        continue
                    executable_and_policy_verify_ms = round((time.monotonic() - verify_started) * 1000, 2)
                    t_start = time.monotonic()
                    warm = False
                    auth_sig = _auth_signature()
                    if worker is not None and worker.matches(req["workspace"], auth_sig):
                        warm = True
                        auth_started = time.monotonic()
                        if check_auth(worker.cli, timeout=min(30, startup_remaining(deadline, stop_path)))["status"] != "chatgpt_file_login_ready":
                            startup_remaining(deadline, stop_path)
                            raise AuthenticationRequired("ChatGPT file login required")
                        auth_check_ms = round((time.monotonic() - auth_started) * 1000, 2)
                    else:
                        if worker is not None:
                            worker.close()
                        worker = _SandboxedAppServer(req["workspace"], executable_digests, deadline, stop_path)
                        auth_check_ms = worker.auth_check_ms
                    thread_ms = worker.prepare_thread(req["model"], req["effort"], deadline, stop_path)
                    startup_metrics = {
                        "warm_session": warm,
                        "runtime_extract_ms": 0.0 if warm else runtime_ms,
                        "workspace_copy_ms": 0.0 if warm else worker.workspace_copy_ms,
                        **({key: 0 for key in worker.binary_staging} if warm else worker.binary_staging),
                        "sandbox_setup_ms": 0.0 if warm else worker.sandbox_setup_ms,
                        "sandbox_proxy_ms": 0.0 if warm else worker.sandbox_proxy_ms,
                        "auth_broker_ms": 0.0 if warm else worker.auth_broker_ms,
                        "app_server_spawn_ms": 0.0 if warm else worker.cli_spawn_ms,
                        "app_server_init_ms": 0.0 if warm else worker.init_ms,
                        "thread_ready_ms": thread_ms,
                        "executable_and_policy_verify_ms": executable_and_policy_verify_ms,
                        "auth_check_ms": auth_check_ms,
                        **({} if warm else runtime_metrics),
                        **proof_timings,
                    }
                    wait_seconds = startup_remaining(deadline, stop_path)
                    if prewarm:
                        res = {"status": "preflight_ok", "sessions": 0,
                               "active_thread": worker._last_outcome == "completed"}
                    else:
                        emit({"kind": "ready", "id": req["id"]})
                        ready, _, _ = select.select([sys.stdin.buffer], [], [], wait_seconds)
                        if not ready:
                            raise TimeoutError("Host did not acknowledge Codex startup")
                        raw = sys.stdin.buffer.readline()
                        if not raw:
                            break
                        message = json.loads(raw)
                        if message == {"mode": "close"}:
                            break
                        startup_remaining(deadline, stop_path)
                        if message != {"mode": "go", "id": req["id"]}:
                            raise ValueError("Invalid Codex startup acknowledgment")
                        res = worker.run_turn(req, startup_metrics)
                    res.setdefault("timings", {}).update(
                        runner_request_ms=round((time.monotonic() - request_started) * 1000, 2),
                        **startup_metrics,
                    )
                    res["duration_seconds"] = round(time.monotonic() - t_start, 3)
                    emit({"kind": "report", "data": res})
                except (OSError, ValueError, RuntimeError, subprocess.TimeoutExpired) as error:
                    if worker is not None:
                        worker.close()
                        worker = None
                    emit({
                        "kind": "report",
                        "data": {
                            "status": ("timeout" if isinstance(error, (TimeoutError, subprocess.TimeoutExpired))
                                       else "authentication_required" if isinstance(error, AuthenticationRequired)
                                       else "sandbox_error"),
                            "error": terminal_text(str(error) or type(error).__name__),
                            "sessions": 0,
                        },
                    })
                last_activity = time.monotonic()
        finally:
            if worker is not None:
                worker.close()


if __name__ == "__main__":
    main()
