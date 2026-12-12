"""Keep the upstream adapter scaffold fixed for the first live experiment."""

import os
import re
import stat
from pathlib import Path

SKILL = re.compile(r"\.agents/skills/[a-z0-9][a-z0-9-]{0,63}/SKILL\.md")
PROMPTS = {"AGENTS.md", "ADAPTER.md"}
LAYOUT_READMES = {".agents/skills/README.md", ".codex/README.md",
                  "scripts/README.md", "sub_agents/README.md"}
MAX_FILE = 64 * 1024


class RejectedAdapter(ValueError):
    pass


def _tree(root, *, trusted_checkout=None):
    root = Path(root)
    if root.is_symlink() or not root.is_dir():
        raise RejectedAdapter("Expected a regular adapter directory")
    result = {}
    entries = 0
    for parent, directories, files in os.walk(root, followlinks=False):
        for name in [*directories, *files]:
            entries += 1
            if entries > 180:
                raise RejectedAdapter("Adapter exceeds the pilot file and directory limit")
            path = Path(parent) / name
            relative = path.relative_to(root).as_posix()
            info = path.lstat()
            if stat.S_ISDIR(info.st_mode) and name != ".git":
                continue
            if (trusted_checkout is not None and root == trusted_checkout and relative == ".git"
                    and stat.S_ISREG(info.st_mode)):
                continue
            if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or relative == ".git"
                    or info.st_size > MAX_FILE or len(result) >= 100):
                raise RejectedAdapter("Adapter contains an unsupported file or link")
            flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
            try:
                with os.fdopen(os.open(path, flags), "rb") as source:
                    opened = os.fstat(source.fileno())
                    if (not stat.S_ISREG(opened.st_mode) or opened.st_nlink != 1
                            or (opened.st_dev, opened.st_ino, opened.st_size)
                            != (info.st_dev, info.st_ino, info.st_size)):
                        raise RejectedAdapter("Adapter changed during inspection")
                    data = source.read(MAX_FILE + 1)
            except OSError as error:
                raise RejectedAdapter("Adapter file could not be opened safely") from error
            if len(data) != info.st_size:
                raise RejectedAdapter("Adapter changed during inspection")
            result[relative] = data
    return result


def scaffold(seed):
    return {name: data for name, data in _tree(seed).items() if name not in PROMPTS}


def validate_adapter(path, fixed, *, trusted_checkout=None):
    files = _tree(path, trusted_checkout=trusted_checkout)
    if not PROMPTS <= files.keys() or files["AGENTS.md"] != files["ADAPTER.md"]:
        raise RejectedAdapter("The two upstream instruction files must agree")
    for name, data in fixed.items():
        candidate = files.get(name)
        # Upstream Harness² materializes these four inert READMEs through text I/O.
        if candidate == data or (name in LAYOUT_READMES and candidate == data.replace(b"\r\n", b"\n")):
            continue
        raise RejectedAdapter("The adapter modified trusted upstream scaffold files")
    for name, data in files.items():
        if name in fixed:
            continue
        if name not in PROMPTS and not SKILL.fullmatch(name):
            raise RejectedAdapter("The pilot only accepts instructions and skill text")
        try:
            text = data.decode("utf-8")
        except UnicodeError as error:
            raise RejectedAdapter("Adapter text must be UTF-8") from error
        if "\x00" in text:
            raise RejectedAdapter("Adapter text contains binary data")
    return files

