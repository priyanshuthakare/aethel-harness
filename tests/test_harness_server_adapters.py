"""Server-side harness adapter invariants."""
from pathlib import Path
import unittest


ADAPTERS = (
    Path(__file__).resolve().parents[1]
    / "docs/superpowers/patches/t3-apps-server-aethel"
)


class TestHarnessServerAdapters(unittest.TestCase):
    def test_workspace_normalizes_windows_paths_on_linux(self) -> None:
        ws = (ADAPTERS / "HarnessWorkspace.ts").read_text(encoding="utf-8")
        self.assertIn("windowsPathToWslIfNeeded", ws)
        self.assertIn("expandHomePath", ws)
        self.assertIn("realpathSync", ws)

    def test_http_normalizes_project_root_query(self) -> None:
        http = (ADAPTERS / "HarnessHttp.ts").read_text(encoding="utf-8")
        self.assertIn("normalizeHarnessProjectRoot", http)

    def test_gate_settlement_module_exists(self) -> None:
        gate = (ADAPTERS / "HarnessEffectWorkerGate.ts").read_text(encoding="utf-8")
        self.assertIn("settleHarnessBlockedTurn", gate)
        self.assertIn("failStartingRun", gate)

    def test_turn_hooks_expose_gate_failed(self) -> None:
        hooks = (ADAPTERS / "HarnessTurnHooks.ts").read_text(encoding="utf-8")
        self.assertIn("onTurnGateFailed", hooks)
        self.assertIn('aspectEnabled(settings.aspects, "protect")', hooks)

    def test_project_check_normalizes_workspace_root(self) -> None:
        check = (ADAPTERS / "HarnessProjectCheck.ts").read_text(encoding="utf-8")
        self.assertIn("normalizeHarnessProjectRoot", check)


if __name__ == "__main__":
    unittest.main()