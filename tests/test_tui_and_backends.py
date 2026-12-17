"""Deterministic tests for Textual TUI, model discovery, cross-provider handoffs, and user installer."""

import importlib.util
import io
import json
import os
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from src.aethel.agent_service import run_turn, select_opencode_provider, settings
from src.aethel.backends import AGY_EFFORTS, NativeCLI
from src.aethel.codex import Codex
from src.aethel.installer import install, status, uninstall
from src.aethel.learning import Learning
from src.aethel.model_inventory import codex_models
from src.aethel.sessions import Sessions
from src.aethel.state import State
from src.aethel.wsl_backends import WslAntigravity, WslOpenCode, check_backend_isolation

HAS_TEXTUAL = importlib.util.find_spec("textual") is not None


SAMPLE_CODEX_MODELS = [
    {
        "id": "gpt-6.3-astra",
        "model": "gpt-6.3-astra",
        "displayName": "GPT-6.3-Astra",
        "description": "Most capable model.",
        "supportedReasoningEfforts": [
            {"reasoningEffort": eff} for eff in ("low", "medium", "high", "xhigh", "max", "ultra", "persistent")
        ],
        "defaultReasoningEffort": "low",
        "inputModalities": ["text", "image", "audio"],
        "isDefault": True,
    },
    {
        "id": "gpt-6.2-sol",
        "model": "gpt-6.2-sol",
        "displayName": "GPT-6.2-Sol",
        "description": "Fast, go-to model.",
        "supportedReasoningEfforts": [
            {"reasoningEffort": eff} for eff in ("low", "medium", "high", "xhigh", "max", "ultra")
        ],
        "defaultReasoningEffort": "low",
        "inputModalities": ["text", "image"],
        "isDefault": False,
    },
]


class _FakeProc:
    def __init__(self, lines):
        self.stdin = io.BytesIO()
        self.stdout = io.BytesIO(b"".join((json.dumps(line) + "\n").encode() for line in lines))

    def wait(self, timeout=None):
        return 0

    def kill(self):
        return None


class ModelDiscoveryAndBackendTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.state = State(self.root / "state")

    def test_codex_models_parses_all_models_and_distinguishes_verification(self):
        lines = [
            {"id": 1, "result": {"codexHome": "/home/example/.codex"}},
            {"method": "configWarning", "params": {}},
            {"id": 2, "result": {"data": SAMPLE_CODEX_MODELS}},
        ]
        cache = self.root / "cache" / "codex.json"
        # The fake transport still requires a staged file, including on cache hits.
        (self.root / "codex").touch()
        for attribute, value in (("ROOT", self.root), ("LINUX_CODEX", "codex"),
                                 ("wsl_command", lambda argv: argv)):
            self.enterContext(patch("src.aethel.model_inventory." + attribute, value))
        with patch("src.aethel.model_inventory.subprocess.Popen", return_value=_FakeProc(lines)):
            inv = codex_models(cache_path=cache, use_cache=True)
        self.assertEqual(inv["source"], "wsl_codex_app_server")
        self.assertFalse(inv["cached"])
        self.assertEqual(len(inv["models"]), 2)
        astra, sol = inv["models"]
        self.assertEqual(astra["availability"], "account_available")
        self.assertFalse(astra["live_verified"])
        self.assertIn("ultra", astra["efforts"])
        self.assertIn("persistent", astra["efforts"])
        self.assertEqual(sol["availability"], "prior_live_verification")
        self.assertTrue(sol["live_verified"])
        self.assertEqual(sol["verified_efforts"], ["medium"])
        # Second call hits local metadata cache without spawning Popen.
        with patch("src.aethel.model_inventory.subprocess.Popen", side_effect=AssertionError("should use cache")):
            cached = codex_models(cache_path=cache, use_cache=True)
        self.assertTrue(cached["cached"])
        self.assertEqual(len(cached["models"]), 2)

    def test_codex_accepts_extended_reasoning_efforts(self):
        for effort in ("max", "ultra", "persistent"):
            cmd = Codex("codex", model="gpt-6.3-astra", effort=effort).command(Path.cwd(), "execution")
            self.assertIn(f'model_reasoning_effort="{effort}"', cmd)

    def test_antigravity_and_opencode_detailed_discovery_and_billing_guards(self):
        agy = NativeCLI("antigravity", "agy")
        with patch("src.aethel.wsl_backends.backend_proof_ready", return_value=False), \
             patch("src.aethel.provider_cache.peek_status", return_value=None), \
             patch.object(agy, "invoke", return_value=(0, "gemini-4-hydrogen-high\tGemini 4 Hydrogen (High)\n")):
            inv = agy.models(detailed=True, use_cache=False)
        self.assertEqual(inv["models"][0]["efforts"], list(AGY_EFFORTS))
        self.assertEqual(inv["models"][0]["availability"], "host_account_discovered")
        self.assertFalse(inv["models"][0]["executable"])

        oc = NativeCLI("opencode", "opencode")
        verbose_out = (
            "opencode/big-pickle\n"
            + json.dumps({"name": "Big Pickle", "cost": {"input": 0, "output": 0}, "variants": {"low": {}, "high": {}}, "capabilities": {"reasoning": True}})
            + "\nnvidia/llama\n"
            + json.dumps({"name": "Llama", "cost": {"input": 1, "output": 2}, "variants": {}})
            + "\n"
        )
        auth_out = "•  Nvidia api\n1 credentials\n"
        with patch.object(oc, "invoke", side_effect=lambda args, **kw: (0, verbose_out) if "models" in args else (0, auth_out)):
            inv = oc.models(detailed=True)
        by_id = {m["id"]: m for m in inv["models"]}
        self.assertEqual(by_id["opencode/big-pickle"]["availability"], "free_catalog")
        self.assertFalse(by_id["opencode/big-pickle"]["executable"])
        self.assertEqual(by_id["opencode/big-pickle"]["efforts"], ["low", "high"])
        self.assertEqual(by_id["nvidia/llama"]["availability"], "metered_api_unapproved")
        self.assertEqual(oc.arguments(Path("."), "task", "opencode/big-pickle", "high", supported_efforts=["low", "high"])[-4:], ["--variant", "high", "--", "task"])

        with patch.object(NativeCLI, "auth", return_value={"status": "configured", "providers": [{"name": "Nvidia", "provider_id": "nvidia", "kind": "api", "billing": "metered_api"}]}):
            with self.assertRaisesRegex(ValueError, "metered API"):
                select_opencode_provider(self.state, "nvidia")
            res = select_opencode_provider(self.state, "opencode")
            self.assertEqual(res["opencode_provider"], "opencode")
            self.assertEqual(settings(self.state)["opencode_provider"], "opencode")

    def test_antigravity_and_opencode_wsl_runners_fail_closed_without_proof(self):
        with patch("src.aethel.wsl_backends.linux_location", return_value=None):
            for name in ("antigravity", "opencode"):
                report = check_backend_isolation(name)
                self.assertEqual(report["status"], "linux_binary_missing")
                self.assertFalse(report["live_enabled"])
        with patch("src.aethel.wsl_backends.backend_proof_ready", return_value=False):
            self.assertEqual(WslAntigravity("gemini-4-hydrogen-medium").execute(self.root, "execution", "hi", 30, lambda: False)["status"], "sandbox_error")
            self.assertEqual(WslOpenCode("opencode/big-pickle").execute(self.root, "execution", "hi", 30, lambda: False)["status"], "sandbox_error")


class CrossProviderContinuationTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.state = State(self.root / "state")
        self.workspace = self.root / "proj"
        self.workspace.mkdir()

    def test_portable_session_switches_backends_and_preserves_memory_and_feedback(self):
        self.state.put_memory("alpha", "semantic", "Importer checks integer totals", "user", "verified test", status="verified")
        captured_prompts = []

        class FakeCodex:
            def __init__(self, model=None, effort=None, on_event=None):
                pass

            def execute(self, workspace, profile, prompt, timeout, cancelled):
                captured_prompts.append(("codex", prompt))
                return {"provider": "codex", "backend": "codex", "model": "gpt-6.2-sol", "reasoning_effort": "medium",
                        "status": "completed", "answer": "Codex traced importer.py", "session_id": "codex-native-1", "sessions": 1}

        class FakeAgy:
            def __init__(self, model=None, effort=None, on_event=None):
                pass

            def execute(self, workspace, profile, prompt, timeout, cancelled):
                captured_prompts.append(("antigravity", prompt))
                return {"provider": "antigravity", "backend": "antigravity", "model": "gemini-4-hydrogen-medium",
                        "reasoning_effort": "medium", "status": "completed", "answer": "Antigravity continued review",
                        "session_id": "agy-native-9", "sessions": 1}

        cfg = self.state.root / "providers.toml"
        cfg.write_text('backend = "codex"\nenabled = ["codex", "antigravity"]\n', encoding="utf-8")

        with patch("src.aethel.agent_service.proof_ready", return_value=True), \
             patch("src.aethel.agent_service.WslCodex", FakeCodex):
            r1 = run_turn(self.state, "alpha", "Trace importer validation", workspace=self.workspace, backend="codex")

        Learning(self.state, "alpha").record(r1["id"], "feedback", "user", "review",
                                             {"verdict": "partial", "cause": "context", "note": "Check edge cases"})
        sid = r1["aethel_session_id"]

        with patch("src.aethel.agent_service.backend_proof_ready", return_value=True), \
             patch("src.aethel.agent_service.backend_credential_isolated", return_value=True), \
             patch("src.aethel.agent_service.wsl_auth_status", return_value="signed_in"), \
             patch("src.aethel.agent_service.DAILY_BACKENDS", {"codex", "antigravity"}), \
             patch("src.aethel.agent_service.WslAntigravity", FakeAgy), \
             patch.object(NativeCLI, "models", return_value={"source": "native_cli", "models": [{"id": "gemini-4-hydrogen-medium", "efforts": ["medium"]}]}):
            r2 = run_turn(self.state, "alpha", "Verify duplicate handling", backend="antigravity", session=sid)

        self.assertEqual(r2["aethel_session_id"], sid)
        self.assertEqual(r2["backend"], "antigravity")
        self.assertIn("Codex traced importer.py", captured_prompts[1][1])
        self.assertIn("Check edge cases", captured_prompts[1][1])
        self.assertNotIn("codex-native-1", captured_prompts[1][1])
        preview = Sessions(self.state, "alpha").handoff_preview(sid, target_backend="opencode")
        self.assertEqual(preview["total_turns"], 2)
        self.assertEqual(preview["last_backend"], "antigravity")


class InstallerTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.localappdata = self.root / "localappdata"
        self.posix_home = self.root / "home"
        self.checkout = self.root / "checkout"
        self.checkout.mkdir()
        (self.checkout / "aethel.py").write_text("# entry", encoding="utf-8")

    def test_reversible_user_install_status_and_conflict_safety(self):
        dry = install(dry_run=True, localappdata=self.localappdata, posix_home=self.posix_home, checkout=self.checkout)
        self.assertTrue(dry["dry_run"])
        self.assertFalse((self.localappdata / "Aethel/bin/aethel.cmd").exists())

        res = install(dry_run=False, localappdata=self.localappdata, posix_home=self.posix_home, checkout=self.checkout)
        self.assertTrue(res["status"]["posix"]["installed"])
        if os.name == "nt":
            self.assertTrue(res["status"]["windows"]["installed"])
        # Idempotent re-install succeeds
        install(dry_run=False, localappdata=self.localappdata, posix_home=self.posix_home, checkout=self.checkout)

        # Uninstall removes only Aethel-owned launchers
        un = uninstall(dry_run=False, localappdata=self.localappdata, posix_home=self.posix_home)
        self.assertFalse((self.posix_home / ".local/bin/aethel").exists())
        self.assertTrue(any(a["action"] == "removed" for a in un["actions"]))

        # Unrelated file at target is never overwritten or deleted
        target = self.posix_home / ".local/bin/aethel"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("#!/bin/sh\necho third-party\n", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "unrelated"):
            install(localappdata=self.localappdata, posix_home=self.posix_home, checkout=self.checkout)
        with self.assertRaisesRegex(ValueError, "unrelated"):
            uninstall(localappdata=self.localappdata, posix_home=self.posix_home)
        st = status(localappdata=self.localappdata, posix_home=self.posix_home, checkout=self.checkout)
        self.assertTrue(st["posix"]["exists_unmanaged"])


def _cleanup_temp_dir(tmp: tempfile.TemporaryDirectory) -> None:
    """Windows CI sometimes keeps state.sqlite open briefly after async TUI tests."""
    import gc
    import shutil

    gc.collect()
    for _ in range(8):
        try:
            tmp.cleanup()
            return
        except PermissionError:
            time.sleep(0.15)
    shutil.rmtree(tmp.name, ignore_errors=True)


@unittest.skipUnless(HAS_TEXTUAL, "textual not installed")
class TextualTuiTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(_cleanup_temp_dir, tmp)
        self.root = Path(tmp.name)
        self.state = State(self.root / "state")
        self.workspace = self.root / "workspace"
        self.workspace.mkdir()
        mgr = Sessions(self.state, "demo")
        sid = mgr.create(self.workspace, "Audit memory retrieval and portable handoffs")
        rep = {
            "aethel_session_id": sid,
            "backend": "codex",
            "model": "gpt-6.2-sol",
            "reasoning_effort": "medium",
            "objective": "Audit memory retrieval",
            "answer": "Verified `State.memory` uses FTS5 and `Sessions.handoff` redacts history.",
            "adapter": "seed",
            "usage": {"input_tokens": 1200, "cached_input_tokens": 400, "output_tokens": 95},
            "duration_seconds": 3.4,
        }
        self.state.start_run("run_seed_1", "demo", rep)
        self.state.finish_run("run_seed_1", "completed", rep)
        self.session_id = sid

    async def test_short_opencode_turns_render_and_persist(self):
        from xml.etree import ElementTree

        from src.aethel.agent_events import AgentEvents
        from src.aethel.tui import AethelApp, AssistantEntry

        replies = (("Yes",), ("Hello!",), ("I can ", "help."), ())
        answers = ("Yes", "Hello!", "I can help.", "Final only")
        fixtures = iter(zip(replies, answers, strict=True))

        def run_fixture(state, project, task, **kwargs):
            chunks, answer = next(fixtures)
            collector = AgentEvents("opencode", kwargs["on_event"])
            for chunk in chunks:
                collector.feed(json.dumps({"type": "text", "part": {"text": chunk}}))
            collector.feed(json.dumps({"type": "step_finish", "part": {"reason": "stop"}}))
            native = collector.result(0)
            if chunks:
                self.assertEqual(native["answer"], answer)
            run_id = f"fixture-{task}"
            report = dict(native, id=run_id, project=project, objective=task, answer=answer, status="completed",
                          aethel_session_id=self.session_id, backend="opencode", timings={"schema": 2})
            state.start_run(run_id, project, report)
            state.finish_run(run_id, "completed", report)
            return report

        with patch.object(NativeCLI, "models", return_value={"models": []}), \
             patch("src.aethel.wsl_backends.wsl_batch_auth", return_value={}), \
             patch("src.aethel.tui.run_turn", side_effect=run_fixture):
            app = AethelApp(self.state, "demo", self.workspace, backend="opencode")
            async with app.run_test(size=(120, 36)) as pilot:
                for i, expected in enumerate(answers):
                    with self.subTest(answer=expected):
                        app._submit_prompt(str(i))
                        for _ in range(20):
                            await pilot.pause(0.05)
                            rows = self.state.runs("demo", f"fixture-{i}")
                            if rows and rows[0]["timings"].get("end_to_end_ui_ms") is not None:
                                break
                        entry = list(app.query(AssistantEntry))[-1]
                        entry._timer_flush_markdown()
                        self.assertTrue(entry.query_one("#entry-body").display)
                        screenshot = ElementTree.fromstring(app.export_screenshot())
                        rendered = [item.text.replace("\u00a0", " ")
                                    for item in screenshot.iter("{http://www.w3.org/2000/svg}text") if item.text]
                        self.assertTrue(any(expected in line for line in rendered), f"Missing on screen: {expected}")
                        saved = State(self.state.root).runs("demo", f"fixture-{i}")[0]
                        self.assertEqual(saved["answer"], expected)
                        timing = saved["timings"]
                        self.assertLessEqual(timing["first_visible_text_offset_ms"], timing["end_to_end_ui_ms"])

    async def test_tui_layout_autocomplete_modals_streaming_and_cancel(self):
        from src.aethel.tui import (
            AethelApp,
            AssistantEntry,
            ModelPickerModal,
            ProviderPickerModal,
            ReasoningPickerModal,
            SessionBrowserModal,
            SessionSidebar,
            SlashAutocomplete,
        )

        codex_inv = {
            "source": "wsl_codex_app_server",
            "cached": False,
            "models": [
                {
                    "id": "gpt-6.3-astra",
                    "name": "GPT-6.3-Astra",
                    "description": "Most capable model.",
                    "efforts": ["low", "medium", "high", "xhigh", "max", "ultra", "persistent"],
                    "default_effort": "low",
                    "availability": "account_available",
                    "live_verified": False,
                    "verified_efforts": [],
                },
                {
                    "id": "gpt-6.2-sol",
                    "name": "GPT-6.2-Sol",
                    "description": "Fast, go-to model.",
                    "efforts": ["low", "medium", "high", "xhigh", "max", "ultra"],
                    "default_effort": "low",
                    "availability": "prior_live_verification",
                    "live_verified": True,
                    "verified_efforts": ["medium"],
                },
            ],
        }
        oc_inv = {
            "source": "native_cli_verbose",
            "models": [
                {"id": f"zenmux/model-{i}", "name": f"Model {i}", "efforts": ["low", "high"], "availability": "metered_api_unapproved"}
                for i in range(150)
            ] + [{"id": "opencode/big-pickle", "name": "Big Pickle", "efforts": [], "availability": "free_catalog"}],
        }

        def fake_models(self, **kwargs):
            if self.name == "codex":
                return codex_inv
            if self.name == "antigravity":
                return {"source": "native_cli", "models": [{"id": "gemini-4-hydrogen-medium", "name": "Gemini 4 Hydrogen (Medium)", "efforts": list(AGY_EFFORTS), "availability": "host_account_discovered"}]}
            return oc_inv

        def fake_run_turn(state, project, task, **kwargs):
            on_event = kwargs.get("on_event")
            on_started = kwargs.get("on_run_started")
            rid = "run_live_mock"
            if "cancel_me" in task:
                state.start_run(rid, project, {"id": rid, "provider": "codex"})
                if on_started:
                    on_started(rid)
                for _ in range(30):
                    if state.cancelled(rid):
                        break
                    time.sleep(0.05)
                state.finish_run(rid, "cancelled", {"id": rid, "status": "cancelled"})
                return {"id": rid, "status": "cancelled", "aethel_session_id": self.session_id, "duration_seconds": 0.2}
            if on_started:
                on_started(rid)
            if on_event:
                on_event({"type": "progress", "name": "thread.started"})
                on_event({"type": "tool", "name": "command_execution", "failed": False})
                on_event({"type": "message", "text": "## Streaming Summary\n\n- Verified **terminal-native** TUI\n- Preserved `seed` adapter"})
            return {
                "id": rid,
                "status": "completed",
                "aethel_session_id": self.session_id,
                "answer": "## Streaming Summary\n\n- Verified **terminal-native** TUI\n- Preserved `seed` adapter",
                "usage": {"input_tokens": 900, "cached_input_tokens": 300, "output_tokens": 42},
                "duration_seconds": 0.15,
            }

        with patch("src.aethel.provider_cache.status_cache_path", side_effect=lambda *_: self.root / "cache" / "providers-status.json"), \
             patch("src.aethel.provider_cache.model_cache_path", side_effect=lambda b, *_: self.root / "cache" / f"{b}-models.json"), \
             patch("src.aethel.wsl_backends.wsl_batch_auth", return_value={"codex": {"status": "chatgpt_file_login_ready"}, "antigravity": {"status": "isolated_login_required"}, "opencode": {"status": "no_wsl_credentials"}}), \
             patch.object(NativeCLI, "models", fake_models), \
             patch.object(NativeCLI, "auth", return_value={"status": "chatgpt_file_login_ready"}), \
             patch.object(NativeCLI, "version", return_value="0.177.1"), \
             patch.object(NativeCLI, "usage", return_value={"status": "unavailable"}), \
             patch("src.aethel.wsl_backends.wsl_auth_status", return_value="isolated_login_required"), \
             patch("src.aethel.tui.proof_ready", return_value=True), \
             patch("src.aethel.tui.run_turn", side_effect=fake_run_turn):
            app = AethelApp(self.state, "demo", self.workspace, backend="codex", session=self.session_id)
            async with app.run_test(size=(120, 36)) as pilot:
                await pilot.pause(0.1)
                self.assertEqual(app.theme, "ansi-dark")
                # Sidebar is hidden by default per Pi/OpenCode minimalism
                self.assertFalse(app.query_one("#session-sidebar", SessionSidebar).display)

                # Responsive resize at 80 and 160 columns
                await pilot.resize_terminal(80, 26)
                await pilot.pause(0.05)
                self.assertFalse(app.query_one("#session-sidebar", SessionSidebar).display)
                await pilot.resize_terminal(160, 40)
                await pilot.pause(0.05)
                await pilot.resize_terminal(120, 36)
                await pilot.pause(0.05)

                # Slash autocomplete appears when typing /mo
                composer = app.query_one("#composer")
                composer.text = "/mo"
                await pilot.pause(0.05)
                popup = app.query_one("#slash-autocomplete", SlashAutocomplete)
                self.assertTrue(popup.display)
                composer.text = ""
                await pilot.pause(0.05)
                self.assertFalse(popup.display)

                # Compact Model picker modal + 'f1' details toggle + search
                await pilot.press("f3")
                await pilot.pause(0.1)
                self.assertIsInstance(app.screen, ModelPickerModal)
                self.assertFalse(app.screen.query_one("#overlay-detail").display)
                await pilot.press("f1")
                await pilot.pause(0.05)
                self.assertTrue(app.screen.query_one("#overlay-detail").display)
                app.screen.query_one("#overlay-search").value = "astra"
                await pilot.pause(0.25)
                await pilot.press("enter")
                await pilot.pause(0.25)
                self.assertEqual(app.model, "gpt-6.3-astra")

                # Reasoning picker modal
                await pilot.press("f4")
                await pilot.pause(0.1)
                self.assertIsInstance(app.screen, ReasoningPickerModal)
                await pilot.press("down", "down", "enter")
                await pilot.pause(0.1)
                self.assertEqual(app.effort, "high")

                # Provider picker & 150-model OpenCode scalability
                await pilot.press("f2")
                await pilot.pause(0.1)
                self.assertIsInstance(app.screen, ProviderPickerModal)
                await pilot.press("escape")
                await pilot.pause(0.1)

                await pilot.press("f5")
                await pilot.pause(0.1)
                self.assertIsInstance(app.screen, SessionBrowserModal)
                await pilot.press("escape")
                await pilot.pause(0.1)

                # Multiline prompt + streaming response + inline tool activity
                composer.focus()
                composer.text = "Line 1"
                await pilot.press("shift+enter")
                self.assertIn("\n", composer.text)
                composer.text = "Inspect streaming Markdown and tool activity"
                await pilot.pause(0.05)
                await pilot.press("enter")
                await pilot.pause(0.3)
                entries = list(app.query(AssistantEntry))
                self.assertGreaterEqual(len(entries), 2)
                self.assertEqual(entries[-1]._status, "completed")
                self.assertTrue(any("command_execution" in item[0] for item in entries[-1]._activity))

                # Submit slow prompt and cancel with Ctrl+C (when nothing is selected)
                composer.text = "cancel_me long running task"
                await pilot.press("enter")
                await pilot.pause(0.15)
                await pilot.press("ctrl+c")
                deadline = time.monotonic() + 4.0
                last_status = ""
                while time.monotonic() < deadline:
                    entries = list(app.query(AssistantEntry))
                    last_status = entries[-1]._status if entries else ""
                    if last_status == "cancelled" and not app._turn_active:
                        break
                    await pilot.pause(0.1)
                entries = list(app.query(AssistantEntry))
                self.assertEqual(
                    entries[-1]._status,
                    "cancelled",
                    f"expected cancelled entry, got {last_status!r} turn_active={app._turn_active}",
                )

    def test_clipboard_selection_shortcuts_and_modal_escape(self):
        if not HAS_TEXTUAL:
            self.skipTest("textual not installed")
        import asyncio
        from src.aethel.tui import AethelApp, ModelPickerModal, PromptComposer

        clip_store = {"text": ""}

        def fake_write(val):
            clip_store["text"] = val
            return True

        def fake_read():
            return clip_store["text"]

        def fake_run_turn(_state, _project, task, **kwargs):
            deadline = time.monotonic() + 2.0
            while time.monotonic() < deadline:
                time.sleep(0.05)
            return {
                "id": "r-slow", "aethel_session_id": self.session_id, "backend": "codex",
                "model": "gpt-6.2-sol", "status": "completed", "answer": "done", "duration_seconds": 0.1,
            }

        async def _run():
            with patch("src.aethel.provider_cache.status_cache_path", side_effect=lambda *_: self.root / "cache" / "providers-status.json"), \
                 patch("src.aethel.provider_cache.model_cache_path", side_effect=lambda b, *_: self.root / "cache" / f"{b}-models.json"), \
                 patch("src.aethel.wsl_backends.wsl_batch_auth", return_value={"codex": {"status": "chatgpt_file_login_ready"}, "antigravity": {"status": "isolated_login_required"}, "opencode": {"status": "no_wsl_credentials"}}), \
                 patch("src.aethel.clipboard.write_text", side_effect=fake_write), \
                 patch("src.aethel.clipboard.read_text", side_effect=fake_read), \
                 patch.object(NativeCLI, "models", return_value={"source": "cache", "cached": True, "models": [{"id": "gpt-6.2-sol", "name": "Sol", "efforts": ["medium"], "default_effort": "medium", "availability": "prior_live_verification"}]}), \
                 patch("src.aethel.tui.proof_ready", return_value=True), \
                 patch("src.aethel.tui.run_turn", side_effect=fake_run_turn):
                app = AethelApp(self.state, "demo", self.workspace, backend="codex", session=self.session_id)
                async with app.run_test(size=(120, 36)) as pilot:
                    await pilot.pause(0.05)
                    composer = app.query_one("#composer", PromptComposer)
                    composer.focus()
                    composer.text = "Hello αβγ world"
                    await pilot.press("ctrl+a")
                    self.assertEqual(composer.selected_text, "Hello αβγ world")
                    await pilot.press("ctrl+c")
                    self.assertEqual(clip_store["text"], "Hello αβγ world")

                    # Cut selected text removes it cleanly
                    await pilot.press("ctrl+x")
                    self.assertEqual(composer.text, "")
                    self.assertEqual(clip_store["text"], "Hello αβγ world")

                    # Paste multiline Unicode without auto-submitting
                    clip_store["text"] = "line 1 🚀\nline 2"
                    await pilot.press("ctrl+v")
                    await pilot.pause(0.05)
                    self.assertEqual(composer.text, "line 1 🚀\nline 2")
                    self.assertFalse(app._turn_active)

                    # Ctrl+Shift+V paste also preserves text cleanly without submitting
                    composer.text = ""
                    await pilot.press("ctrl+shift+v")
                    self.assertEqual(composer.text, "line 1 🚀\nline 2")
                    composer.text = ""

                    # Start active turn, copy composer selection via Ctrl+C (must NOT cancel turn!)
                    composer.text = "keep_running"
                    await pilot.press("enter")
                    await pilot.pause(0.08)
                    self.assertTrue(app._turn_active)
                    composer.text = "copy_while_running"
                    await pilot.press("ctrl+a")
                    await pilot.press("ctrl+c")
                    self.assertEqual(clip_store["text"], "copy_while_running")
                    self.assertTrue(app._turn_active)

                    # Screen transcript selection via Ctrl+C copies without canceling turn
                    composer.text = ""
                    with patch.object(app.screen, "get_selected_text", return_value="Transcript snippet"):
                        await pilot.press("ctrl+c")
                    self.assertEqual(clip_store["text"], "Transcript snippet")
                    self.assertTrue(app._turn_active)

                    # Escape closes modal without canceling running turn
                    await pilot.press("f3")
                    await pilot.pause(0.05)
                    self.assertIsInstance(app.screen, ModelPickerModal)
                    await pilot.press("escape")
                    await pilot.pause(0.05)
                    self.assertNotIsInstance(app.screen, ModelPickerModal)
                    self.assertTrue(app._turn_active)

                    # Ctrl+Q exits cleanly
                    await pilot.press("ctrl+q")

        asyncio.run(_run())

    def test_nonblocking_pickers_and_no_silent_fallback(self):
        if not HAS_TEXTUAL:
            self.skipTest("textual not installed")
        import asyncio
        from src.aethel import provider_cache
        from src.aethel.tui import AethelApp, AssistantEntry, ProviderPickerModal

        with patch("src.aethel.provider_cache.status_cache_path", side_effect=lambda *_: self.root / "cache" / "providers-status.json"), \
             patch("src.aethel.provider_cache.model_cache_path", side_effect=lambda b, *_: self.root / "cache" / f"{b}-models.json"):
            provider_cache.invalidate()
            self.addCleanup(provider_cache.invalidate)
            provider_cache.put_cached_status("codex", {"backend": "codex", "live_enabled": True, "wsl_auth_status": "chatgpt_file_login_ready", "version": "0.177.1", "model_provider": "openai", "default_quota_group": "chatgpt"})
            provider_cache.put_cached_status("antigravity", {"backend": "antigravity", "live_enabled": False, "wsl_auth_status": "isolated_login_required", "version": "1.5.29", "model_provider": "google", "default_quota_group": "google-antigravity", "blocker": "Isolated login required"})
            provider_cache.put_cached_models("codex", {"source": "cache", "discovered_at": time.time(), "models": [{"id": "gpt-6.2-sol", "name": "Sol", "efforts": ["medium"], "default_effort": "medium", "availability": "prior_live_verification"}]})

            calls = []

            def slow_run_turn(_state, _project, task, **kwargs):
                calls.append(kwargs.get("backend"))
                raise ValueError("Antigravity requires an isolated WSL headless login")

            async def _run():
                with patch("src.aethel.wsl_backends.wsl_batch_auth", side_effect=lambda: (time.sleep(0.6), {"codex": {"status": "chatgpt_file_login_ready"}, "antigravity": {"status": "isolated_login_required"}, "opencode": {"status": "no_wsl_credentials"}})[1]), \
                     patch("src.aethel.wsl_backends.wsl_auth_status", side_effect=lambda _name: (time.sleep(0.6), "isolated_login_required")[1]), \
                     patch.object(NativeCLI, "models", return_value={"source": "cache", "discovered_at": time.time(), "models": []}), \
                     patch("src.aethel.tui.proof_ready", return_value=True), \
                     patch("src.aethel.tui.run_turn", side_effect=slow_run_turn):
                    app = AethelApp(self.state, "demo", self.workspace, backend="antigravity", session=self.session_id)
                    async with app.run_test(size=(120, 36)) as pilot:
                        await pilot.pause(0.05)
                        t0 = time.monotonic()
                        await pilot.press("f2")
                        elapsed = time.monotonic() - t0
                        self.assertLess(elapsed, 0.45)
                        self.assertIsInstance(app.screen, ProviderPickerModal)
                        await pilot.press("escape")
                        await pilot.pause(0.05)

                        # Submit blocked Antigravity turn: must stay 'antigravity', never fall back to Codex.
                        composer = app.query_one("#composer")
                        composer.focus()
                        composer.text = "hi"
                        await pilot.press("enter")
                        await pilot.pause(0.15)
                        self.assertEqual(app.backend, "antigravity")
                        self.assertEqual(calls, ["antigravity"])
                        entries = list(app.query(AssistantEntry))
                        self.assertEqual(entries[-1]._status, "blocked")
                        self.assertEqual(entries[-1]._backend, "antigravity")

            asyncio.run(_run())


class PerformanceDiagnosticsAndContextTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.state = State(self.root / "state")
        self.workspace = self.root / "ws"
        self.workspace.mkdir()

    def test_provider_cache_single_flight_and_opencode_free_tier_ready(self):
        from src.aethel import provider_cache
        from src.aethel.agent_service import _backend_ready

        provider_cache.invalidate()
        counter = {"n": 0}
        barrier = threading.Barrier(3)

        def loader():
            counter["n"] += 1
            time.sleep(0.05)
            return {"ok": True}

        out = []

        def worker():
            barrier.wait()
            out.append(provider_cache.single_flight("test-key", loader))

        threads = [threading.Thread(target=worker) for _ in range(3)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(counter["n"], 1)
        self.assertEqual(out, [{"ok": True}] * 3)

        res = select_opencode_provider(self.state, "opencode")
        self.assertEqual(res["billing"], "free_tier")
        self.assertIn("opencode", res["enabled"])
        with patch("src.aethel.agent_service.backend_proof_ready", return_value=True):
            self.assertTrue(_backend_ready("opencode", settings(self.state)))

    @patch("src.aethel.agent_service.DAILY_BACKENDS", {"codex", "opencode"})
    def test_conversational_turns_use_workspace_free_provider_only(self):
        from src.aethel import agent_service

        (self.state.root / "providers.toml").write_text(
            'backend = "opencode"\n'
            'enabled = ["opencode"]\n'
            'allowed_opencode_providers = ["opencode"]\n'
            '[model]\n'
            'opencode = "opencode/big-pickle"\n',
            encoding="utf-8",
        )
        providers = []

        class FakeProvider:
            def __init__(self, model, effort=None, on_event=None, *, allowed_providers=()):
                self.workspace_free = False
                providers.append(self)

        def fake_run(_state, _project, workspace, profile, task, timeout, adapter, routes, skills,
                     memory, *, provider, aethel_session_id=None, **kwargs):
            return {"status": "completed", "answer": "ok", "id": "run",
                    "aethel_session_id": aethel_session_id, "timings": {}}

        inventory = {"source": "native_cli", "models": [
            {"id": "opencode/big-pickle", "efforts": [], "availability": "free_catalog"},
        ]}
        with patch.object(agent_service, "_backend_ready", return_value=True), \
             patch.object(NativeCLI, "models", return_value=inventory), \
             patch.object(agent_service, "WslOpenCode", FakeProvider), \
             patch.object(agent_service, "run", side_effect=fake_run):
            first = agent_service.run_turn(self.state, "alpha", "hi", workspace=self.workspace)
            self.assertTrue(providers[-1].workspace_free)
            agent_service.run_turn(self.state, "alpha", "thanks", session=first["aethel_session_id"])
            self.assertTrue(providers[-1].workspace_free)
            agent_service.run_turn(self.state, "alpha", "Trace importer validation",
                                   session=first["aethel_session_id"])
            self.assertFalse(providers[-1].workspace_free)

    def test_incremental_delta_streaming_timings_and_context_optimization(self):
        from src.aethel.agent_events import AgentEvents
        from src.aethel.context import assemble, greeting_prompt, is_conversational_task, is_workspace_free_greeting
        from src.aethel.runtime import run as runtime_run

        # 1. Incremental deltas stream BEFORE DONE and still redact split secrets
        deltas = []
        collector = AgentEvents("antigravity", deltas.append)
        collector.feed(json.dumps({"event": "step_update", "step_update": {"step_type": "agent_response", "step_index": 0, "state": "ACTIVE", "text_delta": "Hello world "}}))
        collector.feed(json.dumps({"event": "step_update", "step_update": {"step_type": "agent_response", "step_index": 0, "state": "ACTIVE", "text_delta": "from Aethel "}}))
        self.assertEqual(len(deltas), 2)
        self.assertTrue(all(d.get("delta") for d in deltas))

        codex_deltas = []
        cd = AgentEvents("codex", codex_deltas.append)
        cd.feed(json.dumps({"method": "item/agentMessage/delta", "params": {"delta": "One two "}}))
        cd.feed(json.dumps({"method": "item/agentMessage/delta", "params": {"delta": "three "}}))
        self.assertEqual(len(codex_deltas), 2)
        cd.feed(json.dumps({"method": "turn/completed", "params": {"turn": {"status": "completed"}}}))
        self.assertEqual(cd.result(0)["answer"], "One two three ")

        # 2. Relevance-aware context omits unrelated memory & skips greetings
        self.state.put_memory("p", "semantic", "SQLite FTS schema detail", "user", "verified", status="verified")
        self.assertTrue(is_conversational_task("hi"))
        self.assertFalse(is_conversational_task("Check state.py FTS schema"))
        p_hi, s_hi = assemble("hi", self.state, "p", {}, (), True, {"session_id": "s1", "history": []}, native_continuation=True)
        self.assertEqual(s_hi, [])
        self.assertEqual(p_hi, greeting_prompt("hi"))
        self.assertLess(len(p_hi), 300)

        # A handoff must not pull repository or roadmap context into consecutive greetings.
        p_thanks, s_thanks = assemble("thanks", self.state, "p", {}, (), True,
                                      {"session_id": "s1", "workspace": str(self.root), "history": []})
        self.assertEqual((p_thanks, s_thanks), (greeting_prompt("thanks"), []))
        self.assertTrue(is_workspace_free_greeting(p_hi))
        self.assertTrue(is_workspace_free_greeting(p_thanks))

        # A subsequent substantive turn returns to the normal staged-snapshot path.
        p_next, s_next = assemble("Trace importer validation", self.state, "p", {}, (), True,
                                  {"session_id": "s1", "history": []})
        self.assertTrue(p_next.startswith("Follow the user's task"))
        self.assertIn("previous_session_reference", p_next)
        self.assertIn("handoff", {key for source in s_next for key in source})
        self.assertFalse(is_workspace_free_greeting(p_next))

        p_tech, s_tech = assemble("Explain unrelated Kubernetes yaml deploy", self.state, "p", {}, (), True, None)
        self.assertEqual(s_tech, [])

        class _FakeProvider:
            def execute(self, workspace, profile, prompt, timeout, cancelled):
                return {"status": "completed", "answer": "ok", "sessions": 1, "timings": {"cli_spawn_ms": 2.5}}

        rep = runtime_run(self.state, "p", self.root, "execution", "hi", 30, "seed", {}, (), True, provider=_FakeProvider(), quiet=True)
        self.assertIn("context_assembly_ms", rep["timings"])
        timings = rep["timings"]
        self.assertIsNone(timings["orchestration_overhead_ms"])
        self.assertIsNone(timings["provider_dispatch_to_completion_ms"])
        self.assertEqual(rep["duration_seconds"], timings["submit_to_report_ms"] / 1000)
        self.assertEqual(self.state.runs("p", rep["id"])[0]["timings"], timings)
        self.assertIn("total_prompt_chars", rep["context_breakdown"])

    def test_opencode_text_tail_and_native_observation_span(self):
        from src.aethel.agent_events import AgentEvents

        seen = []
        collector = AgentEvents("opencode", seen.append)
        for chunk in ("A key: Bear", "er sk-abcdefghijklmnopqrst"):
            collector.feed(json.dumps({"type": "text", "part": {"text": chunk}}))
        collector.feed(json.dumps({"type": "step_finish", "part": {"reason": "stop"}}))
        result = collector.result(0)
        self.assertEqual(result["status"], "completed")
        self.assertIn("[redacted]", result["answer"])
        self.assertNotIn("sk-", json.dumps(seen))
        self.assertGreaterEqual(result["timings"]["native_text_span_ms"], 0)

        one = AgentEvents("opencode")
        one.feed(json.dumps({"type": "text", "part": {"text": "Yes"}}))
        one.feed(json.dumps({"type": "step_finish", "part": {"reason": "stop"}}))
        self.assertEqual(one.result(0)["timings"]["native_text_span_ms"], 0)


class HardeningAuditTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.state = State(self.root / "state")
        self.workspace = self.root / "ws"
        self.workspace.mkdir()

    def test_persistent_codex_no_duplicate_after_dispatch_invalidation_and_idle_reap(self):
        from src.aethel.wsl_codex import PersistentWslCodex

        # 1. Crash AFTER 'dispatched' MUST NOT fall back to WslCodex (prevents double model execution)
        class _FakeProcAfterDispatch:
            def __init__(self):
                import queue
                self.rows = queue.Queue()
                self.stdin = self
                self.stdout = self
                self._poll = None

            def write(self, data):
                request = json.loads(data)
                if request["mode"] == "turn":
                    self.rows.put(json.dumps({"kind": "ready", "id": request["id"]}).encode())
                elif request["mode"] == "go":
                    self.rows.put(b'{"kind":"dispatched","id":"abc"}\n')
                    self.rows.put(self.final_row)

            final_row = b""

            def readline(self):
                return self.rows.get(timeout=2)

            def flush(self):
                pass

            def close(self):
                pass

            def poll(self):
                return self._poll

            def wait(self, timeout=None):
                self._poll = 1
                return 1

        ctrl = PersistentWslCodex(idle_ttl=60.0)
        with patch("src.aethel.wsl_codex.proof_ready", return_value=True), \
             patch("src.aethel.wsl_codex.subprocess.Popen", return_value=_FakeProcAfterDispatch()), \
             patch("src.aethel.wsl_codex.WslCodex.execute") as fallback_mock:
            rep = ctrl.execute_turn(self.workspace, "execution", "hi", 30, lambda: False,
                                    model="gpt-6.2-sol", effort="medium", on_event=None)
            self.assertEqual(rep["status"], "provider_error")
            self.assertEqual(rep["sessions"], 1)
            self.assertFalse(fallback_mock.called)

        # 2. Crash BEFORE 'dispatched' falls back cleanly once
        class _FakeProcBeforeDispatch(_FakeProcAfterDispatch):
            def write(self, data):
                self.rows.put(b"")

        ctrl2 = PersistentWslCodex(idle_ttl=60.0)
        with patch("src.aethel.wsl_codex.proof_ready", return_value=True), \
             patch("src.aethel.wsl_codex.subprocess.Popen", return_value=_FakeProcBeforeDispatch()), \
             patch("src.aethel.wsl_codex.WslCodex.execute", return_value={"status": "completed", "sessions": 1}) as fallback_mock:
            rep2 = ctrl2.execute_turn(self.workspace, "execution", "hi", 30, lambda: False,
                                      model="gpt-6.2-sol", effort="medium", on_event=None)
            self.assertEqual(rep2["status"], "completed")
            self.assertEqual(fallback_mock.call_count, 1)

        # 3. Scope/config/model invalidation + idle reaper timer
        class _FakeProcAlive(_FakeProcAfterDispatch):
            final_row = b'{"kind":"report","data":{"status":"completed","sessions":1}}\n'

            def __init__(self):
                super().__init__()
                self.closed = False

            def poll(self):
                return 0 if self.closed else None

            def wait(self, timeout=None):
                self.closed = True
                return 0

        fake_alive = _FakeProcAlive()
        ctrl3 = PersistentWslCodex(idle_ttl=0.05)
        self.addCleanup(ctrl3.close)
        with patch("src.aethel.wsl_codex.proof_ready", return_value=True), \
             patch("src.aethel.wsl_codex.subprocess.Popen", return_value=fake_alive):
            ctrl3.scope("proj", self.workspace, "s1", config_sig="sig-a")
            rep3 = ctrl3.execute_turn(self.workspace, "execution", "hi", 30, lambda: False,
                                      model="gpt-6.2-sol", effort="medium", on_event=None)
            self.assertEqual(rep3["status"], "completed")
            self.assertTrue(ctrl3.has_active_thread(self.workspace, "gpt-6.2-sol", "medium", scope_key="sig-a"))
            self.assertFalse(ctrl3.has_active_thread(self.workspace, "gpt-6.2-sol", "medium", scope_key="sig-b"))
            self.assertFalse(ctrl3.has_active_thread(self.workspace, "gpt-6.3-astra", "medium", scope_key="sig-a"))
            time.sleep(1.25)
            self.assertIsNone(ctrl3._process)

    def test_persistent_codex_startup_timeout_never_releases_turn(self):
        from src.aethel.wsl_codex import PersistentWslCodex

        clock = [100.0]
        requests = []
        proc = MagicMock()
        proc.poll.return_value = None

        def write(data):
            request = json.loads(data)
            requests.append(request["mode"])
            if request["mode"] == "turn":
                clock[0] += 121

        proc.stdin.write.side_effect = write

        def read():
            # The worker acknowledges cancellation when the controller posts the stop file.
            deadline = time.perf_counter() + 2
            while not any((self.root / "control").iterdir()) and time.perf_counter() < deadline:
                time.sleep(0.001)
            return b""

        proc.stdout.readline.side_effect = read
        controller = PersistentWslCodex(allow_fallback=False)
        with patch("src.aethel.wsl_codex.proof_ready", return_value=True), \
             patch("src.aethel.wsl_codex.subprocess.Popen", return_value=proc), \
             patch("src.aethel.wsl_codex.CONTROL", self.root / "control"), \
             patch("src.aethel.wsl_codex.time.monotonic", side_effect=lambda: clock[0]):
            result = controller.execute_turn(self.workspace, "execution", "hi", 90, lambda: False,
                                             model="gpt-6.2-sol", effort="medium", on_event=None)
        self.assertEqual((result["status"], result["sessions"]), ("timeout", 0))
        self.assertEqual(requests, ["turn", "close"])

    def test_persistent_codex_ready_worker_gets_full_turn_deadline(self):
        import queue
        from src.aethel.wsl_codex import PersistentWslCodex

        clock = [100.0]
        requests = []
        rows = queue.Queue()
        proc = MagicMock()
        proc.poll.return_value = None
        proc.stdout.readline.side_effect = lambda: rows.get(timeout=2)

        def write(data):
            request = json.loads(data)
            requests.append(request)
            if request["mode"] == "turn":
                clock[0] += 110
                rows.put(json.dumps({"kind": "ready", "id": request["id"]}).encode())
            elif request["mode"] == "go":
                clock[0] += 89
                rows.put(b'{"kind":"report","data":{"status":"completed","sessions":1}}\n')

        proc.stdin.write.side_effect = write
        controller = PersistentWslCodex(allow_fallback=False)
        self.addCleanup(controller.close)
        with patch("src.aethel.wsl_codex.proof_ready", return_value=True), \
             patch("src.aethel.wsl_codex.subprocess.Popen", return_value=proc), \
             patch("src.aethel.wsl_codex.CONTROL", self.root / "control"), \
             patch("src.aethel.wsl_codex.time.monotonic", side_effect=lambda: clock[0]):
            result = controller.execute_turn(self.workspace, "execution", "hi", 90, lambda: False,
                                             model="gpt-6.2-sol", effort="medium", on_event=None)
        self.assertEqual((result["status"], result["sessions"]), ("completed", 1))
        self.assertEqual(requests[0]["timeout"], 90)
        self.assertEqual(requests[1], {"mode": "go", "id": requests[0]["id"]})
        self.assertEqual(result["timings"]["host_startup_ms"], 110000)

    def test_provider_cache_atomic_and_symlink_safe_and_split_secret_streaming(self):
        from src.aethel import provider_cache
        from src.aethel.agent_events import AgentEvents

        # Atomic JSON write & symlink rejection
        cache_dir = self.root / "cache"
        target = provider_cache.model_cache_path("codex", cache_dir)
        provider_cache.put_cached_models("codex", {"models": [{"id": "gpt-6.2-sol"}]}, cache_dir=cache_dir)
        self.assertTrue(target.is_file())
        if hasattr(os, "symlink"):
            try:
                other = self.root / "outside.json"
                other.write_text('{"poison":true}', encoding="utf-8")
                target.unlink()
                target.symlink_to(other)
                self.assertIsNone(provider_cache._read_json(target))
            except OSError:
                pass  # Windows unprivileged symlink creation may be disabled

        # Fragmented split-secret redaction across codex delta chunks
        seen = []
        ev = AgentEvents("codex", seen.append)
        for chunk in ("Here is api ", "key=supersecret_xyz99 and Bear", "er sk-abcdefgh", "ijklmnop"):
            ev.feed(json.dumps({"method": "item/agentMessage/delta", "params": {"delta": chunk}}))
        ev.feed(json.dumps({"method": "turn/completed", "params": {"turn": {"status": "completed"}}}))
        res = ev.result(0)
        self.assertNotIn("supersecret_xyz99", res["answer"])
        self.assertNotIn("sk-abcdefghijklmnop", res["answer"])
        for emitted in seen:
            if emitted.get("type") == "message":
                self.assertNotIn("supersecret", emitted.get("text", ""))
                self.assertNotIn("sk-abcd", emitted.get("text", ""))

    def test_fresh_session_welcome_wordmark_and_post_finish_timer_race(self):
        if not HAS_TEXTUAL:
            self.skipTest("textual not installed")
        import asyncio
        from src.aethel.tui import AethelApp, AssistantEntry

        def fake_run_turn(state, project, task, **kwargs):
            return {
                "id": "r-welcome",
                "aethel_session_id": Sessions(state, project).create(self.workspace, task),
                "backend": "codex",
                "model": "gpt-6.2-sol",
                "status": "completed",
                "answer": "Hello!",
                "duration_seconds": 0.05,
            }

        async def _run():
            with patch("src.aethel.provider_cache.status_cache_path", side_effect=lambda *_: self.root / "cache" / "providers-status.json"), \
                 patch("src.aethel.provider_cache.model_cache_path", side_effect=lambda b, *_: self.root / "cache" / f"{b}-models.json"), \
                 patch("src.aethel.wsl_backends.wsl_batch_auth", return_value={"codex": {"status": "chatgpt_file_login_ready"}}), \
                 patch.object(NativeCLI, "models", return_value={"source": "cache", "models": [{"id": "gpt-6.2-sol", "efforts": ["medium"], "availability": "prior_live_verification"}]}), \
                 patch("src.aethel.tui.proof_ready", return_value=True), \
                 patch("src.aethel.tui.run_turn", side_effect=fake_run_turn):
                # 1. Fresh session renders welcome wordmark
                app = AethelApp(self.state, "demo", self.workspace, backend="codex", session=None)
                async with app.run_test(size=(120, 36)) as pilot:
                    await pilot.pause(0.05)
                    banners = list(app.query("#welcome-banner"))
                    self.assertEqual(len(banners), 1)
                    # Verify stale render timer after finish() does not overwrite empty body
                    entry = AssistantEntry(backend="codex", model="gpt-6.2-sol")
                    await app.query_one("#transcript").mount(entry)
                    entry._pending_render = True
                    entry.finish(status="completed")
                    entry._timer_flush_markdown()
                    self.assertFalse(entry.query_one("#entry-body").display)

                    # Submitting first prompt naturally removes welcome wordmark
                    composer = app.query_one("#composer")
                    composer.focus()
                    composer.text = "hi"
                    await pilot.press("enter")
                    await pilot.pause(0.15)
                    self.assertEqual(len(app.query("#welcome-banner")), 0)

        asyncio.run(_run())

    def test_antigravity_stays_blocked_when_same_uid_isolation_unverified(self):
        from src.aethel.agent_service import _backend_ready
        from src.aethel.smoke_plan import smoke_plan

        with patch("src.aethel.wsl_backends.backend_proof_ready", return_value=True), \
             patch("src.aethel.wsl_backends.backend_credential_isolated", return_value=False), \
             patch("src.aethel.wsl_backends.wsl_auth_status", return_value="signed_in"), \
             patch("src.aethel.agent_service.backend_proof_ready", return_value=True), \
             patch("src.aethel.agent_service.backend_credential_isolated", return_value=False), \
             patch("src.aethel.agent_service.wsl_auth_status", return_value="signed_in"):
            cap = NativeCLI("antigravity").capabilities(include_wsl_auth=True, config={"allowed_opencode_providers": []})
            self.assertFalse(cap["live_enabled"])
            self.assertIn("same-UID", cap["blocker"])
            self.assertFalse(_backend_ready("antigravity", {"enabled": ["codex", "antigravity"]}))
            self.assertIsNotNone(smoke_plan("antigravity")["blocker"])
            with self.assertRaisesRegex(ValueError, "same-UID"):
                run_turn(self.state, "demo", "hi", workspace=self.workspace, backend="antigravity")

    def test_persistent_opencode_acp_controller_wire_redaction_and_scope_switching(self):
        import io
        from src.aethel.agent_events import AgentEvents
        from src.aethel.wsl_backends import PersistentWslOpenCode

        # 1. AgentEvents parses OpenCode ACP session/update chunks & split secrets + stopReason
        seen = []
        ev = AgentEvents("opencode", seen.append)
        for text in ("Hello ", "api ", "key=supersecret99", " from ACP"):
            ev.feed(json.dumps({
                "jsonrpc": "2.0", "method": "session/update",
                "params": {"sessionId": "acp-s1", "update": {
                    "sessionUpdate": "agent_message_chunk",
                    "content": {"type": "text", "text": text},
                }},
            }))
        ev.feed(json.dumps({
            "jsonrpc": "2.0", "method": "session/update",
            "params": {"sessionId": "acp-s1", "update": {
                "sessionUpdate": "tool_call_update", "title": "read", "status": "completed",
            }},
        }))
        ev.feed(json.dumps({
            "result": {"stopReason": "end_turn", "usage": {"inputTokens": 42, "outputTokens": 7, "totalTokens": 49}},
        }))
        res = ev.result(0)
        self.assertEqual(res["status"], "completed")
        self.assertEqual(res["session_id"], "acp-s1")
        self.assertNotIn("supersecret99", res["answer"])
        self.assertIn("from ACP", res["answer"])
        self.assertEqual(res["usage"], {"input_tokens": 42, "output_tokens": 7, "total_tokens": 49})
        self.assertEqual(res["items"], {"read": 1})

        # 2. PersistentWslOpenCode never retries after 'dispatched' ack, and falls back only before dispatch
        class _FakeProc:
            def __init__(self, lines):
                self.stdin = io.BytesIO()
                self.stdout = io.BytesIO(lines)
                self._poll = None

            def poll(self):
                return self._poll

            def wait(self, timeout=None):
                self._poll = 1
                return 1

        ctrl = PersistentWslOpenCode(idle_ttl=60.0)
        with patch("src.aethel.wsl_backends.backend_proof_ready", return_value=True), \
             patch("src.aethel.wsl_backends.subprocess.Popen", return_value=_FakeProc(b'{"kind":"dispatched","id":"1"}\n')), \
             patch("src.aethel.wsl_backends.WslOpenCode.execute") as fallback:
            rep = ctrl.execute_turn(self.workspace, "execution", "hi", 30, lambda: False,
                                    model="opencode/big-pickle", effort=None, on_event=None,
                                    allowed_providers=["opencode"], workspace_free=True)
            self.assertEqual(rep["status"], "provider_error")
            self.assertEqual(rep["sessions"], 1)
            self.assertFalse(fallback.called)

        ctrl2 = PersistentWslOpenCode(idle_ttl=60.0)
        with patch("src.aethel.wsl_backends.backend_proof_ready", return_value=True), \
             patch("src.aethel.wsl_backends.subprocess.Popen", return_value=_FakeProc(b"")), \
             patch("src.aethel.wsl_backends.WslOpenCode.execute", return_value={"status": "completed", "sessions": 1}) as fallback:
            rep2 = ctrl2.execute_turn(self.workspace, "execution", "hi", 30, lambda: False,
                                      model="opencode/big-pickle", effort=None, on_event=None,
                                      allowed_providers=["opencode"], workspace_free=True)
            self.assertEqual(rep2["status"], "completed")
            self.assertEqual(fallback.call_count, 1)

        # 3. Switching from workspace_free greeting -> repo task invalidates warm continuation
        class _AliveProc(_FakeProc):
            def __init__(self):
                super().__init__(b'{"kind":"dispatched","id":"1"}\n{"kind":"report","data":{"status":"completed","sessions":1}}\n')
                self.closed = False

            def poll(self):
                return 0 if self.closed else None

            def wait(self, timeout=None):
                self.closed = True
                return 0

        ctrl3 = PersistentWslOpenCode(idle_ttl=0.05)
        self.addCleanup(ctrl3.close)
        with patch("src.aethel.wsl_backends.backend_proof_ready", return_value=True), \
             patch("src.aethel.wsl_backends.subprocess.Popen", return_value=_AliveProc()):
            ctrl3.scope("proj", self.workspace, "s1", config_sig="sig-1")
            ctrl3.execute_turn(self.workspace, "execution", "hi", 30, lambda: False,
                               model="opencode/big-pickle", effort=None, on_event=None,
                               allowed_providers=["opencode"], workspace_free=True)
            self.assertTrue(ctrl3.has_active_thread(self.workspace, "opencode/big-pickle", None, scope_key="sig-1", workspace_free=True))
            self.assertFalse(ctrl3.has_active_thread(self.workspace, "opencode/big-pickle", None, scope_key="sig-1", workspace_free=False))
            time.sleep(1.25)
            self.assertIsNone(ctrl3._process)

    def test_persistent_opencode_strict_acp_and_deadline_enforcement(self):
        from src.aethel.wsl_backends import PersistentWslOpenCode

        class _FailProc:
            stdin = io.BytesIO()
            stdout = io.BytesIO(b"")
            def poll(self): return 1
            def terminate(self): pass
            def kill(self): pass
            def wait(self, timeout=None): return 1

        # 1. allow_fallback=False blocks one-shot fallback on pre-dispatch failure
        strict = PersistentWslOpenCode(idle_ttl=60.0, allow_fallback=False)
        with patch("src.aethel.wsl_backends.backend_proof_ready", return_value=True), \
             patch("src.aethel.wsl_backends.subprocess.Popen", return_value=_FailProc()), \
             patch("src.aethel.wsl_backends.WslOpenCode.execute") as fallback:
            rep = strict.execute_turn(self.workspace, "execution", "hi", 30, lambda: False,
                                      model="opencode/big-pickle", effort=None, on_event=None,
                                      allowed_providers=["opencode"], workspace_free=True)
            self.assertEqual(rep["status"], "provider_error")
            self.assertEqual(rep["sessions"], 0)
            self.assertFalse(fallback.called)

        # 2. Expired deadline before dispatch refuses to spawn or fall back
        expired = PersistentWslOpenCode(idle_ttl=60.0, allow_fallback=True)
        with patch("src.aethel.wsl_backends.backend_proof_ready", return_value=True), \
             patch("src.aethel.wsl_backends.subprocess.Popen") as popen_mock, \
             patch("src.aethel.wsl_backends.WslOpenCode.execute") as fallback:
            rep2 = expired.execute_turn(self.workspace, "execution", "hi", 0, lambda: False,
                                        model="opencode/big-pickle", effort=None, on_event=None,
                                        allowed_providers=["opencode"], workspace_free=True)
            self.assertEqual(rep2["status"], "timeout")
            self.assertEqual(rep2["sessions"], 0)
            self.assertFalse(popen_mock.called)
            self.assertFalse(fallback.called)

    def test_persistent_codex_strict_deadline_and_repl_path(self):
        from src.aethel.agent_service import run_turn
        from src.aethel.interactive import Terminal
        from src.aethel.runtime import run as runtime_run
        from src.aethel.wsl_codex import PersistentWslCodex

        class _FailProc:
            stdin = io.BytesIO()
            stdout = io.BytesIO(b"")
            def poll(self): return 1
            def terminate(self): pass
            def kill(self): pass
            def wait(self, timeout=None): return 1

        # 1. PersistentWslCodex(allow_fallback=False) refuses one-shot fallback
        strict_cx = PersistentWslCodex(idle_ttl=60.0, allow_fallback=False)
        with patch("src.aethel.wsl_codex.proof_ready", return_value=True), \
             patch("src.aethel.wsl_codex.subprocess.Popen", return_value=_FailProc()), \
             patch("src.aethel.wsl_codex.WslCodex.execute") as fallback:
            rep = strict_cx.execute_turn(self.workspace, "execution", "hi", 30, lambda: False,
                                         model="gpt-6.2-sol", effort="medium", on_event=None)
            self.assertEqual(rep["status"], "provider_error")
            self.assertEqual(rep["sessions"], 0)
            self.assertFalse(fallback.called)

        # 2. run_turn(..., require_persistent=True) rejects obsolete one-shot fallback
        with self.assertRaises(ValueError):
            run_turn(self.state, "default", "hi", backend="codex", workspace=self.workspace,
                     persistent_codex=None, require_persistent=True)

        # 3. REPL Terminal.task() passes PersistentWslCodex into run_turn
        term = Terminal(self.state, "default", self.workspace, backend="codex")
        try:
            with patch("src.aethel.interactive.run_turn", return_value={"id": "r1", "status": "completed", "aethel_session_id": "s1", "answer": "ok"}) as rt:
                term.task("hi")
                self.assertIs(rt.call_args.kwargs.get("persistent_codex"), term._persistent_codex)
        finally:
            term.close()

        # 4. runtime.run() refuses to invoke provider when remaining budget < 2.0s
        called = {"count": 0}
        class _DummyProvider:
            def execute(self, *args, **kwargs):
                called["count"] += 1
                return {"status": "completed", "sessions": 1}
        out = runtime_run(
            self.state, "default", self.workspace, "execution", "hi", 10, "seed", {},
            provider=_DummyProvider(), pre_timings={"submitted_at": time.monotonic() - 9.0},
        )
        self.assertEqual(out["status"], "timeout")
        self.assertEqual(out["sessions"], 0)
        self.assertEqual(called["count"], 0)
