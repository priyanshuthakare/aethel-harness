"""Project-owned sessions backed by the existing run records."""

import json
import uuid

from .state import now, redact, reject_secrets


class Sessions:
    def __init__(self, state, project):
        self.state, self.project = state, project
        with state.connect() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS agent_sessions (
                    id TEXT PRIMARY KEY, project TEXT NOT NULL, workspace TEXT NOT NULL,
                    objective TEXT NOT NULL, created TEXT NOT NULL, compacted TEXT
                );
                CREATE INDEX IF NOT EXISTS agent_sessions_project ON agent_sessions(project, created);
                CREATE INDEX IF NOT EXISTS runs_agent_session
                    ON runs(project, json_extract(report, '$.aethel_session_id'), started);
            """)

            db.execute("BEGIN IMMEDIATE")
            if "name" not in {r["name"] for r in db.execute("PRAGMA table_info(agent_sessions)")}:
                db.execute("ALTER TABLE agent_sessions ADD COLUMN name TEXT")

    def rename(self, session, name):
        name = name.strip()
        reject_secrets(name)
        if not name.isprintable() or not 1 <= len(name) <= 100:
            raise ValueError("Use a printable session name of 1 to 100 characters")
        self.get(session)
        with self.state.connect() as db:
            db.execute("UPDATE agent_sessions SET name = ? WHERE project = ? AND id = ?",
                       (name, self.project, session))
        return {"session": session, "name": name}

    def create(self, workspace, objective):
        reject_secrets(objective)
        if not objective.strip() or len(objective) > 6000:
            raise ValueError("A session objective must be 1 to 6000 characters")
        session = uuid.uuid4().hex
        with self.state.connect() as db:
            db.execute("INSERT INTO agent_sessions (id, project, workspace, objective, created) VALUES (?, ?, ?, ?, ?)",
                       (session, self.project, str(workspace), objective, now()))
        return session

    def get(self, session):
        with self.state.connect() as db:
            row = db.execute("SELECT * FROM agent_sessions WHERE project = ? AND id = ?",
                             (self.project, session)).fetchone()
        if row is None:
            raise ValueError("Session ID was not found in this project")
        return dict(row)

    def list(self):
        with self.state.connect() as db:
            rows = db.execute("""SELECT id, workspace, objective, created, name FROM agent_sessions
                                 WHERE project = ? ORDER BY rowid DESC LIMIT 100""", (self.project,))
            return [dict(row) for row in rows]

    def turns(self, session, limit=10):
        self.get(session)
        with self.state.connect() as db:
            rows = db.execute("""SELECT id, report, status, started FROM runs
                                 WHERE project = ? AND json_extract(report, '$.aethel_session_id') = ?
                                 ORDER BY started DESC, rowid DESC LIMIT ?""",
                              (self.project, session, limit)).fetchall()
        return [dict(json.loads(row["report"]), id=row["id"], status=row["status"], started=row["started"])
                for row in reversed(rows)]

    def compact(self, session):
        with self.state.connect() as db:
            changed = db.execute("UPDATE agent_sessions SET compacted = ? WHERE project = ? AND id = ?",
                                 (now(), self.project, session)).rowcount
        if not changed:
            raise ValueError("Session ID was not found in this project")
        return {"session": session, "context": "latest turn and original objective; full history retained"}

    def handoff(self, session):
        from .learning import Learning

        row = self.get(session)
        turns = self.turns(session, 1 if row["compacted"] else 3)
        timeline = []
        for turn in turns:
            evidence = Learning(self.state, self.project).records(turn["id"])
            corrections = [item["data"] for item in evidence if item["kind"] == "feedback"]
            scores = [item["data"] for item in evidence if item["kind"] == "evaluation"]
            timeline.append({
                "run_id": turn["id"], "backend": turn.get("backend", turn.get("provider")),
                "model": turn.get("model"), "status": turn["status"],
                "request": redact((turn.get("objective") or "")[:320]),
                "reported_progress": redact((turn.get("answer") or "")[:640]),
                "selected_context": turn.get("context", []),
                "feedback": [{"verdict": item.get("verdict"), "cause": item.get("cause"),
                              "note": redact((item.get("note") or "")[:200])} for item in corrections[-1:]],
                "evaluation": scores[-1:],
                "artifact_references": turn.get("artifacts", [])[:5],
                "adapter": turn.get("adapter"),
            })
        return {"original_objective": row["objective"][:1200], "workspace": row["workspace"],
                "session_id": session, "history": timeline,
                "next_action": "Follow the latest user request and verify prior reported progress."}

    def handoff_preview(self, session, target_backend=None):
        row = self.get(session)
        payload = self.handoff(session)
        last_turn = payload["history"][-1] if payload["history"] else None
        with self.state.connect() as db:
            total_turns = db.execute("""SELECT COUNT(*) FROM runs
                                        WHERE project = ? AND json_extract(report, '$.aethel_session_id') = ?""",
                                     (self.project, session)).fetchone()[0]
        return {
            "session_id": session,
            "workspace": row["workspace"],
            "original_objective": payload["original_objective"],
            "compacted": bool(row.get("compacted")),
            "turns_included": len(payload["history"]),
            "total_turns": total_turns,
            "last_backend": last_turn.get("backend") if last_turn else None,
            "last_model": last_turn.get("model") if last_turn else None,
            "target_backend": target_backend,
            "continuation_mode": "portable_bounded_handoff",
            "note": "Native session state stays with the original provider; Aethel passes bounded portable context as untrusted reference data.",
            "handoff": payload,
        }

