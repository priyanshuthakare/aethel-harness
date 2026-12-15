#!/usr/bin/env python3
"""Model-free wake-up demo for the Aethel harness preview."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def main():
    print("=== Aethel harness preview demo (no model sessions) ===")
    from src.aethel.isolate_status import status_for_backend
    from src.aethel.context_budget import ContextBudgetStore, load_constants
    from integrations.hermit.project_patch import approval_digest

    status = status_for_backend("codex")
    print("isolate-status:", json.dumps(status))

    batch = {
        "session": "demo",
        "action": "apply",
        "changes": [{
            "project": "p",
            "root": "/tmp/p",
            "path": "a.py",
            "base": "x\n",
            "replacement": "y\n",
            "source_run": "demo",
        }],
    }
    digest = approval_digest(batch)
    print("approval_digest:", digest)

    with tempfile.TemporaryDirectory() as tmp:
        db = Path(tmp) / "context.db"
        store = ContextBudgetStore(db, load_constants())
        blob = ("error: boom\n" * 5000)
        presented = store.present_tool_result("demo1", blob)
        hits = store.search("boom")
        store.close()
        print("context presented_bytes:", len(presented.encode()))
        print("context hits:", len(hits), "first_call_id:", hits[0]["call_id"] if hits else None)

    # Run focused suite
    loader = unittest.TestLoader()
    suite = unittest.TestSuite()
    for name in (
        "tests.test_aethel_on_t3_contracts",
        "tests.test_context_budget",
        "tests.test_isolate_status",
    ):
        suite.addTests(loader.loadTestsFromName(name))
    result = unittest.TextTestRunner(verbosity=1).run(suite)
    print("unittest ok:", result.wasSuccessful())
    raise SystemExit(0 if result.wasSuccessful() else 1)


if __name__ == "__main__":
    main()
