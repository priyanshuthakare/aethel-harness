"""A durable model launch budget shared by trusted worker processes."""

import os
import sqlite3
import subprocess
import sys
import time
import uuid
from contextlib import closing
from pathlib import Path

from .codex import Codex
from .context import ROOT

ROLE_LIMIT = {"acting": 4, "editor": 4}


class AdmissionDenied(ValueError):
    pass


class SessionGate:
    """Only trusted launchers may access this database."""

    def __init__(self, directory):
        self.path = Path(directory).resolve() / "admissions.sqlite"

    @classmethod
    def create(cls, directory, wall_seconds=720, *, limits=None):
        limits = ROLE_LIMIT if limits is None else limits
        if (limits.keys() != ROLE_LIMIT.keys()
                or any(type(cap) is not int or not 0 <= cap <= ROLE_LIMIT[role] for role, cap in limits.items())):
            raise ValueError("Session caps must stay within the verified role limits")
        if not 0 < wall_seconds <= 720:
            raise ValueError("Experiment deadline must be within 720 seconds")
        root = Path(directory)
        root.mkdir(mode=0o700)
        gate = cls(root)
        with closing(sqlite3.connect(gate.path)) as db, db:
            db.executescript("""
                CREATE TABLE experiment (expires REAL NOT NULL);
                CREATE TABLE budgets (role TEXT PRIMARY KEY, cap INTEGER NOT NULL);
                CREATE TABLE admissions (
                    id TEXT PRIMARY KEY,
                    role TEXT NOT NULL REFERENCES budgets(role),
                    started REAL NOT NULL,
                    ended REAL,
                    outcome TEXT
                );
                CREATE UNIQUE INDEX one_active_session ON admissions ((1)) WHERE ended IS NULL;
            """)
            db.execute("INSERT INTO experiment VALUES (?)", (time.time() + wall_seconds,))
            db.executemany("INSERT INTO budgets VALUES (?, ?)", limits.items())
        return gate

    def _connect(self):
        return sqlite3.connect(self.path.as_uri() + "?mode=rw", uri=True, timeout=4)

    def reserve(self, role):
        if role not in ROLE_LIMIT:
            raise ValueError("Unknown session role")
        with closing(self._connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            now = time.time()
            expires, = db.execute("SELECT expires FROM experiment").fetchone()
            if now >= expires:
                raise AdmissionDenied("The experiment deadline has passed")
            cap, = db.execute("SELECT cap FROM budgets WHERE role = ?", (role,)).fetchone()
            used, = db.execute("SELECT COUNT(*) FROM admissions WHERE role = ?", (role,)).fetchone()
            if used >= cap:
                raise AdmissionDenied(f"The {role} session budget is exhausted")
            if db.execute("SELECT 1 FROM admissions WHERE ended IS NULL").fetchone():
                raise AdmissionDenied("Another session still holds the execution slot")
            receipt = uuid.uuid4().hex
            db.execute("INSERT INTO admissions VALUES (?, ?, ?, NULL, NULL)", (receipt, role, now))
        return receipt, expires

    def finish(self, receipt, outcome):
        if outcome not in {"completed", "failed", "timed_out", "interrupted", "launch_error"}:
            raise ValueError("Unknown session outcome")
        with closing(self._connect()) as db, db:
            changed = db.execute(
                "UPDATE admissions SET ended = ?, outcome = ? WHERE id = ? AND ended IS NULL",
                (time.time(), outcome, receipt),
            ).rowcount
            if not changed:
                raise ValueError("The admission receipt is already closed or was not issued")

    def counts(self):
        with closing(self._connect()) as db:
            rows = db.execute("""
                SELECT b.role, b.cap, COUNT(a.id), SUM(a.id IS NOT NULL AND a.ended IS NULL)
                FROM budgets b LEFT JOIN admissions a ON a.role = b.role GROUP BY b.role
            """)
            return {role: {"limit": cap, "issued": issued, "active": active}
                    for role, cap, issued, active in rows}

    def completed_counts(self):
        with closing(self._connect()) as db:
            rows = db.execute("""
                SELECT b.role, COUNT(a.id) FROM budgets b LEFT JOIN admissions a
                ON a.role = b.role AND a.outcome = 'completed' GROUP BY b.role
            """)
            return dict(rows)

    def run(self, role, command, *, timeout, cwd=None, env=None):
        """Charge a start before spawning. Keep a lease if termination is uncertain."""
        if not command or timeout <= 0:
            raise ValueError("A launch needs a command and positive timeout")
        receipt, expires = self.reserve(role)
        remaining = min(timeout, expires - time.time())
        if remaining <= 0:
            self.finish(receipt, "timed_out")
            raise subprocess.TimeoutExpired(command, timeout)
        kwargs = {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if os.name == "nt" else {"start_new_session": True}
        try:
            process = subprocess.Popen(command, cwd=cwd, env=env, stdin=subprocess.DEVNULL, **kwargs)
        except (OSError, ValueError):
            self.finish(receipt, "launch_error")
            raise
        try:
            code = process.wait(timeout=min(remaining, max(0, expires - time.time())))
        except (subprocess.TimeoutExpired, KeyboardInterrupt) as exc:
            Codex.stop(process)
            process.wait(timeout=5)
            self.finish(receipt, "timed_out" if isinstance(exc, subprocess.TimeoutExpired) else "interrupted")
            raise
        self.finish(receipt, "completed" if code == 0 else "failed")
        return code


def check_budget(directory):
    """Prove independent processes share quotas using a fixed, inert child."""
    gate = SessionGate.create(directory)
    command = [
        sys.executable, "-c",
        "import sys; from src.aethel.session_gate import check_worker; "
        "raise SystemExit(check_worker(sys.argv[1], sys.argv[2]))",
        str(directory),
    ]
    denied = {}
    for role, cap in ROLE_LIMIT.items():
        codes = [subprocess.run([*command, role], cwd=ROOT, timeout=15, check=False).returncode
                 for _ in range(cap + 1)]
        if codes != [0] * cap + [2]:
            raise ValueError(f"The cross-process {role} cap check failed")
        denied[role] = codes.count(2)
    return {"ledger": str(gate.path), "counts": gate.counts(), "denied": denied, "model_sessions": 0}


def check_worker(directory, role):
    try:
        return SessionGate(directory).run(role, [sys.executable, "-c", "pass"], timeout=5)
    except AdmissionDenied:
        return 2

