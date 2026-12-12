"""Metadata-only Codex model discovery over its documented app-server protocol."""

import json
import os
import queue
import shutil
import subprocess
import threading
import time
from pathlib import Path

from .codex import VERIFIED_DEFAULT_MODEL, environment
from .context import ROOT
from .credential_check import LINUX_CODEX

DEFAULT_CACHE = ROOT / ".aethel" / "cache" / "codex-models.json"
CACHE_TTL_SECONDS = 900


def wsl_command(args):
    if os.name != "nt":
        return list(args)
    wsl = shutil.which("wsl.exe")
    if not wsl:
        raise ValueError("Ubuntu-24.04 WSL is required for protected Codex")
    return [wsl, "-d", "Ubuntu-24.04", "--user", "aethel", "--cd", str(ROOT), "--exec", *args]


def _fallback(reason=None):
    data = {
        "source": "previously_verified_default",
        "cached": False,
        "models": [
            {
                "id": VERIFIED_DEFAULT_MODEL,
                "name": VERIFIED_DEFAULT_MODEL,
                "description": "Previously live-verified Codex default model.",
                "availability": "prior_live_verification",
                "live_verified": True,
                "verified_efforts": ["medium"],
                "account_available": False,
                "efforts": ["medium"],
                "default_effort": "medium",
                "is_default": False,
                "modalities": ["text"],
            }
        ],
    }
    if reason:
        data["fallback_reason"] = reason
    return data


def _read_cache(cache_path):
    try:
        payload = json.loads(Path(cache_path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if (
        isinstance(payload, dict)
        and payload.get("source") == "wsl_codex_app_server"
        and isinstance(payload.get("models"), list)
        and payload["models"]
        and isinstance(payload.get("discovered_at"), (int, float))
        and (time.time() - payload["discovered_at"]) < CACHE_TTL_SECONDS
    ):
        return dict(payload, cached=True)
    return None


def _write_cache(cache_path, payload):
    if not cache_path:
        return
    try:
        target = Path(cache_path)
        target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        target.write_text(json.dumps(payload, ensure_ascii=True, indent=2) + "\n", encoding="utf-8")
    except OSError:
        pass


def codex_models(*, refresh=False, timeout=38, cache_path=DEFAULT_CACHE, use_cache=False):
    if not (ROOT / LINUX_CODEX).is_file():
        return _fallback("linux_codex_missing")
    if use_cache and not refresh and cache_path is not None:
        cached = _read_cache(cache_path)
        if cached is not None:
            return cached
    try:
        cmd = wsl_command(["./" + LINUX_CODEX, "app-server", "--stdio", "-c", "analytics.enabled=false",
                           "--disable", "hooks", "--disable", "plugins", "--disable", "apps"])
        child = subprocess.Popen(cmd, cwd=ROOT, env=environment(), stdin=subprocess.PIPE,
                                 stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    except (OSError, ValueError) as exc:
        return _fallback(type(exc).__name__)
    received = queue.Queue()

    def read():
        for line in child.stdout:
            try:
                row = json.loads(line)
            except (ValueError, UnicodeError):
                continue
            if isinstance(row, dict) and row.get("id") in (1, 2):
                received.put(row)
        received.put({})

    def send(row):
        child.stdin.write((json.dumps(row) + "\n").encode())
        child.stdin.flush()

    deadline = time.monotonic() + timeout
    try:
        threading.Thread(target=read, daemon=True).start()
        send({"id": 1, "method": "initialize", "params": {"clientInfo": {
            "name": "aethel", "title": "Aethel", "version": "0.1.0"}}})
        init_row = received.get(timeout=max(0.1, deadline - time.monotonic()))
        if "result" not in init_row:
            return _fallback("initialize_failed")
        send({"method": "initialized"})
        send({"id": 2, "method": "model/list", "params": {"includeHidden": False}})
        response = received.get(timeout=max(0.1, deadline - time.monotonic()))
        models = []
        for item in response.get("result", {}).get("data", []):
            identifier = item.get("model") or item.get("id")
            if not isinstance(identifier, str):
                continue
            efforts = [
                effort["reasoningEffort"]
                for effort in item.get("supportedReasoningEfforts", [])
                if isinstance(effort, dict) and isinstance(effort.get("reasoningEffort"), str)
            ]
            live_verified = identifier == VERIFIED_DEFAULT_MODEL
            models.append({
                "id": identifier,
                "name": item.get("displayName") or identifier,
                "description": item.get("description") or "",
                "efforts": efforts,
                "default_effort": item.get("defaultReasoningEffort"),
                "is_default": bool(item.get("isDefault")),
                "modalities": item.get("inputModalities") or ["text"],
                "availability": "prior_live_verification" if live_verified else "account_available",
                "live_verified": live_verified,
                "verified_efforts": ["medium"] if live_verified else [],
                "account_available": True,
                "access_programs": item.get("availableAccessPrograms") or {},
            })
        if not models:
            return _fallback("empty_model_list")
        result = {
            "source": "wsl_codex_app_server",
            "cached": False,
            "discovered_at": time.time(),
            "models": models,
        }
        if use_cache and cache_path is not None:
            _write_cache(cache_path, result)
        return result
    except (OSError, ValueError, queue.Empty) as exc:
        return _fallback("timeout" if isinstance(exc, queue.Empty) else type(exc).__name__)
    finally:
        try:
            child.stdin.close()
            child.wait(timeout=2)
        except (OSError, subprocess.TimeoutExpired):
            child.kill()
            child.wait(timeout=2)
        child.stdout.close()
