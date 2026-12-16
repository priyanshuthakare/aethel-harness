"""Harness-owned tool-output budget (context-mode algorithms, not the npm plugin)."""
from __future__ import annotations

import json
import re
import sqlite3
from pathlib import Path

from .context import ROOT

_DEFAULT_CONSTANTS_PATH = (
    ROOT / "tests" / "fixtures" / "aethel_on_t3" / "context_budget_constants.json"
)


def load_constants(path=None):
    target = Path(path) if path is not None else _DEFAULT_CONSTANTS_PATH
    data = json.loads(target.read_text(encoding="utf-8"))
    required = (
        "OUTPUT_CAP",
        "REPLACE_TRIGGER_BYTES",
        "REPLACE_RETURN_BYTES",
        "STATE_BUDGET",
        "RRF_K",
    )
    for key in required:
        if key not in data:
            raise ValueError(f"Missing context budget constant: {key}")
    return data


class ContextBudgetStore:
    """Index large tool results locally; present stubs to the model path."""

    def __init__(self, db_path, constants):
        self.db_path = Path(db_path)
        self.constants = constants
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(self.db_path)
        self._conn.row_factory = sqlite3.Row
        self._init_schema()

    def close(self):
        self._conn.close()

    def _init_schema(self):
        self._conn.execute(
            """CREATE TABLE IF NOT EXISTS tool_results (
                call_id TEXT PRIMARY KEY,
                body TEXT NOT NULL,
                nbytes INTEGER NOT NULL
            )"""
        )
        # Prefer FTS5; fall back to plain table search if unavailable.
        try:
            self._conn.execute(
                """CREATE VIRTUAL TABLE IF NOT EXISTS tool_results_fts
                   USING fts5(call_id, body)"""
            )
            self._fts = True
        except sqlite3.OperationalError:
            self._fts = False
        self._conn.commit()

    def decide_pre_tool(self, name, input_bytes, ranged):
        if str(name).lower() == "read" and not ranged and int(input_bytes) > int(
            self.constants["OUTPUT_CAP"]
        ):
            return {
                "action": "deny_rewrite",
                "reason": "unranged Read exceeds OUTPUT_CAP; use a ranged read or ctx search",
            }
        return {"action": "allow", "reason": "ok"}

    def present_tool_result(self, call_id, text):
        raw = text if isinstance(text, str) else str(text)
        encoded = raw.encode("utf-8", errors="replace")
        trigger = int(self.constants["REPLACE_TRIGGER_BYTES"])
        if len(encoded) <= trigger:
            return raw
        self._conn.execute(
            "INSERT OR REPLACE INTO tool_results(call_id, body, nbytes) VALUES(?,?,?)",
            (call_id, raw, len(encoded)),
        )
        if self._fts:
            self._conn.execute("DELETE FROM tool_results_fts WHERE call_id=?", (call_id,))
            self._conn.execute(
                "INSERT INTO tool_results_fts(call_id, body) VALUES(?,?)",
                (call_id, raw),
            )
        self._conn.commit()
        budget = int(self.constants["REPLACE_RETURN_BYTES"])
        preview = encoded[:budget].decode("utf-8", errors="replace")
        return (
            f"[aethel-context] call_id={call_id} bytes={len(encoded)}\n"
            f"{preview}\n"
            f"[aethel-context] full output indexed; search with call_id or keywords"
        )

    def search(self, query, limit=None):
        limit = int(self.constants.get("SEARCH_REPLY_HITS", 5) if limit is None else limit)
        q = (query or "").strip()
        if not q:
            return []
        if self._fts:
            rows = self._conn.execute(
                """SELECT call_id, snippet(tool_results_fts, 1, '', '', '…', 24) AS snippet
                   FROM tool_results_fts WHERE tool_results_fts MATCH ?
                   LIMIT ?""",
                (q, limit),
            ).fetchall()
            return [{"call_id": r["call_id"], "snippet": r["snippet"]} for r in rows]
        pattern = re.escape(q)
        rows = self._conn.execute(
            "SELECT call_id, body FROM tool_results WHERE body LIKE ? LIMIT ?",
            (f"%{q}%", limit),
        ).fetchall()
        hits = []
        for row in rows:
            m = re.search(pattern, row["body"], flags=re.IGNORECASE)
            start = max(0, (m.start() if m else 0) - 40)
            snippet = row["body"][start : start + 120]
            hits.append({"call_id": row["call_id"], "snippet": snippet})
        return hits
