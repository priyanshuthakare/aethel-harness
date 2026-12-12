"""A separately approved POSIX text replacement for a single existing project file."""
import difflib
import hashlib
import json
import os
import stat
import uuid
from contextlib import ExitStack
from pathlib import Path, PurePosixPath

MAX_BYTES = 262144
PROTECTED = {"agents.md", "benchmarks", "adapters", "upstream", "integrations", "private"}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def _parts(relative):
    path = PurePosixPath(relative)
    parts = path.parts
    if (path.is_absolute() or not parts or "\\" in relative or ":" in relative
            or any(part.startswith(".") or part.lower() in PROTECTED
                   or any(word in part.lower() for word in ("secret", "credential", "token", "auth.json"))
                   for part in parts)):
        raise ValueError("Protected or invalid project path")
    return parts


def prepare(project, root, relative, base, replacement, source_run):
    _parts(relative)
    for text in (base, replacement):
        if "\0" in text or len(text.encode()) > MAX_BYTES:
            raise ValueError("Project patch requires bounded UTF-8 text")
    return {"project": project, "root": str(Path(root).resolve(strict=True)), "path": relative,
            "base": base, "replacement": replacement, "source_run": source_run}


def approval_digest(proposal):
    return digest(json.dumps(proposal, sort_keys=True, separators=(",", ":")).encode())


def inspect(proposal):
    return "".join(difflib.unified_diff(proposal["base"].splitlines(keepends=True),
                                       proposal["replacement"].splitlines(keepends=True),
                                       fromfile=proposal["path"], tofile=proposal["path"]))


def apply(proposal, approval, *, project, root):
    """Replace one file and return a separately approvable inverse proposal."""
    canonical = Path(root).resolve(strict=True)
    control_plane = Path(__file__).resolve().parents[2]
    if canonical == control_plane or canonical.is_relative_to(control_plane):
        raise ValueError("Project patch cannot target the Aethel control plane")
    if proposal != prepare(proposal["project"], proposal["root"], proposal["path"],
                           proposal["base"], proposal["replacement"], proposal["source_run"]):
        raise ValueError("Invalid proposal")
    if project != proposal["project"] or str(canonical) != proposal["root"] or approval != approval_digest(proposal):
        raise ValueError("Patch requires approval for this exact project and content")
    parts = _parts(proposal["path"])
    if not hasattr(os, "O_NOFOLLOW") or os.name != "posix":
        raise RuntimeError("Use the POSIX project patch boundary")
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    with ExitStack() as stack:
        parent = os.open(canonical, flags)
        stack.callback(os.close, parent)
        for segment in parts[:-1]:
            parent = os.open(segment, flags, dir_fd=parent)
            stack.callback(os.close, parent)
        name = parts[-1]
        with os.fdopen(os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=parent), "rb") as source:
            before = os.fstat(source.fileno())
            if not stat.S_ISREG(before.st_mode) or before.st_nlink != 1 or before.st_uid != os.geteuid():
                raise ValueError("Patch target must be an owned regular file with one link")
            if source.read(MAX_BYTES + 1) != proposal["base"].encode():
                raise ValueError("Patch base content changed")
        temp = ".aethel-patch-" + uuid.uuid4().hex
        try:
            with os.fdopen(os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600, dir_fd=parent), "wb") as staged:
                staged.write(proposal["replacement"].encode())
                staged.flush()
                os.fchmod(staged.fileno(), stat.S_IMODE(before.st_mode) & 0o777)
                os.fsync(staged.fileno())
            now = os.stat(name, dir_fd=parent, follow_symlinks=False)
            if (before.st_dev, before.st_ino, before.st_ctime_ns) != (now.st_dev, now.st_ino, now.st_ctime_ns):
                raise ValueError("Patch target changed during preparation")
            os.replace(temp, name, src_dir_fd=parent, dst_dir_fd=parent)
        finally:
            try:
                os.unlink(temp, dir_fd=parent)
            except FileNotFoundError:
                pass
    return dict(proposal, base=proposal["replacement"], replacement=proposal["base"],
                source_run=f"rollback:{approval}")

