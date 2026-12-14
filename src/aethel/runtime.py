"""Run a task against bounded provider and context interfaces."""

import platform
import re
import shutil
import sqlite3
import sys
import time
import uuid
from pathlib import Path

from .codex import PROFILES, Codex
from .context import MAX_TASK, assemble, measure_breakdown
from .state import now, reject_secrets


def doctor():
    return {
        "platform": platform.platform(),
        "architecture": platform.machine(),
        "python": platform.python_version(),
        "sqlite": sqlite3.sqlite_version,
        "workspace_free_bytes": shutil.disk_usage(Path.cwd()).free,
        "commands": {tool: bool(shutil.which(tool)) for tool in
                     ("git", "node", "uv", "docker", "wsl", "bwrap", "hermit")},
        "codex_authentication": Codex().auth(),
    }


def task_outcome(result, required_tools=(), expected_answer=None):
    legacy = result.get("status", "provider_error")
    provider = result.get("provider_status", legacy)
    errors = result.get("tool_errors") or 0
    items = result.get("items") or {}
    confirmed = result.get("verified_tools") or {}
    missing = sorted(set(required_tools) - {name for name, count in confirmed.items() if count > 0})
    transport = result.get("transport_status", "completed" if legacy == "completed" else "unverified")
    tool_status = "failed" if errors else "verified" if confirmed else "unverified" if items else "not_observed"
    if legacy != "completed" or provider != "completed":
        acceptance, execution = "unverified", legacy
    elif errors:
        acceptance, execution = ("failed", "task_failed") if required_tools else ("unverified", "partial")
    elif missing:
        acceptance, execution = "unverified", "task_unverified"
    elif expected_answer is not None and (result.get("answer") or "").strip() != expected_answer.strip():
        acceptance, execution = "failed", "task_failed"
    else:
        has_criteria = bool(required_tools) or expected_answer is not None
        acceptance = "accepted" if has_criteria else "not_requested"
        execution = "accepted" if has_criteria else "completed_unverified"
    return {"transport_status": transport, "provider_status": provider, "tool_execution_status": tool_status,
            "task_acceptance_status": acceptance, "execution_outcome": execution,
            "missing_required_tools": missing}


def run(state, project, workspace, profile, task, timeout, adapter_id, routes,
        skills=(), memory=True, provider=None, *, category="general", template=None,
        aethel_session_id=None, handoff=None, quiet=False, on_run_started=None,
        native_continuation=False, pre_timings=None, required_tools=(), expected_answer=None):
    reject_secrets(task)
    t_run_start = time.monotonic()
    workspace = Path(workspace).resolve(strict=True)
    if not workspace.is_dir() or not 10 <= timeout <= 900:
        raise ValueError("Run requires a directory and a timeout of 10 to 900 seconds")
    task_prompt = f"{task}\n\nWorkflow guidance\n{template}" if template else task
    if not task.strip() or len(task_prompt) > MAX_TASK:
        raise ValueError(f"Task and workflow guidance must fit within {MAX_TASK} characters")
    run_id = uuid.uuid4().hex
    report = {
        "id": run_id, "project": project, "provider": "codex", "profile": profile,
        "aethel_session_id": aethel_session_id, "context_version": 2,
        "workspace": str(workspace), "adapter": adapter_id, "model": None, "context": [],
        "sandbox": "read-only", "timeout_seconds": timeout, "max_sessions": 1,
        "artifacts": [], "retry_count": 0, "objective": task,
        "category": category, "memory_enabled": memory, "reasoning_effort": PROFILES[profile],
        "explicit_skills": list(skills), "workflow_template": template,
        "native_continuation": bool(native_continuation),
    }
    timings = dict(pre_timings or {})
    submitted_at = timings.pop("submitted_at", None)
    if submitted_at is None:
        submitted_at = t_run_start
    timings.update(schema=2, submit_to_run_ms=round((t_run_start - submitted_at) * 1000, 2),
                   provider_dispatch_to_completion_ms=None, orchestration_overhead_ms=None,
                   first_visible_text_offset_ms=None, end_to_end_ui_ms=None)
    report["timings"] = timings
    with state.execution_slot():
        t_slot = time.monotonic()
        timings["slot_wait_ms"] = round((t_slot - t_run_start) * 1000, 2)
        state.start_run(run_id, project, report)
        if not quiet:
            print(f"Run {run_id}", file=sys.stderr, flush=True)
        if on_run_started:
            on_run_started(run_id)
        try:
            try:
                t_ctx0 = time.monotonic()
                prompt, report["context"] = assemble(
                    task_prompt, state, project, routes, skills, memory, handoff,
                    native_continuation=native_continuation,
                )
                timings["context_assembly_ms"] = round((time.monotonic() - t_ctx0) * 1000, 2)
                report["context_breakdown"] = measure_breakdown(
                    prompt, task_prompt, report["context"], workspace=workspace
                )
            except (OSError, sqlite3.Error) as error:
                report.update(status="context_error", context_failure=type(error).__name__, sessions=0)
                return report
            t_exec0 = time.monotonic()
            remaining_budget = (submitted_at + timeout) - t_exec0
            # The protected runners reject a request with fewer than ten whole seconds.
            minimum = 10 if aethel_session_id else 2
            if state.cancelled(run_id) or remaining_budget < minimum:
                status = "cancelled" if state.cancelled(run_id) else "timeout"
                err = "Task cancelled before provider dispatch" if status == "cancelled" else (
                    f"Less than {minimum}s left before provider dispatch. Increase the configured timeout.")
                result = {"status": status, "error": err, "sessions": 0, "provider_status": status, "transport_status": "failed"}
            else:
                effective_timeout = max(1, min(int(timeout), int(remaining_budget)))
                result = (provider or Codex()).execute(
                    workspace, profile, prompt, effective_timeout, lambda: state.cancelled(run_id))
            t_exec1 = time.monotonic()
            timings.update(result.get("timings") or {})
            timings["backend_wall_ms"] = round((t_exec1 - t_exec0) * 1000, 2)
            report.update(result)
            errors = {"usage_limit": "Provider quota or rate limit reached. Wait for the reset or switch provider.",
                      "timeout": "Turn timed out. Check the run timing before resubmitting.",
                      "cancelled": "Turn cancelled by user."}
            if result["status"] in errors:
                detail = result.get("error") or ""
                report["error"] = (errors[result["status"]] + " " + detail).strip()
            report.update(task_outcome(result, required_tools, expected_answer))
            if report["execution_outcome"] in {"task_failed", "task_unverified", "partial"}:
                report["status"] = report["execution_outcome"]
            report["timings"] = timings
            report["backend"] = report.get("backend", report.get("provider", "codex"))
            report["native_session_id"] = report.get("session_id")
            report["selected_skills"] = [item["skill"] for item in report["context"] if "skill" in item]
        except BaseException:
            report["status"] = "interrupted"
            raise
        finally:
            if "execution_outcome" not in report:
                report.update(task_outcome(report, required_tools, expected_answer))
            report["completed_at"] = now()
            host_ms = round((time.monotonic() - submitted_at) * 1000, 2)
            timings["submit_to_report_ms"] = host_ms
            native_ms = timings.get("native_cli_wall_ms", timings.get("native_turn_wall_ms"))
            backend_ms = timings.get("backend_wall_ms")
            if isinstance(native_ms, (int, float)) and backend_ms is not None and 0 <= native_ms <= backend_ms:
                # The native command interval is nested in the host wall interval.
                # A one-shot command interval includes its local startup.
                timings["orchestration_overhead_ms"] = round(host_ms - native_ms, 2)
            report["duration_seconds"] = host_ms / 1000
            state.finish_run(run_id, report["status"], report)
    return report


def project_id(value):
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]{0,79}", value):
        raise ValueError("Project must be a short identifier")
    return value

