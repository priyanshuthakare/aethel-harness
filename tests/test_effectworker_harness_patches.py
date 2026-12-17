"""EffectWorker harness patch markers."""
from pathlib import Path
import unittest


PATCHES = Path(__file__).resolve().parents[1] / "docs/superpowers/patches"


class TestEffectWorkerHarnessPatches(unittest.TestCase):
    def test_provider_turn_start_finishes_lease_on_exit(self) -> None:
        text = (PATCHES / "effectworker-provider-turn-start.diff").read_text(encoding="utf-8")
        self.assertIn("Effect.onExit", text)
        self.assertIn("isT3RuntimeMode", text)
        # Patches target setup_t3_harness.sh default AETHEL_T3_REF (no launchSlot on that pin).
        self.assertNotIn("launchSlot", text)

    def test_turn_hooks_patch_is_complete(self) -> None:
        text = (PATCHES / "effectworker-harness-turn-hooks.diff").read_text(encoding="utf-8")
        self.assertIn("Effect.onExit", text)
        self.assertIn("HarnessTurnHooks.onTurnGateStart", text)
        self.assertIn("HarnessEffectWorkerGate", text)
        self.assertIn("settleHarnessBlockedTurn", text)
        self.assertNotIn("Effect.tapError(() =>", text)
        self.assertNotIn("effect.thread.id", text)

    def test_provider_patch_has_no_broken_diff_headers(self) -> None:
        text = (PATCHES / "effectworker-provider-turn-start.diff").read_text(encoding="utf-8")
        self.assertNotIn("EffectWorker.ts\n\n+++", text)


if __name__ == "__main__":
    unittest.main()