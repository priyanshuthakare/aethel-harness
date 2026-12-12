"""Content-addressed skill routing adapters with an atomic approval gate."""

import hashlib
import json
import re

from .context import ROOT, catalog, route
from .state import now

SEED = "seed"


def serialize(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"))


def validate_routes(routes):
    skills = catalog()
    if not isinstance(routes, dict) or not routes.keys() <= skills.keys():
        raise ValueError("Adapter must map registered skill IDs to keyword lists")
    for words in routes.values():
        if (not isinstance(words, list) or len(words) > 16
                or any(not isinstance(word, str) or not re.fullmatch(r"[a-z0-9]{2,24}", word)
                       for word in words) or len(set(words)) != len(words)):
            raise ValueError("An adapter may contain only unique skill routing keywords")
    return {skill: sorted(words) for skill, words in routes.items()}


class Registry:
    def __init__(self, state):
        self.state = state
        with state.connect() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS adapters (
                    id TEXT PRIMARY KEY, parent TEXT, payload TEXT NOT NULL,
                    created TEXT NOT NULL, status TEXT NOT NULL, evaluation TEXT
                );
                CREATE TABLE IF NOT EXISTS deployments (
                    project TEXT PRIMARY KEY, active TEXT NOT NULL REFERENCES adapters(id)
                );
                CREATE TABLE IF NOT EXISTS adapter_audit (
                    time TEXT NOT NULL, project TEXT NOT NULL, action TEXT NOT NULL,
                    previous TEXT NOT NULL, target TEXT NOT NULL
                );
                INSERT OR IGNORE INTO adapters VALUES ('seed', NULL, '{}', 'seed', 'approved', NULL);
            """)

    def active(self, project, db=None):
        if db is None:
            with self.state.connect() as conn:
                return self.active(project, conn)
        row = db.execute("SELECT active FROM deployments WHERE project = ?", (project,)).fetchone()
        return row["active"] if row else SEED

    @staticmethod
    def row(db, version):
        row = db.execute("SELECT * FROM adapters WHERE id = ?", (version,)).fetchone()
        if row is None:
            raise ValueError(f"Unknown adapter {version}")
        return row

    def selected(self, project):
        with self.state.connect() as db:
            version = self.active(project, db)
            row = self.row(db, version)
            if row["status"] != "approved":
                raise ValueError("Only approved adapters may run")
            return version, self.payload(row)

    @staticmethod
    def payload(row):
        payload = json.loads(row["payload"])
        if row["id"] == SEED and payload != {}:
            raise ValueError("Seed adapter failed integrity validation")
        if row["id"] != SEED and row["id"] != Registry.digest(row["parent"], payload):
            raise ValueError("Adapter failed integrity validation")
        return validate_routes(payload)

    @staticmethod
    def digest(parent, payload):
        return hashlib.sha256(serialize([parent, payload]).encode()).hexdigest()

    def stage(self, project, routes, *, expected_parent=None):
        routes = validate_routes(routes)
        with self.state.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            parent = self.active(project, db)
            if expected_parent is not None and parent != expected_parent:
                raise ValueError("The active adapter changed since this proposal was prepared")
            version = self.digest(parent, routes)
            db.execute("INSERT OR IGNORE INTO adapters VALUES (?, ?, ?, ?, 'candidate', NULL)",
                       (version, parent, serialize(routes), now()))
            return version

    def list(self):
        with self.state.connect() as db:
            return [dict(row) for row in db.execute("SELECT id, parent, created, status FROM adapters ORDER BY created")]

    def export(self, version):
        with self.state.connect() as db:
            row = self.row(db, version)
            return self.payload(row)

    def evaluate(self, project, candidate, *, validation_only=False):
        with self.state.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            result = self.compare(db, project, candidate, validation_only=validation_only)
            db.execute("UPDATE adapters SET evaluation = ? WHERE id = ?", (serialize(result), candidate))
            return result

    def compare(self, db, project, candidate, *, validation_only=False):
        base = self.active(project, db)
        base_row, candidate_row = self.row(db, base), self.row(db, candidate)
        skills = catalog()
        baseline, proposed = self.payload(base_row), self.payload(candidate_row)
        all_pairs = []
        scores = {}
        improved, regressed = 0, 0
        splits = ("validation",) if validation_only else ("validation", "test")
        for split in splits:
            path = ROOT / "benchmarks" / split / "skill-routing.json"
            pairs = json.loads(path.read_text(encoding="utf-8"))
            all_pairs.append(pairs)
            before, after = 0, 0
            for task, expected in pairs:
                baseline_ok = route(task, baseline, skills)[:1] == [expected]
                candidate_ok = route(task, proposed, skills)[:1] == [expected]
                before += baseline_ok
                after += candidate_ok
                improved += candidate_ok and not baseline_ok
                regressed += baseline_ok and not candidate_ok
            scores[split] = {"baseline": before, "candidate": after, "total": len(pairs)}
        return {
            "suite": "local deterministic skill routing", "baseline": base, "candidate": candidate,
            "fixture_sha256": hashlib.sha256(serialize([skills, all_pairs]).encode()).hexdigest(),
            "scores": scores, "improved": improved, "regressed": regressed,
            "eligible": bool(not validation_only and improved and not regressed and candidate_row["parent"] == base),
        }

    def deploy(self, project, target, action):
        with self.state.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            previous = self.active(project, db)
            row = self.row(db, target)
            self.payload(row)
            if action == "promote":
                result = self.compare(db, project, target)
                if row["status"] != "candidate" or not result["eligible"]:
                    raise ValueError("Promotion requires an improving candidate from the current adapter")
                db.execute("UPDATE adapters SET status = 'approved', evaluation = ? WHERE id = ?",
                           (serialize(result), target))
            elif action == "rollback":
                prior = db.execute("""
                    SELECT 1 FROM adapter_audit WHERE project = ? AND (previous = ? OR target = ?)
                """, (project, target, target)).fetchone()
                if row["status"] != "approved" or not (prior or target == SEED):
                    raise ValueError("Rollback requires a previously approved deployment in this project")
            else:
                raise ValueError("Unknown deployment operation")
            db.execute("""
                INSERT INTO deployments VALUES (?, ?) ON CONFLICT(project) DO UPDATE SET active = excluded.active
            """, (project, target))
            db.execute("INSERT INTO adapter_audit VALUES (?, ?, ?, ?, ?)",
                       (now(), project, action, previous, target))
            return {"previous": previous, "active": target}

