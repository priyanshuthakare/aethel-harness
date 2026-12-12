"""Subscription-only provider using Codex's noninteractive JSON event stream."""

import json
import os
import platform
import re
import shutil
import signal
import subprocess
import tempfile
import threading
import time
from pathlib import Path

from .state import redact

VERIFIED_DEFAULT_MODEL = "gpt-6.2-sol"

PROFILES = {
    "strategic": "high",
    "execution": None,
    "efficient": "low",
    "reviewer": "medium",
    "evolution": "high",
}

ENV_NAMES = {
    "PATH", "PATHEXT", "SYSTEMROOT", "WINDIR", "COMSPEC", "USERNAME",
    "USERPROFILE", "APPDATA", "LOCALAPPDATA", "TEMP", "TMP",
    "HOME", "CODEX_HOME", "LANG", "LC_ALL", "XDG_CONFIG_HOME", "XDG_DATA_HOME",
}


def binary():
    if os.name != "nt":
        return shutil.which("codex")
    native = shutil.which("codex.exe")
    shim = shutil.which("codex.cmd")
    architecture = {"AMD64": "x64", "ARM64": "arm64"}.get(platform.machine().upper())
    if native or not shim or not architecture:
        return native
    target = "x86_64" if architecture == "x64" else "aarch64"
    package = Path(shim).parent / "node_modules" / "@openai" / "codex"
    relative = Path("@openai") / f"codex-win32-{architecture}" / "vendor" / f"{target}-pc-windows-msvc" / "bin" / "codex.exe"
    for folder in (package / "node_modules", package.parent.parent):
        candidate = folder / relative
        if candidate.is_file():
            return str(candidate)
    return None


def environment():
    return {key: value for key, value in os.environ.items() if key.upper() in ENV_NAMES}


class Codex:
    name = "codex"

    def __init__(self, executable=None, *, model=None, effort=None, on_event=None):
        self.executable = executable if executable is not None else binary()
        self.model = model or os.environ.get("AETHEL_CODEX_MODEL", VERIFIED_DEFAULT_MODEL)
        self.effort = effort
        self.on_event = on_event
        if effort not in {None, "none", "minimal", "low", "medium", "high", "xhigh", "max", "ultra", "persistent"}:
            raise ValueError("Unsupported Codex reasoning effort")
        if not re.fullmatch(r"[a-z0-9][a-z0-9.-]{1,63}", self.model):
            raise ValueError("Invalid AETHEL_CODEX_MODEL identifier")

    def auth(self):
        if not self.executable:
            return "missing"
        try:
            result = subprocess.run([self.executable, "login", "status"], env=environment(),
                                    capture_output=True, timeout=8, check=False)
        except (OSError, subprocess.TimeoutExpired):
            return "unavailable"
        output = (result.stdout + result.stderr).lower()
        if result.returncode == 0 and b"logged in using chatgpt" in output:
            return "chatgpt"
        if b"not logged in" in output:
            return "logged_out"
        return "unsupported"

    def command(self, workspace, profile):
        command = [
            self.executable, "--ask-for-approval", "never", "exec",
            "--json", "--color", "never", "--ephemeral", "--ignore-user-config", "--model", self.model,
            "--sandbox", "read-only", "--cd", str(workspace), "--skip-git-repo-check",
            "-c", 'forced_login_method="chatgpt"', "-c", 'model_provider="openai"',
            "-c", "mcp_servers={}", "-c", "features.hooks=false",
            "-c", "features.apps=false", "-c", "features.plugins=false",
            "-c", "features.skill_mcp_dependency_install=false",
            "-c", "features.multi_agent=false", "-c", "features.multi_agent_v2=false",
        ]
        if os.name == "nt":
            command += ["-c", 'windows.sandbox="unelevated"']
        effort = self.effort if self.effort is not None else PROFILES[profile]
        if effort:
            command += ["-c", f'model_reasoning_effort="{effort}"']
        return command + ["-"]

    @staticmethod
    def stop(process):
        if os.name == "nt":
            taskkill = Path(os.environ.get("SystemRoot", "C:/Windows")) / "System32" / "taskkill.exe"
            try:
                subprocess.run([str(taskkill), "/PID", str(process.pid), "/T", "/F"],
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                               timeout=5, check=False)
            except (OSError, subprocess.TimeoutExpired):
                pass
            if process.poll() is None:
                process.kill()
        else:
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass

    def execute(self, workspace, profile, prompt, timeout, cancelled):
        report = {"provider": self.name, "profile": profile, "model": self.model, "sessions": 0,
                  "session_id": None, "events": {}, "items": {}, "usage": None,
                  "answer": None, "exit_code": None, "retry_count": 0, "tool_errors": 0}
        started = time.monotonic()
        auth = self.auth()
        if auth != "chatgpt":
            return dict(report, status="authentication_required", authentication=auth,
                        duration_seconds=round(time.monotonic() - started, 3))
        signals = set()
        def events(stream):
            for raw in iter(lambda: stream.readline(1024 * 1024), b""):
                try:
                    event = json.loads(raw)
                except (ValueError, UnicodeError):
                    continue
                if not isinstance(event, dict):
                    continue
                kind = event.get("type")
                if not isinstance(kind, str):
                    continue
                category = kind if kind in {
                    "thread.started", "turn.started", "turn.completed", "turn.failed", "error",
                    "item.started", "item.completed", "item.updated",
                } else "other"
                counts = report["events"]
                counts[category] = counts.get(category, 0) + 1
                if kind == "thread.started":
                    identifier = event.get("thread_id")
                    if isinstance(identifier, str) and len(identifier) <= 80:
                        report["session_id"] = redact(identifier)
                if kind == "turn.completed":
                    usage = event.get("usage")
                    if isinstance(usage, dict):
                        report["usage"] = {key: usage[key] for key in
                                           ("input_tokens", "cached_input_tokens", "output_tokens")
                                           if type(usage.get(key)) is int and usage[key] >= 0}
                if kind in ("error", "turn.failed"):
                    classify(raw)
                if self.on_event and kind in {"thread.started", "turn.started", "turn.completed", "turn.failed"}:
                    self.on_event({"type": "progress", "name": kind})
                item = event.get("item")
                if kind != "item.completed" or not isinstance(item, dict):
                    continue
                item_type = item.get("type")
                if item_type in ("command_execution", "file_change", "mcp_tool_call", "web_search"):
                    items = report["items"]
                    items[item_type] = items.get(item_type, 0) + 1
                    failure = (item.get("status") == "failed" or bool(item.get("error"))
                               or (type(item.get("exit_code")) is int and item["exit_code"] != 0))
                    report["tool_errors"] += int(failure)
                    if self.on_event:
                        self.on_event({"type": "tool", "name": item_type, "failed": failure})
                if item_type == "agent_message" and isinstance(item.get("text"), str):
                    report["answer"] = redact(item["text"][:16000])
                    if self.on_event:
                        self.on_event({"type": "message", "text": report["answer"]})

        def classify(raw):
            data = raw.lower()
            if any(x in data for x in (b"rate limit", b"usage limit", b"too many requests", b" 429")):
                signals.add("usage_limit")
            if any(x in data for x in (b"unauthorized", b"not logged in", b" 401")):
                signals.add("authentication_required")
            if b"sandbox" in data and any(x in data for x in (b"error", b"fail", b"denied")):
                signals.add("sandbox_error")
            if any(x in data for x in (b"error sending request", b"stream disconnected", b"network", b"connection")):
                signals.add("network_error")

        def stderr(stream):
            for raw in iter(lambda: stream.readline(65536), b""):
                classify(raw)

        status = "provider_error"
        with tempfile.TemporaryFile() as task:
            task.write(prompt.encode())
            task.seek(0)
            kwargs = {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if os.name == "nt" else {"start_new_session": True}
            if cancelled():
                return dict(report, status="cancelled", duration_seconds=round(time.monotonic() - started, 3))
            try:
                process = subprocess.Popen(self.command(workspace, profile), cwd=workspace,
                                           stdin=task, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                           env=environment(), **kwargs)
            except OSError:
                return dict(report, status="provider_unavailable", duration_seconds=round(time.monotonic() - started, 3))
            report["sessions"] = 1
            with process:
                readers = [threading.Thread(target=callback, args=(stream,), daemon=True)
                           for callback, stream in ((events, process.stdout), (stderr, process.stderr))]
                for reader in readers:
                    reader.start()
                try:
                    while process.poll() is None:
                        if cancelled():
                            status = "cancelled"
                            break
                        if time.monotonic() - started >= timeout:
                            status = "timeout"
                            break
                        time.sleep(0.15)
                except KeyboardInterrupt:
                    status = "cancelled"
                finally:
                    if process.poll() is None:
                        self.stop(process)
                    report["exit_code"] = process.wait(timeout=5)
                    for reader in readers:
                        reader.join(timeout=2)
            if status == "provider_error":
                if report["exit_code"] == 0 and report["answer"] and report["events"].get("turn.completed"):
                    status = "completed"
                else:
                    for failure in ("usage_limit", "authentication_required", "sandbox_error", "network_error"):
                        if failure in signals:
                            status = failure
                            break
        return dict(report, status=status, duration_seconds=round(time.monotonic() - started, 3))

