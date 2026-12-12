"""Owner-private cache for expensive immutable artifact verification.

The cache never authorizes execution on its own. It only avoids re-reading large
files whose complete stat identity (device, inode, size, mtime, ctime, mode,
link count) is unchanged since the last full SHA-256 verification. Any mismatch
falls back to hashing, and any unsafe cache metadata is ignored.
"""

from __future__ import annotations

import hashlib
import json
import os
import stat
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LARGE_FILE_BYTES = 4 * 1024 * 1024


def cache_root() -> Path:
    if os.name == "nt":
        base = ROOT / ".aethel" / "cache" / "verified"
    else:
        base = Path.home() / ".cache" / "aethel" / "verified"
    base.mkdir(mode=0o700, parents=True, exist_ok=True)
    try:
        meta = base.lstat()
        if stat.S_ISDIR(meta.st_mode) and os.name != "nt":
            if (meta.st_mode & 0o077) != 0:
                os.chmod(base, 0o700)
    except OSError:
        pass
    return base


def file_identity(path: Path) -> list[int] | None:
    try:
        meta = Path(path).lstat()
    except OSError:
        return None
    if not stat.S_ISREG(meta.st_mode):
        return None
    return [meta.st_dev, meta.st_ino, meta.st_size, meta.st_mtime_ns, meta.st_ctime_ns,
            meta.st_mode, meta.st_nlink]


def _safe_read(path: Path) -> dict | None:
    try:
        if path.is_symlink() or path.parent.is_symlink():
            return None
        meta = path.lstat()
    except OSError:
        return None
    if not stat.S_ISREG(meta.st_mode):
        return None
    if os.name != "nt":
        if meta.st_uid != os.geteuid() or meta.st_nlink != 1 or (meta.st_mode & 0o077) != 0:
            return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def _safe_write(path: Path, payload: dict) -> None:
    tmp = None
    try:
        if path.parent.is_symlink():
            return
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent))
        if os.name != "nt":
            os.fchmod(fd, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(json.dumps(payload, ensure_ascii=True) + "\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, path)
        tmp = None
    except OSError:
        pass
    finally:
        if tmp:
            try:
                Path(tmp).unlink(missing_ok=True)
            except OSError:
                pass


def _entry_path(path: Path) -> Path:
    key = hashlib.sha256(str(path).encode("utf-8")).hexdigest()[:32]
    return cache_root() / f"{key}.json"


def hash_file(path: Path) -> str:
    """Return SHA-256, reusing a verified digest only for an unchanged large file."""
    path = Path(path)
    identity = file_identity(path)
    if identity is None:
        with path.open("rb") as source:
            return hashlib.file_digest(source, "sha256").hexdigest()
    if identity[2] < LARGE_FILE_BYTES:
        with path.open("rb") as source:
            return hashlib.file_digest(source, "sha256").hexdigest()
    entry_path = _entry_path(path)
    cached = _safe_read(entry_path)
    if (cached and cached.get("identity") == identity
            and isinstance(cached.get("sha256"), str) and len(cached["sha256"]) == 64):
        return cached["sha256"]
    with path.open("rb") as source:
        digest = hashlib.file_digest(source, "sha256").hexdigest()
    # Confirm the identity did not change while hashing.
    if file_identity(path) == identity:
        _safe_write(entry_path, {"identity": identity, "sha256": digest})
    return digest


def fingerprint_files(paths) -> str:
    digest = hashlib.sha256()
    for path in paths:
        digest.update(bytes.fromhex(hash_file(Path(path))))
    return digest.hexdigest()
