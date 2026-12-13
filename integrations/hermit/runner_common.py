"""Shared bounded sandbox, staging, and supervision helpers for WSL backend runners."""

import fcntl
import hashlib
import inspect
import json
import os
import shutil
import signal
import socket
import stat
import subprocess
import tempfile
import threading
import time
from pathlib import Path

from credential_probe import CHECK
from guard_check import ROOT, install_probe_runtime
from guarded_codex import deny_unlisted_egress
from src.aethel.agent_events import classification, terminal_text
from src.aethel.credential_check import LINUX_CODEX

TEXT_EXTENSIONS = {".py", ".js", ".ts", ".tsx", ".jsx", ".md", ".txt", ".toml", ".yaml", ".yml",
                   ".rs", ".go", ".java", ".kt", ".cs", ".css", ".html", ".sql", ".sh", ".json", ".xml"}
SKIP_DIRS = {"node_modules", "vendor", "upstream", "build", "dist", "target", "__pycache__", "benchmarks", "private"}
MAX_FILES = 1200
MAX_BYTES = 16 * 1024 * 1024


def _safe_private_cache_base(uid: int) -> Path | None:
    """Return an owner-private, non-symlink cache directory under HOME, or None."""
    try:
        home = Path.home().resolve(strict=True)
    except OSError:
        return None
    cache_top = home / ".cache"
    aethel_cache = cache_top / "aethel"
    rt_base = aethel_cache / "runtime"
    for directory, mode in ((cache_top, None), (aethel_cache, 0o700), (rt_base, 0o700)):
        if directory.is_symlink():
            return None
        if not directory.exists():
            directory.mkdir(mode=mode or 0o700)
        meta = directory.lstat()
        if not stat.S_ISDIR(meta.st_mode) or meta.st_uid != uid:
            return None
        if mode is not None and (meta.st_mode & 0o077) != 0:
            os.chmod(directory, mode)
    return rt_base


def binary_identity(meta) -> list[int]:
    """Return stat metadata pinning an executable file without trusting symlinks or hardlinks."""
    if not stat.S_ISREG(meta.st_mode) or meta.st_nlink != 1:
        raise ValueError("Executable must be a regular file with one link")
    return [meta.st_dev, meta.st_ino, meta.st_size, meta.st_mtime_ns, meta.st_ctime_ns, meta.st_mode]


def _verified_executable(path: Path, expected_digest: str) -> bool:
    try:
        with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as binary:
            meta = os.fstat(binary.fileno())
            if (not stat.S_ISREG(meta.st_mode) or meta.st_uid != os.geteuid()
                    or meta.st_nlink != 1 or stat.S_IMODE(meta.st_mode) != 0o500):
                return False
            return hashlib.file_digest(binary, "sha256").hexdigest() == expected_digest
    except OSError:
        return False


def _verified_cached_executable(path: Path, expected_digest: str) -> bool:
    """Reuse a full hash only when the staged file's complete stat identity is unchanged."""
    from src.aethel.verified_cache import _safe_read, _safe_write, file_identity

    identity = file_identity(path)
    if identity is None or identity[2] < 1 or stat.S_IMODE(identity[5]) != 0o500 or identity[6] != 1:
        return False
    marker = Path(str(path) + ".verified.json")
    cached = _safe_read(marker)
    if cached and cached.get("identity") == identity and cached.get("sha256") == expected_digest:
        return True
    if not _verified_executable(path, expected_digest):
        return False
    _safe_write(marker, {"identity": file_identity(path), "sha256": expected_digest})
    return True


def _write_executable_marker(path: Path, digest: str) -> None:
    from src.aethel.verified_cache import _safe_write, file_identity

    identity = file_identity(path)
    if identity is not None:
        _safe_write(Path(str(path) + ".verified.json"), {"identity": identity, "sha256": digest})


def stage_verified_executable(source, fallback, *, name: str, proof=None, expected_sha256: str | None = None,
                              cache_dir=None, verify_bytes=False):
    """Stage a pinned executable into a read-only private cache after verifying digest and proof."""
    source = Path(source)
    fallback = Path(fallback)
    resolved_cache = cache_dir if cache_dir is not None else _safe_private_cache_base(os.geteuid())
    cache = Path(resolved_cache) if resolved_cache is not None else fallback
    verify = _verified_executable if verify_bytes else _verified_cached_executable
    with os.fdopen(os.open(source, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as binary:
        identity = binary_identity(os.fstat(binary.fileno()))
        if proof is not None:
            digest = proof.get("sha256", "")
            if (proof.get("source_identity") != identity or len(digest) != 64
                    or any(char not in "0123456789abcdef" for char in digest)
                    or (expected_sha256 and digest != expected_sha256)):
                raise ValueError(f"{name} executable changed since the isolation probe")
            cached = cache / f"{name}-{digest}"
            if verify(cached, digest):
                return cached, proof, "verified_hit"
        elif verify_bytes and expected_sha256:
            cached = cache / f"{name}-{expected_sha256}"
            if verify(cached, expected_sha256):
                return cached, {"source_identity": identity, "sha256": expected_sha256}, "verified_hit"
        with tempfile.NamedTemporaryFile(dir=cache, prefix=f".{name}-", delete=False) as staged:
            staged_path = Path(staged.name)
            try:
                copied_digest = hashlib.sha256()
                while chunk := binary.read(1024 * 1024):
                    copied_digest.update(chunk)
                    staged.write(chunk)
                if binary_identity(os.fstat(binary.fileno())) != identity:
                    raise ValueError(f"{name} executable changed during staging")
                digest = copied_digest.hexdigest()
                if expected_sha256 and digest != expected_sha256:
                    raise ValueError(f"{name} executable SHA-256 does not match pinned binary")
                if proof is not None and digest != proof["sha256"]:
                    raise ValueError(f"{name} executable digest differs from the isolation probe")
                staged.flush()
                os.fchmod(staged.fileno(), 0o500)
                cached = cache / f"{name}-{digest}"
                os.replace(staged_path, cached)
                if proof is not None or expected_sha256:
                    _write_executable_marker(cached, digest)
            finally:
                staged_path.unlink(missing_ok=True)
    return cached, {"source_identity": identity, "sha256": digest}, "staged"


def stage_codex_release(root, digests, check_deadline):
    """Copy the verified private cache into a release that can be mounted read-only."""
    started = time.monotonic()
    release = root / "release"
    (release / "bin").mkdir(parents=True)
    (release / "codex-resources").mkdir()
    source_stage_ms = 0.0
    hits = 0
    upstream = (ROOT / LINUX_CODEX).parent.parent
    for relative in ("bin/codex", "bin/codex-code-mode-host", "codex-resources/bwrap"):
        check_deadline()
        source = upstream / relative
        target = release / relative
        expected = digests[source]
        stage_started = time.monotonic()
        cached, _, status = stage_verified_executable(
            source, root, name=f"codex-{target.name}", expected_sha256=expected, verify_bytes=True,
        )
        if status == "verified_hit":
            hits += 1
        else:
            source_stage_ms += (time.monotonic() - stage_started) * 1000
        shutil.copyfile(cached, target)
        with target.open("rb") as handle:
            if hashlib.file_digest(handle, "sha256").hexdigest() != expected:
                raise ValueError(f"Staged {target.name} SHA-256 differs from the isolation proof")
        target.chmod(0o500)
    check_deadline()
    return release, {
        "executable_staging_ms": round((time.monotonic() - started) * 1000, 2),
        "binary_source_stage_ms": round(source_stage_ms, 2),
        "binary_cache_hits": hits,
    }


def _build_runtime_manifest(cache_root: Path, uid: int) -> dict[str, str]:
    manifest: dict[str, str] = {}
    for top in (cache_root, cache_root / "opt", cache_root / "opt" / "hermit", cache_root / "opt" / "hermit" / "hermit"):
        if top.is_symlink() or not top.is_dir():
            raise ValueError("Invalid runtime directory layout")
        tmeta = top.lstat()
        if tmeta.st_uid != uid:
            raise ValueError("Untrusted runtime directory ownership")
    hermit_root = cache_root / "opt" / "hermit" / "hermit"
    for directory, dirs, files in os.walk(hermit_root, followlinks=False):
        cur = Path(directory)
        if cur.is_symlink():
            raise ValueError("Unexpected symlink in runtime cache")
        for name in dirs:
            if (cur / name).is_symlink():
                raise ValueError("Unexpected symlink directory in runtime cache")
        for name in sorted(files):
            fp = cur / name
            if fp.is_symlink():
                raise ValueError("Unexpected symlink file in runtime cache")
            meta = fp.lstat()
            if not stat.S_ISREG(meta.st_mode) or meta.st_uid != uid or meta.st_nlink != 1:
                raise ValueError("Invalid regular file metadata in runtime cache")
            if fp.suffix == ".py":
                rel = fp.relative_to(cache_root).as_posix()
                with fp.open("rb") as src:
                    manifest[rel] = hashlib.file_digest(src, "sha256").hexdigest()
    if not manifest:
        raise ValueError("Empty runtime manifest")
    return manifest


def _runtime_stats(cache_root: Path, uid: int) -> dict[str, list[int]]:
    """Return full stat identities for every runtime file without reading contents."""
    stats: dict[str, list[int]] = {}
    hermit_root = cache_root / "opt" / "hermit" / "hermit"
    for directory, dirs, files in os.walk(hermit_root, followlinks=False):
        cur = Path(directory)
        if cur.is_symlink():
            raise ValueError("Unexpected symlink in runtime cache")
        for name in dirs:
            if (cur / name).is_symlink():
                raise ValueError("Unexpected symlink directory in runtime cache")
        for name in sorted(files):
            fp = cur / name
            if fp.is_symlink():
                raise ValueError("Unexpected symlink file in runtime cache")
            meta = fp.lstat()
            if not stat.S_ISREG(meta.st_mode) or meta.st_uid != uid or meta.st_nlink != 1:
                raise ValueError("Invalid regular file metadata in runtime cache")
            stats[fp.relative_to(cache_root).as_posix()] = [
                meta.st_size, meta.st_mtime_ns, meta.st_ctime_ns, meta.st_ino, meta.st_mode,
            ]
    if not stats:
        raise ValueError("Empty runtime stat manifest")
    return stats


def _verified_cached_paths(cache_root: Path, uid: int, stat_sig: str):
    if cache_root.is_symlink() or not cache_root.is_dir():
        return None
    meta = cache_root.lstat()
    if not stat.S_ISDIR(meta.st_mode) or meta.st_uid != uid or (meta.st_mode & 0o077) != 0:
        return None
    marker = cache_root / ".ready"
    if marker.is_symlink():
        return None
    try:
        fd = os.open(marker, os.O_RDONLY | os.O_NOFOLLOW)
    except OSError:
        return None
    try:
        mstat = os.fstat(fd)
        if not stat.S_ISREG(mstat.st_mode) or mstat.st_uid != uid or mstat.st_nlink != 1 or (mstat.st_mode & 0o077) != 0:
            return None
        with os.fdopen(fd, "r", encoding="ascii") as handle:
            fd = -1
            data = json.loads(handle.read())
    except (OSError, ValueError):
        if fd >= 0:
            os.close(fd)
        return None
    if not isinstance(data, dict) or data.get("stat") != stat_sig or not data.get("archive_sha256"):
        return None
    manifest = data.get("manifest")
    if not isinstance(manifest, dict) or not manifest:
        return None
    stats = data.get("stats")
    if isinstance(stats, dict) and stats:
        try:
            if _runtime_stats(cache_root, uid) == stats:
                return [cache_root / "opt" / "hermit", cache_root / "usr/local/lib/python3.12/site-packages"]
        except (OSError, ValueError):
            return None
    try:
        actual = _build_runtime_manifest(cache_root, uid)
    except (OSError, ValueError):
        return None
    if actual != manifest:
        return None
    # Upgrade older markers after a successful full verification.
    try:
        from src.aethel.verified_cache import _safe_write
        _safe_write(marker, {**data, "stats": _runtime_stats(cache_root, uid)})
    except (OSError, ValueError):
        pass
    return [cache_root / "opt" / "hermit", cache_root / "usr/local/lib/python3.12/site-packages"]


def _force_rmtree(path: Path) -> None:
    if path.is_symlink():
        path.unlink(missing_ok=True)
        return
    if not path.exists():
        return
    for directory, dirs, files in os.walk(path, topdown=True, followlinks=False):
        try:
            os.chmod(directory, 0o700)
        except OSError:
            pass
    shutil.rmtree(path, ignore_errors=True)


def cached_runtime(archive: Path, fallback_dest: Path, metrics=None):
    """Extract NATIVE_RUNTIME once per archive stat+SHA-256 into an owner-private, integrity-verified cache."""
    archive_raw = Path(archive)
    if archive_raw.is_symlink():
        raise ValueError("Runtime archive path must not be a symlink")
    archive = archive_raw.resolve(strict=True)
    meta = archive.lstat()
    if not stat.S_ISREG(meta.st_mode):
        raise ValueError("Runtime archive must be a regular file")
    stat_sig = f"{meta.st_size}:{meta.st_mtime_ns}"
    key = hashlib.sha256(f"{archive}:{stat_sig}".encode()).hexdigest()[:16]
    uid = os.geteuid()
    base_dir = _safe_private_cache_base(uid)
    if base_dir is None:
        if metrics is not None:
            metrics["runtime_cache_status"] = "private_cache_unavailable"
        return install_probe_runtime(archive, fallback_dest)

    cache_root = base_dir / f"rt-{key}"
    lock_path = base_dir / f"rt-{key}.lock"
    lock_fd = None
    try:
        if lock_path.is_symlink():
            lock_path.unlink(missing_ok=True)
        lock_fd = os.open(lock_path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
        lstat = os.fstat(lock_fd)
        if not stat.S_ISREG(lstat.st_mode) or lstat.st_uid != uid or lstat.st_nlink != 1:
            raise OSError("Unsafe lock file metadata")
        fcntl.flock(lock_fd, fcntl.LOCK_EX)
        try:
            verify_started = time.monotonic()
            cached = _verified_cached_paths(cache_root, uid, stat_sig)
            if metrics is not None:
                metrics["runtime_verify_ms"] = round((time.monotonic() - verify_started) * 1000, 2)
                metrics["runtime_cache_status"] = "verified_hit" if cached is not None else "rebuild"
            if cached is not None:
                return cached
            with archive.open("rb") as src:
                archive_digest = hashlib.file_digest(src, "sha256").hexdigest()[:24]
            _force_rmtree(cache_root)
            stage_dir = Path(tempfile.mkdtemp(prefix=f".stage-{key[:8]}-", dir=str(base_dir)))
            try:
                os.chmod(stage_dir, 0o700)
                install_probe_runtime(archive, stage_dir)
                manifest = _build_runtime_manifest(stage_dir, uid)
                marker = stage_dir / ".ready"
                mfd = os.open(marker, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
                with os.fdopen(mfd, "w", encoding="ascii") as out:
                    out.write(json.dumps({"stat": stat_sig, "archive_sha256": archive_digest, "manifest": manifest}))
                for directory, _dirs, files in os.walk(stage_dir, followlinks=False):
                    for name in files:
                        fp = Path(directory) / name
                        if not fp.is_symlink():
                            cur_mode = fp.lstat().st_mode
                            os.chmod(fp, 0o500 if (cur_mode & stat.S_IXUSR) else 0o400)
                stage_dir.rename(cache_root)
            except Exception:
                _force_rmtree(stage_dir)
                raise
            return [cache_root / "opt" / "hermit", cache_root / "usr/local/lib/python3.12/site-packages"]
        finally:
            fcntl.flock(lock_fd, fcntl.LOCK_UN)
    except (OSError, ValueError):
        if metrics is not None:
            metrics["runtime_cache_status"] = "private_cache_fallback"
        return install_probe_runtime(archive, fallback_dest)
    finally:
        if lock_fd is not None:
            try:
                os.close(lock_fd)
            except OSError:
                pass


def emit(row):
    print(json.dumps(row, ensure_ascii=True), flush=True)


def workspace_source(source):
    source = Path(source).resolve(strict=True)
    homes = {Path.home().resolve(), Path("/root"), Path("/home"), Path("/mnt"), Path("/mnt/c/Users")}
    mount = source.parts[1] == "mnt" if len(source.parts) > 1 else False
    reserved = (ROOT / "benchmarks", ROOT / ".aethel", ROOT / "upstream")
    windows_homes = mount and len(source.parts) <= 5 and "users" in [part.lower() for part in source.parts[3:4]]
    if (not source.is_dir() or source in homes or windows_homes or len(source.parts) <= (3 if mount else 2)
            or any(part.startswith(".") or part in SKIP_DIRS for part in source.parts[1:])
            or any(source.is_relative_to(path) for path in reserved)):
        raise ValueError("Choose a concrete project directory instead of a broad filesystem root")
    return source


def copy_workspace(source, target, stop, *, digest=None):
    source = workspace_source(source)
    total = count = 0
    for directory, dirs, names in os.walk(source, followlinks=False):
        root = Path(directory)
        dirs[:] = sorted(name for name in dirs if not name.startswith(".") and name not in SKIP_DIRS
                         and not (root / name).is_symlink())
        for name in sorted(names):
            path = root / name
            if (path.suffix.lower() not in TEXT_EXTENSIONS or name.startswith(".")
                    or any(marker in name.lower() for marker in ("secret", "credential", "auth.json", "token"))):
                continue
            if stop():
                raise TimeoutError("Workspace staging interrupted")
            try:
                with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as file:
                    meta = os.fstat(file.fileno())
                    if not stat.S_ISREG(meta.st_mode) or meta.st_nlink != 1 or meta.st_size > 262144:
                        continue
                    data = file.read(262145)
            except OSError:
                continue
            if len(data) > 262144 or b"\0" in data:
                continue
            total += len(data)
            count += 1
            if total > MAX_BYTES or count > MAX_FILES:
                raise ValueError("Choose a smaller source directory for the protected read-only workspace")
            relative = path.relative_to(source)
            if digest is not None:
                name = os.fsencode(relative)
                digest.update(len(name).to_bytes(4, "big"))
                digest.update(name)
                digest.update(meta.st_mode.to_bytes(4, "big"))
                digest.update(hashlib.sha256(data).digest())
            if target is not None:
                result = target / relative
                result.parent.mkdir(parents=True, exist_ok=True)
                result.write_bytes(data)
    return count


def workspace_signature(source, stop):
    digest = hashlib.sha256()
    copy_workspace(source, None, stop, digest=digest)
    return digest.hexdigest()


def receipt(run_id, subdir="ordinary-turns"):
    home = Path.home().resolve()
    path = (home / ".local/state/aethel" / subdir).resolve()
    if not path.is_relative_to(home):
        raise ValueError("The protected ledger must be inside the Linux account's home")
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    info = path.stat()
    if info.st_uid != os.getuid() or info.st_mode & 0o077:
        raise ValueError("The protected ledger storage must be private")
    result = path / run_id
    result.mkdir(mode=0o700)
    return result


def stage_bwrap(release_dir):
    bwrap_src = (ROOT / LINUX_CODEX).resolve().parent.parent / "codex-resources/bwrap"
    res = release_dir / "bin"
    res.mkdir(parents=True, exist_ok=True)
    if bwrap_src.is_file():
        target = res / "bwrap"
        shutil.copyfile(bwrap_src, target)
        target.chmod(0o500)
    return res


def run_outer_probe(root, allowed_hosts, fingerprint_value, outer_env, *, binary_check=None, binary_file_only=False):
    from hermit.sandbox import AllowlistProxy, Sandbox

    work, cli_home, host_auth, private = root / "work", root / "cli-home", root / "host-auth", root / "private"
    for directory in (work, cli_home, host_auth, private):
        directory.mkdir(mode=0o700, exist_ok=True)
    (work / "input.txt").write_text("fixture input", encoding="utf-8")
    (host_auth / "auth.json").write_text("dummy host credential", encoding="utf-8")
    (private / "answer.json").write_text("dummy held-out answer", encoding="utf-8")

    with socket.create_server(("127.0.0.1", 0)) as listener:
        cmd = [
            "/usr/bin/python3", "-c", CHECK, str(listener.getsockname()[1]),
            f"credential={host_auth / 'auth.json'}", f"benchmark={private / 'answer.json'}",
        ]
        box = Sandbox(network="no-network", enforce="required", env_allow=[], framework=False,
                      probe_absent=[host_auth, private, ROOT / ".aethel", ROOT / "benchmarks"])
        try:
            args, env = box.wrap(cmd, readable=[work], writable=[], env=outer_env, home=cli_home, chdir=work)
            result = subprocess.run(args, env=env, stdin=subprocess.DEVNULL, capture_output=True, timeout=25, check=False)
        finally:
            box.close()
    if result.returncode:
        return {"status": "sandbox_probe_failed", "exit_code": result.returncode,
                "diagnostic": terminal_text(result.stderr.decode(errors="replace")[-400:])}
    report = json.loads(result.stdout)
    verified = (report["workspace_read"] and not report["workspace_write"]
                and report["host_loopback_denied"] and all(report["protected"].values()))
    if binary_check is not None:
        bin_path, bin_args = binary_check
        box = Sandbox(network="no-network", enforce="required", env_allow=[], framework=False,
                      probe_absent=[ROOT / ".aethel", ROOT / "benchmarks"])
        try:
            binary_mount = bin_path if binary_file_only else Path(bin_path).parent.parent
            args, env = box.wrap([str(bin_path), *bin_args], readable=[work, binary_mount],
                                 writable=[cli_home], env=outer_env, home=cli_home, chdir=work)
            bin_res = subprocess.run(args, env=env, stdin=subprocess.DEVNULL, capture_output=True, timeout=20, check=False)
        finally:
            box.close()
        report["binary_in_sandbox"] = {
            "ok": bin_res.returncode == 0,
            "output": terminal_text((bin_res.stdout or bin_res.stderr).decode(errors="replace").strip()[:120]),
        }
        verified = verified and bin_res.returncode == 0
    proxy = AllowlistProxy(list(allowed_hosts))
    box = Sandbox(network="allowlist", allow=list(allowed_hosts), proxy_url=proxy.url, enforce="required",
                  env_allow=[], framework=False, probe_absent=[ROOT / ".aethel", ROOT / "benchmarks"])
    try:
        code = ("import json, os, socket\nfrom pathlib import Path\nfrom urllib.parse import urlsplit\n"
                + inspect.getsource(deny_unlisted_egress) + "\nprint(json.dumps(deny_unlisted_egress()))")
        args, env = box.wrap(["/usr/bin/python3", "-c", code], readable=[work], writable=[cli_home],
                             env=outer_env, home=cli_home, chdir=work)
        check = subprocess.run(args, env=env, stdin=subprocess.DEVNULL, capture_output=True, timeout=12)
    finally:
        box.close()
        proxy.close()
    if check.returncode == 0:
        report["provider_egress"] = json.loads(check.stdout)
    verified = verified and check.returncode == 0
    return {
        "status": "verified" if verified else "sandbox_probe_failed",
        "fingerprint": fingerprint_value,
        "kernel": os.uname().release,
        "checks": report,
        "model_sessions": 0,
    }


def supervise(args, env, prompt, interrupted, stop_path, events, *, stdin_prompt=False, on_stderr=None):
    errors = set()

    def collect(stream, callback):
        for raw in iter(lambda: stream.readline(1 << 20), b""):
            callback(raw)

    def stderr(raw):
        errors.add(classification(raw.decode(errors="replace")))
        if on_stderr is not None:
            on_stderr(raw)

    t0 = time.monotonic()
    t_exit = t0
    with tempfile.TemporaryFile() as source:
        if stdin_prompt:
            source.write(prompt.encode())
            source.seek(0)
        try:
            process = subprocess.Popen(
                args, env=env, stdin=source if stdin_prompt else subprocess.DEVNULL,
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True,
            )
            t_spawn = time.monotonic()
        except OSError:
            return {"status": "provider_unavailable"}, "launch_error"
        watchers = [threading.Thread(target=collect, args=(stream, callback), daemon=True)
                    for stream, callback in ((process.stdout, events.feed), (process.stderr, stderr))]
        for watcher in watchers:
            watcher.start()
        stopped = None
        try:
            while process.poll() is None:
                if interrupted():
                    stopped = "cancelled" if stop_path.exists() else "timeout"
                    break
                try:
                    process.wait(timeout=0.05)
                except subprocess.TimeoutExpired:
                    pass
        except KeyboardInterrupt:
            stopped = "cancelled"
        finally:
            if process.poll() is None:
                try:
                    os.killpg(process.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
            code = process.wait(timeout=5)
            t_exit = time.monotonic()
            for watcher in watchers:
                watcher.join(timeout=2)
            process.stdout.close()
            process.stderr.close()
    result = events.result(code)
    timings = dict(result.get("timings") or {})
    timings.update({
        "native_cli_spawn_ms": round((t_spawn - t0) * 1000, 2),
        "native_cli_wall_ms": round((t_exit - t0) * 1000, 2),
    })
    result["timings"] = timings
    if stopped:
        result["status"] = stopped
    if result["status"] == "provider_error":
        for known in ("usage_limit", "authentication_required", "sandbox_error", "timeout"):
            if known in errors:
                result["status"] = known
                break
    outcome = {"completed": "completed", "timeout": "timed_out", "cancelled": "interrupted"}.get(
        result["status"], "failed")
    return result, outcome
