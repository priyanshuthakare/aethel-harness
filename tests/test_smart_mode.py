import json
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from src.aethel import provider_cache
from src.aethel.smart_mode import (
    AUTONOMOUS_MULTI_MODEL_ENABLED,
    CapabilityRegistry,
    PerformanceStats,
    classify_task,
    opaque_account_id,
    preview_route,
    select_execution_route,
    select_model,
)


class SmartModeTests(unittest.TestCase):
    def setUp(self):
        self.registry = CapabilityRegistry.from_local_state(
            codex_verified=True,
            opencode_verified=True,
            codex_models=(
                {"id": "gpt-6.2-sol", "supported_efforts": ["low", "medium", "high"], "verification": "prior_live_verification"},
                {"id": "gpt-6.3-astra", "supported_efforts": ["low", "medium", "high", "ultra"], "verification": "account_available", "supports_image": True},
                {"id": "gpt-unknown-reason"},
            ),
            codex_account="user@example.com",
            opencode_free_models=(
                "opencode/deepseek-v4.1-flash-free",
                "opencode/big-pickle",
            ),
            opencode_metered_models=("nvidia/llama-3.3-70b",),
        )

    def test_autonomous_multi_model_disabled_by_default(self):
        self.assertFalse(AUTONOMOUS_MULTI_MODEL_ENABLED)

    def test_opaque_account_id_never_exposes_raw_email(self):
        acct = opaque_account_id("secret-user@example.com")
        self.assertTrue(acct.startswith("acct-"))
        self.assertNotIn("secret-user", acct)

    def test_deterministic_task_classification(self):
        self.assertEqual(classify_task("hi"), "greeting")
        self.assertEqual(classify_task("Read runtime.py and summarize it"), "code_read")
        self.assertEqual(classify_task("Design an architecture plan for Phase 5"), "planning")
        self.assertEqual(classify_task("Implement a patch to add plan_digest"), "patch_generation")
        self.assertEqual(classify_task("Review this diff for security bugs"), "review")

    def test_strict_authorization_filters_exclude_blocked_and_metered(self):
        eligible = self.registry.eligible(enabled_backends=("codex", "opencode", "antigravity"))
        backends = {e.backend for e in eligible}
        models = {e.model for e in eligible}
        self.assertNotIn("antigravity", backends)
        self.assertNotIn("nvidia/llama-3.3-70b", models)
        self.assertIn("codex", backends)
        self.assertIn("opencode", backends)

    def test_modalities_and_unknown_reasoning_are_not_invented(self):
        # Vision task only accepts models where supports_image is explicitly True
        vis = select_model(self.registry, "Explain this screenshot", mode="smart", requires_image=True)
        self.assertEqual(vis.model, "gpt-6.3-astra")
        # Unknown reasoning model has efforts == "unknown" and rejects manual effort invention
        with self.assertRaises(ValueError):
            select_model(
                self.registry, "hi", mode="manual", manual_backend="codex",
                manual_model="gpt-unknown-reason", manual_effort="medium",
            )

    def test_routing_presets_and_explainable_selection(self):
        bal_greet = select_model(self.registry, "hi", mode="smart", preset="balanced")
        self.assertEqual(bal_greet.backend, "opencode")
        self.assertEqual(bal_greet.model, "opencode/deepseek-v4.1-flash-free")
        self.assertEqual(bal_greet.quota.quota_group_id, "opencode_free_tier")
        self.assertEqual(bal_greet.quota.remaining_quota, "unknown")
        self.assertIn("Smart(balanced)", bal_greet.reason)
        self.assertTrue(any("antigravity" in item[0] for item in bal_greet.excluded))

        bal_plan = select_model(self.registry, "Design a specification for Phase 5", mode="smart", preset="balanced")
        self.assertEqual(bal_plan.backend, "codex")
        self.assertEqual(bal_plan.effort, "medium")
        self.assertEqual(bal_plan.quota.quota_group_id, "chatgpt_subscription")
        self.assertEqual(bal_plan.quota.remaining_quota, "unknown")

        qual_patch = select_model(self.registry, "Implement a patch for smart_mode", mode="smart", preset="quality")
        self.assertEqual(qual_patch.backend, "codex")
        self.assertEqual(qual_patch.effort, "high")

        econ_plan = select_model(self.registry, "Design a specification", mode="smart", preset="economy")
        self.assertEqual(econ_plan.backend, "opencode")
        self.assertEqual(econ_plan.quota.billing_class, "free_tier")

    def test_non_blocking_cached_discovery_marks_stale(self):
        with tempfile.TemporaryDirectory() as td:
            cdir = Path(td) / "cache"
            provider_cache.put_cached_status("codex", {"authorized": True}, cache_dir=cdir)
            # Force stale timestamp
            sp = provider_cache.status_cache_path(cdir)
            data = json.loads(sp.read_text(encoding="utf-8"))
            data["codex"]["checked_at"] = 1.0
            sp.write_text(json.dumps(data), encoding="utf-8")
            with patch.dict(provider_cache._MEMORY_STATUS, {}, clear=True), \
                 patch("src.aethel.model_inventory.codex_models", side_effect=AssertionError("must not run sync discovery")):
                reg = CapabilityRegistry.from_cached_discovery(cache_dir=cdir)
            cx = next(e for e in reg.entries if e.backend == "codex")
            self.assertEqual(cx.provenance.freshness, "stale")

    def test_zero_quota_excludes_candidates_without_blocking_unknown_quota(self):
        exhausted = CapabilityRegistry(
            replace(entry, quota=replace(entry.quota, remaining_quota=0)) if entry.backend == "codex" else entry
            for entry in self.registry.entries
        )
        self.assertTrue(exhausted.eligible())
        self.assertTrue(all(entry.backend == "opencode" for entry in exhausted.eligible()))
        decision = select_model(exhausted, "Design a specification")
        self.assertEqual(decision.backend, "opencode")
        self.assertEqual(decision.quota.remaining_quota, "unknown")
        self.assertIn(("codex:gpt-6.2-sol", "known quota is 0"), decision.excluded)

        from src.aethel.state import State

        with tempfile.TemporaryDirectory() as root, \
             patch("src.aethel.wsl_codex.proof_ready", return_value=True), \
             patch.object(CapabilityRegistry, "from_cached_discovery", return_value=exhausted):
            state = State(root)
            result = preview_route("hi", state=state, execution_qualified=True)
            self.assertFalse(result["eligible"])
            self.assertIn("known quota is 0", result["reason"])
            with self.assertRaisesRegex(ValueError, "known quota is 0"):
                select_execution_route("hi", state=state, project="default", preset="balanced")

    def test_route_command_checks_the_same_proof_as_submission(self):
        import io
        from contextlib import redirect_stdout
        from src.aethel.interactive import Terminal
        from src.aethel.state import State

        with tempfile.TemporaryDirectory() as root, \
             patch("src.aethel.wsl_codex.proof_ready", return_value=False) as proof, \
             patch.object(CapabilityRegistry, "from_cached_discovery", return_value=self.registry), \
             patch("src.aethel.interactive.run_turn") as dispatch:
            term = Terminal(State(Path(root) / "state"), "default", Path(root))
            self.addCleanup(term.close)
            term.slash("/mode smart balanced")
            output = io.StringIO()
            with redirect_stdout(output):
                term.slash("/route hi")
            blocked = json.loads(output.getvalue())
            self.assertFalse(blocked["eligible"])
            with self.assertRaises(ValueError) as error:
                term.task("hi")
            self.assertEqual(blocked["reason"], str(error.exception))
            dispatch.assert_not_called()

            proof.return_value = True
            output = io.StringIO()
            with redirect_stdout(output):
                term.slash("/route hi")
            ready = json.loads(output.getvalue())
            self.assertTrue(ready["eligible"])
            self.assertEqual(ready["model"], "gpt-6.2-sol")
            dispatch.assert_not_called()

    def test_manual_route_preview_rejects_missing_backend_proof(self):
        from src.aethel.state import State

        with tempfile.TemporaryDirectory() as root, \
             patch("src.aethel.agent_service.backend_proof_ready", return_value=False):
            result = preview_route("hi", state=State(root), mode="manual", manual_backend="opencode",
                                   execution_qualified=True)
        self.assertFalse(result["eligible"])
        self.assertIn("'opencode' is not ready", result["reason"])

    def test_manual_mode_rejects_blocked_antigravity(self):
        with self.assertRaises(ValueError):
            select_model(
                self.registry,
                "hi",
                mode="manual",
                enabled_backends=("codex", "opencode", "antigravity"),
                manual_backend="antigravity",
                manual_model="gemini-4-hydrogen",
            )

    def test_performance_aware_ranking_and_execution_profile_filter(self):
        # Penalize a model with >=2 consecutive timeouts, ignore insufficient (<2) evidence
        perf_reg = CapabilityRegistry.from_local_state(
            codex_verified=True,
            opencode_verified=True,
            codex_models=({"id": "gpt-6.2-sol", "supported_efforts": ["low", "medium", "high"]},),
            opencode_free_models=("opencode/deepseek-v4.1-flash-free", "opencode/fast-healthy-free"),
            telemetry={
                ("opencode", "opencode/deepseek-v4.1-flash-free", "one_shot"): PerformanceStats(
                    "opencode", "opencode/deepseek-v4.1-flash-free", "one_shot",
                    sample_count=3, completion_count=0, timeout_count=3, median_latency_ms=None,
                ),
                ("opencode", "opencode/fast-healthy-free", "one_shot"): PerformanceStats(
                    "opencode", "opencode/fast-healthy-free", "one_shot",
                    sample_count=2, completion_count=2, timeout_count=0, median_latency_ms=4200.0,
                ),
            },
        )
        pick = select_model(perf_reg, "hi", mode="smart", preset="balanced")
        self.assertEqual(pick.model, "opencode/fast-healthy-free")
        self.assertIn("telemetry=2/2 ok", pick.reason)

    def test_real_run_store_scopes_telemetry_by_transport_and_workload(self):
        from src.aethel.smart_mode import collect_performance_telemetry
        from src.aethel.state import State

        with tempfile.TemporaryDirectory() as td:
            state = State(Path(td) / "state")
            for index, (objective, timings) in enumerate((
                ("Read state.py", {"warm_session": False}),
                ("Read state.py", {"native_cli_wall_ms": 230}),
                ("Design a specification", {"warm_session": True}),
                ("Read state.py", {}),
            )):
                run_id = str(index)
                report = {"backend": "codex", "model": "gpt-6.2-sol", "objective": objective,
                          "timings": timings, "duration_seconds": 1.0}
                state.start_run(run_id, "demo", report)
                state.finish_run(run_id, "completed", report)
            telemetry = collect_performance_telemetry(state, "demo", task_kind="code_read")
            self.assertEqual(telemetry[("codex", "gpt-6.2-sol", "persistent")].sample_count, 1)
            self.assertEqual(telemetry[("codex", "gpt-6.2-sol", "one_shot")].sample_count, 1)
            self.assertEqual(collect_performance_telemetry(state, "demo"), {})

    def test_repl_smart_commands_and_persistent_codex_wiring(self):
        import io
        from contextlib import redirect_stdout
        from src.aethel.interactive import Terminal
        from src.aethel.state import State

        with tempfile.TemporaryDirectory() as td:
            st = State(Path(td) / "state")
            term = Terminal(st, "default", Path(td))
            try:
                buf = io.StringIO()
                with redirect_stdout(buf):
                    term.slash("/mode smart economy")
                    term.slash("/route Summarize state.py")
                    term.slash("/capabilities codex")
                    term.slash("/quota")
                text = buf.getvalue()
                self.assertIn('"mode": "smart"', text)
                self.assertIn('"preset": "economy"', text)
                self.assertIn('"remaining_quota": "unknown"', text)
                self.assertIn('"autonomous_multi_model_enabled": false', text)
            finally:
                term.close()

    def test_repl_dispatches_one_qualified_turn_and_preserves_manual_selection(self):
        import io
        from contextlib import redirect_stdout
        from src.aethel.interactive import Terminal
        from src.aethel.state import State

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            terminal = Terminal(State(root / "state"), "default", root, backend="opencode")
            try:
                with patch("src.aethel.wsl_codex.proof_ready", return_value=True), \
                     patch("src.aethel.interactive.run_turn", return_value={"aethel_session_id": "portable"}) as run, \
                     redirect_stdout(io.StringIO()) as output:
                    terminal.slash("/mode smart economy")
                    terminal.task("Read the fixture")
                    self.assertEqual(run.call_count, 1)
                    self.assertEqual(run.call_args.kwargs["backend"], "codex")
                    self.assertEqual(run.call_args.kwargs["effort"], "medium")
                    self.assertTrue(run.call_args.kwargs["require_persistent"])
                    self.assertIn("qualified persistent route", output.getvalue())
                    terminal.slash("/mode manual")
                    terminal.task("Continue")
                    self.assertEqual(run.call_count, 2)
                    self.assertEqual(run.call_args.kwargs["backend"], "opencode")
                    self.assertEqual(run.call_args.kwargs["session"], "portable")
            finally:
                terminal.close()

    def test_tui_dispatches_the_smart_choice_without_changing_manual_backend(self):
        import asyncio
        try:
            from src.aethel.tui import AethelApp
        except ImportError:
            self.skipTest("textual not installed")
        from src.aethel.state import State

        async def check(app, dispatch):
            async with app.run_test(size=(120, 40)) as pilot:
                app._handle_slash("/mode smart balanced")
                app._submit_prompt("Read the fixture")
                for _ in range(30):
                    if not app._turn_active:
                        break
                    await pilot.pause(0.05)
                self.assertEqual(dispatch.call_count, 1)
                self.assertEqual(dispatch.call_args.kwargs["backend"], "codex")
                self.assertEqual(dispatch.call_args.kwargs["model"], "gpt-6.2-sol")
                self.assertTrue(dispatch.call_args.kwargs["require_persistent"])
                self.assertEqual(app.backend, "opencode")

        with tempfile.TemporaryDirectory() as td, \
             patch("src.aethel.wsl_codex.proof_ready", return_value=True), \
             patch("src.aethel.tui.AethelApp._warm_inventory"), \
             patch("src.aethel.tui.run_turn", return_value={"status": "completed", "answer": "fixture"}) as dispatch:
            root = Path(td)
            asyncio.run(check(AethelApp(State(root / "state"), "default", root, backend="opencode"), dispatch))

    def test_tui_smart_commands(self):
        import asyncio
        try:
            from src.aethel.tui import AethelApp
        except ImportError:
            self.skipTest("textual is not installed in this Python environment")
        from src.aethel.state import State

        with tempfile.TemporaryDirectory() as td:
            st = State(Path(td) / "state")
            app = AethelApp(st, "default", Path(td))

            async def _run():
                async with app.run_test(size=(120, 40)):
                    app._handle_slash("/mode smart quality")
                    app._handle_slash("/route Design Phase 5")
                    app._handle_slash("/capabilities opencode")
                    app._handle_slash("/quota")
                return app.routing_mode, app.routing_preset

            mode, preset = asyncio.run(_run())
            self.assertEqual(mode, "smart")
            self.assertEqual(preset, "quality")


if __name__ == "__main__":
    unittest.main()
