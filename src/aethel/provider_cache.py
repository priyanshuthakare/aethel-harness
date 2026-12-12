"""Thread-safe, non-secret metadata cache and single-flight refresh for providers.

Cached entries speed up interactive UI pickers and chrome rendering without ever
acting as sole proof of execution authorization or credential validity.
"""

from __future__ import annotations

import json
import os
import stat
import tempfile
import threading
import time
from concurrent.futures import Future
from pathlib import Path
from typing import Any, Callable

from .context import ROOT

CACHE_DIR = ROOT / ".aethel" / "cache"
MODEL_CACHE_TTL_SECONDS = 900
STATUS_CACHE_TTL_SECONDS = 120

_LOCK = threading.Lock()
_MEMORY_STATUS: dict[str, dict[str, Any]] = {}
_MEMORY_MODELS: dict[tuple[str, tuple[str, ...]], dict[str, Any]] = {}
_IN_FLIGHT: dict[str, Future[Any]] = {}
_MODEL_GENERATIONS: dict[str, int] = {}


def status_cache_path(cache_dir: Path = CACHE_DIR) -> Path:
    return cache_dir / "providers-status.json"


def model_cache_path(backend: str, cache_dir: Path = CACHE_DIR) -> Path:
    return cache_dir / f"{backend}-models.json"


def _safe_regular_file(path: Path) -> bool:
    try:
        if path.is_symlink() or path.parent.is_symlink():
            return False
        meta = path.lstat()
    except OSError:
        return False
    if not stat.S_ISREG(meta.st_mode):
        return False
    if os.name != "nt":
        if meta.st_uid != os.geteuid() or meta.st_nlink != 1 or (meta.st_mode & 0o077) != 0:
            return False
    return True


def _read_json(path: Path) -> dict[str, Any] | None:
    if not _safe_regular_file(path):
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else None
    except (OSError, ValueError):
        return None


def _write_json(path: Path, payload: dict[str, Any]) -> None:
    tmp_name = None
    try:
        if path.parent.is_symlink():
            return
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        if os.name != "nt":
            os.chmod(path.parent, 0o700)
        if path.is_symlink():
            path.unlink(missing_ok=True)
        fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent))
        if os.name != "nt":
            os.fchmod(fd, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(json.dumps(payload, ensure_ascii=True, indent=2) + "\n")
            handle.flush()
        os.replace(tmp_name, path)
        tmp_name = None
    except OSError:
        pass
    finally:
        if tmp_name:
            try:
                Path(tmp_name).unlink(missing_ok=True)
            except OSError:
                pass


def get_cached_status(backend: str, *, ttl: float = STATUS_CACHE_TTL_SECONDS,
                      cache_dir: Path = CACHE_DIR) -> dict[str, Any] | None:
    now = time.time()
    with _LOCK:
        entry = _MEMORY_STATUS.get(backend)
        if entry and (now - float(entry.get("checked_at", 0))) < ttl:
            return dict(entry, cached=True)
    disk = _read_json(status_cache_path(cache_dir))
    if disk and isinstance(disk.get(backend), dict):
        entry = disk[backend]
        if (now - float(entry.get("checked_at", 0))) < ttl:
            with _LOCK:
                _MEMORY_STATUS[backend] = dict(entry)
            return dict(entry, cached=True)
    return None


def peek_status(backend: str, *, cache_dir: Path = CACHE_DIR) -> dict[str, Any] | None:
    """Return any previously known non-secret status immediately (even if stale)."""
    with _LOCK:
        entry = _MEMORY_STATUS.get(backend)
        if entry:
            stale = (time.time() - float(entry.get("checked_at", 0))) >= STATUS_CACHE_TTL_SECONDS
            return dict(entry, cached=True, stale=stale)
    disk = _read_json(status_cache_path(cache_dir))
    if disk and isinstance(disk.get(backend), dict):
        entry = disk[backend]
        with _LOCK:
            _MEMORY_STATUS[backend] = dict(entry)
        stale = (time.time() - float(entry.get("checked_at", 0))) >= STATUS_CACHE_TTL_SECONDS
        return dict(entry, cached=True, stale=stale)
    return None


def put_cached_status(backend: str, payload: dict[str, Any], *, cache_dir: Path = CACHE_DIR) -> dict[str, Any]:
    sanitized = {
        key: value for key, value in payload.items()
        if key not in ("cached", "stale")
    }
    sanitized["checked_at"] = time.time()
    with _LOCK:
        _MEMORY_STATUS[backend] = sanitized
        path = status_cache_path(cache_dir)
        disk = _read_json(path) or {}
        disk[backend] = sanitized
        _write_json(path, disk)
    return dict(sanitized)


def get_cached_models(backend: str, allowed_oc: tuple[str, ...] = (), *,
                      ttl: float = MODEL_CACHE_TTL_SECONDS,
                      cache_dir: Path = CACHE_DIR) -> dict[str, Any] | None:
    now = time.time()
    key = (backend, tuple(sorted(allowed_oc)))

    def fresh(payload):
        seen = payload.get("discovered_at")
        return type(seen) in (float, int) and 0 <= now - seen < ttl

    with _LOCK:
        entry = _MEMORY_MODELS.get(key)
        if entry and entry.get("models") and fresh(entry):
            return dict(entry, cached=True)
        disk = _read_json(model_cache_path(backend, cache_dir))
        if (
            disk
            and isinstance(disk.get("models"), list)
            and disk["models"]
            and fresh(disk)
            and (disk.get("allowed_opencode_providers") or []) == list(key[1])
        ):
            _MEMORY_MODELS[key] = dict(disk)
            return dict(disk, cached=True)
    return None


def model_generation(backend: str) -> int:
    with _LOCK:
        return _MODEL_GENERATIONS.get(backend, 0)


def put_cached_models(backend: str, payload: dict[str, Any], allowed_oc: tuple[str, ...] = (), *,
                      cache_dir: Path = CACHE_DIR, generation: int | None = None) -> dict[str, Any]:
    if not payload.get("models"):
        return payload
    stored = dict(payload)
    stored.setdefault("discovered_at", time.time())
    stored["cached"] = False
    if backend == "opencode":
        stored["allowed_opencode_providers"] = sorted(allowed_oc)
    key = (backend, tuple(sorted(allowed_oc)))
    with _LOCK:
        if generation is not None and generation != _MODEL_GENERATIONS.get(backend, 0):
            return payload
        _MEMORY_MODELS[key] = stored
        _write_json(model_cache_path(backend, cache_dir), stored)
    return payload


def invalidate(backend: str | None = None, *, cache_dir: Path = CACHE_DIR) -> None:
    """Drop in-memory and disk cache entries cleanly after auth or config changes."""
    with _LOCK:
        targets = [backend] if backend else list({"codex", "antigravity", "opencode"} | set(_MEMORY_STATUS))
        for name in targets:
            _MODEL_GENERATIONS[name] = _MODEL_GENERATIONS.get(name, 0) + 1
            _MEMORY_STATUS.pop(name, None)
            for k in [k for k in _MEMORY_MODELS if k[0] == name]:
                _MEMORY_MODELS.pop(k, None)
            if name:
                try:
                    model_cache_path(name, cache_dir).unlink(missing_ok=True)
                except OSError:
                    pass
        path = status_cache_path(cache_dir)
        if backend is None:
            try:
                path.unlink(missing_ok=True)
            except OSError:
                pass
        elif path.is_file():
            disk = _read_json(path) or {}
            if backend in disk:
                disk.pop(backend, None)
                _write_json(path, disk)


def single_flight(key: str, loader: Callable[[], Any]) -> Any:
    """Deduplicate concurrent discovery/status requests for the same key."""
    with _LOCK:
        fut = _IN_FLIGHT.get(key)
        if fut is None:
            fut = Future()
            _IN_FLIGHT[key] = fut
            owner = True
        else:
            owner = False
    if not owner:
        return fut.result()
    try:
        result = loader()
        fut.set_result(result)
        return result
    except BaseException as exc:
        fut.set_exception(exc)
        raise
    finally:
        with _LOCK:
            if _IN_FLIGHT.get(key) is fut:
                _IN_FLIGHT.pop(key, None)


def is_in_flight(key: str) -> bool:
    with _LOCK:
        return key in _IN_FLIGHT
