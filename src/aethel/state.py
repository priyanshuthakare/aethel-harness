"""SQLite state with explicit project scope and bounded retrieval."""

import hashlib
import json
import re
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path

SECRET = re.compile(
    r"(?i)(?:\bBearer\s+[\w./+=-]{8,}|\bsk-[\w-]{12,}|"
    r"\b(?:ghp_|github_pat_|xox[baprs]-|AKIA)[\w-]{8,}|"
    r"\beyJ[\w-]+\.eyJ[\w-]+\.[\w-]+|"
    r"(?:password|api[-_ ]?key|access[-_ ]?token|refresh[-_ ]?token)"
    r"""\s*['"]?\s*[:=]\s*['"]?[^\s'",;}]{4,}|"""
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z ]*PRIVATE KEY-----)"
)
KINDS = ("episodic", "semantic", "procedural", "working")
STATUSES = ("verified", "inference", "unverified")


def now():
    return datetime.now(UTC).isoformat(timespec="milliseconds")


def redact(value):
    return SECRET.sub("[redacted]", value)


def reject_secrets(value):
    if SECRET.search(value):
        raise ValueError("Recognizable secret material cannot be stored or submitted")


class State:
    def __init__(self, root):
        self.root = Path(root).resolve()
        self.root.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.path = self.root / "state.sqlite"
        with self.connect() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS runs (
                    id TEXT PRIMARY KEY, project TEXT NOT NULL, started TEXT NOT NULL,
                    status TEXT NOT NULL, cancelled INTEGER NOT NULL DEFAULT 0,
                    report TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS memory (
                    id TEXT PRIMARY KEY, project TEXT NOT NULL, kind TEXT NOT NULL,
                    body TEXT NOT NULL, source TEXT NOT NULL, provenance TEXT NOT NULL,
                    tags TEXT NOT NULL, status TEXT NOT NULL, sensitivity TEXT NOT NULL,
                    created TEXT NOT NULL, updated TEXT NOT NULL, expires TEXT,
                    digest TEXT NOT NULL UNIQUE
                );
                CREATE INDEX IF NOT EXISTS memory_project ON memory(project, expires);
                CREATE VIRTUAL TABLE IF NOT EXISTS memory_fts USING fts5(body, tags, id UNINDEXED);
                CREATE TRIGGER IF NOT EXISTS memory_insert AFTER INSERT ON memory BEGIN
                    INSERT INTO memory_fts VALUES(new.body, new.tags, new.id);
                END;
                CREATE TRIGGER IF NOT EXISTS memory_delete AFTER DELETE ON memory BEGIN
                    DELETE FROM memory_fts WHERE id = old.id;
                END;
            """)

    @contextmanager
    def connect(self):
        db = sqlite3.connect(self.path, timeout=5)
        db.row_factory = sqlite3.Row
        try:
            with db:
                yield db
        finally:
            db.close()

    @contextmanager
    def execution_slot(self):
        db = sqlite3.connect(self.root / "execution.lock.sqlite", timeout=0)
        try:
            try:
                db.execute("BEGIN IMMEDIATE")
            except sqlite3.OperationalError as exc:
                if exc.sqlite_errorcode == sqlite3.SQLITE_BUSY:
                    raise ValueError("The single execution slot is already occupied") from exc
                raise
            with self.connect() as state:
                state.execute("UPDATE runs SET status = 'interrupted' WHERE status = 'running'")
            yield
        finally:
            db.close()

    def put_memory(self, project, kind, body, source, provenance, tags=(),
                   status="unverified", sensitivity="private", ttl_days=None):
        if (kind not in KINDS or status not in STATUSES or not body.strip()
                or not source.strip() or not provenance.strip() or len(body) > 12000
                or sensitivity not in ("private", "restricted")
                or (ttl_days is not None and not 1 <= ttl_days <= 3650)):
            raise ValueError("Invalid memory metadata or body")
        tags = json.dumps(sorted(set(tags)), ensure_ascii=False)
        reject_secrets(" ".join([project, body, source, provenance, tags]))
        stamp = now()
        expires = (datetime.now(UTC) + timedelta(days=ttl_days)).isoformat() if ttl_days else None
        digest = hashlib.sha256(json.dumps([project, kind, body, source, provenance, tags,
                                           status, sensitivity]).encode()).hexdigest()
        with self.connect() as db:
            self.prune(db, project)
            db.execute("""
                INSERT INTO memory VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(digest) DO UPDATE SET updated = excluded.updated, expires = excluded.expires
            """, (uuid.uuid4().hex, project, kind, body, source, provenance, tags,
                  status, sensitivity, stamp, stamp, expires, digest))
            return db.execute("SELECT id FROM memory WHERE digest = ?", (digest,)).fetchone()[0]

    @staticmethod
    def prune(db, project):
        db.execute("DELETE FROM memory WHERE project = ? AND expires <= ?", (project, now()))

    def memory(self, project, query=None, *, kind=None, verified=False, limit=20):
        terms = list(dict.fromkeys(re.findall(r"[^\W_]+", query or "")[:24]))
        if query is not None and not terms:
            return []
        with self.connect() as db:
            self.prune(db, project)
            params = [project, kind, kind, verified]
            predicate = "m.project = ? AND (? IS NULL OR m.kind = ?) AND (NOT ? OR (m.status = 'verified' AND m.sensitivity = 'private'))"
            if query is None:
                sql = "SELECT m.* FROM memory m WHERE " + predicate + " ORDER BY m.updated DESC"
            else:
                sql = (
                    "SELECT m.* FROM memory_fts JOIN memory m ON m.id = memory_fts.id WHERE "
                    + predicate + " AND memory_fts MATCH ? ORDER BY bm25(memory_fts), m.updated DESC"
                )
                params.append(" OR ".join(f'"{term}"' for term in terms))
            if limit is not None:
                sql += " LIMIT ?"
                params.append(limit)
            return [dict(row) for row in db.execute(sql, params)]

    def delete_memory(self, project, entry):
        with self.connect() as db:
            return bool(db.execute("DELETE FROM memory WHERE project = ? AND id = ?", (project, entry)).rowcount)

    def start_run(self, run_id, project, report):
        with self.connect() as db:
            db.execute("INSERT INTO runs VALUES (?, ?, ?, 'running', 0, ?)",
                       (run_id, project, now(), json.dumps(report)))

    def cancelled(self, run_id):
        with self.connect() as db:
            return bool(db.execute("SELECT cancelled FROM runs WHERE id = ?", (run_id,)).fetchone()[0])

    def finish_run(self, run_id, status, report):
        with self.connect() as db:
            db.execute("UPDATE runs SET status = ?, report = ? WHERE id = ?",
                       (status, json.dumps(report), run_id))

    def record_display_timings(self, project, run_id, timings):
        with self.connect() as db:
            db.execute("""
                UPDATE runs SET report = json_set(
                    report, '$.timings.first_visible_text_offset_ms', ?,
                    '$.timings.end_to_end_ui_ms', ?
                )
                WHERE project = ? AND id = ? AND json_extract(report, '$.timings.schema') = 2
                """, (timings["first_visible_text_offset_ms"], timings["end_to_end_ui_ms"], project, run_id))

    def cancel(self, project, run_id):
        with self.connect() as db:
            return bool(db.execute("UPDATE runs SET cancelled = 1 WHERE project = ? AND id = ? AND status = 'running'",
                                   (project, run_id)).rowcount)

    def runs(self, project, run_id=None):
        with self.connect() as db:
            return [dict(json.loads(row["report"]), id=row["id"], status=row["status"], started=row["started"])
                    for row in db.execute("""
                        SELECT * FROM runs WHERE project = ? AND (? IS NULL OR id = ?)
                        ORDER BY started DESC, rowid DESC LIMIT 100
                    """, (project, run_id, run_id))]

