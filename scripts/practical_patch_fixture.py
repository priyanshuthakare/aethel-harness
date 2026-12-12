"""Model-free planner/builder handoff fixture and independently reviewed rollback."""
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from integrations.hermit.change_workflow import apply_change, stage_change
from integrations.hermit.project_patch import apply, digest

BASE = '{"request_timeout_seconds": 15, "max_retries": 2}\n'
EXPECTED = {"request_timeout_seconds": 20, "max_retries": 2}
REQUIREMENTS = ["Set request_timeout_seconds to 20.", "Preserve max_retries at 2.",
                "Modify settings.json only. Use the approval-gated host applier."]


def specification(workspace):
    return {"project": "timeout-fixture", "workspace": str(workspace), "path": "settings.json",
            "base_sha256": digest(BASE.encode()), "requirements": REQUIREMENTS,
            "acceptance": ["JSON parses and equals the expected two-key object"]}


def verify(data):
    return json.loads(data) == EXPECTED


def main():
    with tempfile.TemporaryDirectory(prefix="aethel-patch-fixture-", dir="/var/tmp") as directory:
        root = Path(directory)
        target = root / "settings.json"
        target.write_text(BASE)
        portable = json.loads(json.dumps(specification(root)))
        # Deterministic builder fixture. No provider is called.
        proposed = json.dumps(EXPECTED) + "\n"
        assert verify(proposed)
        staged = stage_change(portable, base=BASE, replacement=proposed, source_run="deterministic-builder")
        assert target.read_text() == BASE
        receipt = apply_change(staged, staged["approval"], project=portable["project"], root=root)
        assert verify(target.read_text())
        apply(receipt["rollback"], receipt["rollback_approval"], project=portable["project"], root=root)
        assert target.read_text() == BASE
        print(json.dumps({"portable_specification": True, "verified_apply": True, "rollback": True, "model_starts": 0}))


if __name__ == "__main__":
    main()

