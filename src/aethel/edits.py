"""Review and approval for bounded Codex edits. No model-supplied command runs."""
import json
import shlex
import subprocess

from integrations.hermit.project_patch import MAX_BYTES, approval_digest, inspect
from .agent_events import terminal_text
from .codex import environment
from .context import ROOT
from .model_inventory import wsl_command
from .state import reject_secrets
from .wsl_codex import native_path

GUIDANCE = (
    'Inspect the named files read-only. Return only a JSON array of edits, no fences or explanation. '
    'Each object must have exactly three string keys: "path", "before", "after". '
    'Use exact unique snippets from the files. Edits run in order. Change only these files: '
)


def parse_edit(line):
    files, sep, task = line.removeprefix("/edit ").partition(" -- ")
    if not sep or not task.strip():
        raise ValueError("Use /edit file.py other.json -- describe the change")
    return shlex.split(files), task.strip()


def bridge(workspace, action, **kwargs):
    request = dict(kwargs, root=native_path(workspace), action=action)
    cmd = wsl_command(["/usr/bin/python3", "-I", "integrations/hermit/daily_patch.py"])
    try:
        proc = subprocess.run(cmd, cwd=ROOT, env=environment(), timeout=55,
                              input=json.dumps(request).encode(), capture_output=True)
    except subprocess.TimeoutExpired as exc:
        raise ValueError("WSL operation timed out. Inspect project files before proceeding.") from exc
    if not proc.stdout:
        raise ValueError("WSL project helper failed. Run aethel doctor to check WSL and its user.")
    payload = json.loads(proc.stdout)
    if proc.returncode:
        raise ValueError(terminal_text(payload.get("error", "WSL project helper failed")))
    return payload


def stage(state, project, workspace, result, bases):
    if result["status"] != "completed" or result.get("backend") != "codex":
        raise ValueError("Only completed Codex proposals can be reviewed")
    edits = json.loads(result["answer"] or "")
    if not isinstance(edits, list) or not 1 <= len(edits) <= 32:
        raise ValueError("Expected a JSON array of 1 to 32 edits")
    updated = bases.copy()
    for edit in edits:
        if (not isinstance(edit, dict) or set(edit) != {"path", "before", "after"}
                or not all(isinstance(v, str) for v in edit.values())):
            raise ValueError("Invalid edit format")
        path, before, after = edit["path"], edit["before"], edit["after"]
        if path not in bases:
            raise ValueError("Unrequested edit target")
        text = updated[path]
        if "\r\n" in text:
            before, after = [v.replace("\r\n", "\n").replace("\n", "\r\n") for v in (before, after)]
        if not before or text.count(before) != 1 or "[redacted]" in before + after:
            raise ValueError("Each original snippet must be exact, unique and unredacted")
        updated[path] = text.replace(before, after, 1)
        reject_secrets(updated[path])
        if len(updated[path].encode()) > MAX_BYTES:
            raise ValueError("Edited file exceeds 256 KiB")
        if any(not c.isprintable() and c not in "\r\n\t" for c in updated[path] + bases[path]):
            raise ValueError("Control characters in patch")
    for path, text in updated.items():
        if text != bases[path]:
            try:
                if path.endswith(".py"):
                    compile(text, path, "exec")
                else:
                    json.loads(text)
            except (SyntaxError, ValueError) as exc:
                raise ValueError(f"Invalid proposed syntax in {path}") from exc
    changes = [dict(project=project, root=native_path(workspace), path=p, base=bases[p],
                    replacement=text, source_run=result["id"]) for p, text in updated.items() if text != bases[p]]
    if not changes:
        raise ValueError("No changes proposed")
    batch = dict(session=result["aethel_session_id"], action="apply", changes=changes)
    save(state, project, batch)
    return review(batch)


def save(state, project, batch):
    with state.connect() as db:
        db.execute("""CREATE TABLE IF NOT EXISTS edit_batches (
            project TEXT, session TEXT, digest TEXT PRIMARY KEY, body TEXT, consumed INTEGER DEFAULT 0)""")
        db.execute("""UPDATE edit_batches SET consumed=1 WHERE project=? AND session=?
                      AND json_extract(body, '$.action')='apply'""", (project, batch["session"]))
        db.execute("INSERT INTO edit_batches(project,session,digest,body) VALUES(?,?,?,?)",
                   (project, batch["session"], approval_digest(batch), json.dumps(batch)))


def review(batch):
    lines = []
    for item in batch["changes"]:
        # Keep the +/- lines separate when a file lacks a final newline.
        display = item.copy()
        for key in ("base", "replacement"):
            if display[key] and not display[key].endswith("\n"):
                display[key] += "\n"
        lines.append(inspect(display).replace("\r", "\\r"))
        if not all(item[k].endswith("\n") for k in ("base", "replacement")):
            lines.append("Final newline (before, after) " + str([item[k].endswith("\n") for k in ("base", "replacement")]))
    return "\n".join(lines) + f"\n/{batch['action']} {approval_digest(batch)}"


def local_edit(state, project, workspace, session, line):
    command, *args = line.split()
    if command == "/test" and not args:
        report = bridge(workspace, "test")
        return f"unittest exit {report['exit_code']}\n" + terminal_text(report["output"])
    if not session or command not in {"/apply", "/rollback", "/diff"}:
        raise ValueError("Select a session with a proposal or use /test")
    with state.execution_slot(), state.connect() as db:
        if not db.execute("SELECT 1 FROM sqlite_master WHERE name='edit_batches'").fetchone():
            raise ValueError("No staged edits")
        row = db.execute("""SELECT body, digest FROM edit_batches WHERE project=? AND session=? AND consumed=0
                            ORDER BY rowid DESC LIMIT 1""", (project, session)).fetchone()
        if not row:
            raise ValueError("No pending edits for this session")
        batch = json.loads(row["body"])
        if (approval_digest(batch) != row["digest"] or batch["session"] != session
                or any(c["project"] != project or c["root"] != native_path(workspace) for c in batch["changes"])):
            raise ValueError("Patch scope or content changed")
        if command == "/diff" and not args:
            return review(batch)
        if command != "/" + batch["action"] or args != [row["digest"]]:
            raise ValueError("Exact approval required. Review /diff first.")
        changes = batch["changes"]
        inverse = None
        if command == "/apply":
            inverse = dict(session=session, action="rollback", changes=[
                dict(c, base=c["replacement"], replacement=c["base"], source_run="rollback:" + row["digest"])
                for c in changes])
            actual = bridge(workspace, "read", paths=[c["path"] for c in changes])
            if any(actual[c["path"]] != c["base"] for c in changes):
                raise ValueError("Patch base changed. Request a fresh diff.")
            # Journal the inverse before the first replacement, even across process death.
            db.execute("INSERT INTO edit_batches(project,session,digest,body) VALUES(?,?,?,?)",
                       (project, session, approval_digest(inverse), json.dumps(inverse)))
            db.execute("UPDATE edit_batches SET consumed=1 WHERE digest=?", (row["digest"],))
            db.commit()
        bridge(workspace, batch["action"], project=project, paths=[c["path"] for c in changes],
               batch=batch, approval=args[0])
        if inverse:
            return "Applied. Run /test to check. Inverse diff\n" + review(inverse)
        db.execute("UPDATE edit_batches SET consumed=1 WHERE digest=?", (row["digest"],))
        return "Rolled back. Run /test to check."
