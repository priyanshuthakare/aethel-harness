"""Model-free deterministic performance benchmarks (cold vs warm) and live A/B plan builder.

Measures Aethel orchestration overhead strictly without calling any live model.
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import sys
import tempfile
import time
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.aethel import provider_cache
from src.aethel.agent_events import AgentEvents
from src.aethel.backends import NativeCLI
from src.aethel.context import assemble, measure_breakdown
from src.aethel.registry import Registry
from src.aethel.runtime import run as runtime_run
from src.aethel.sessions import Sessions
from src.aethel.context import greeting_prompt
from src.aethel.state import State


def _ms(start: float) -> float:
    return round((time.monotonic() - start) * 1000, 3)


def bench_ui_and_cache() -> dict:
    """Measure cold (disk) vs warm (in-memory) UI picker open & provider switch."""
    try:
        from src.aethel.tui import AethelApp, ModelPickerModal, ProviderPickerModal
    except ImportError:
        return {"skipped": "textual not installed"}

    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        state = State(root / "state")
        ws = root / "ws"
        ws.mkdir()
        (root / "state" / "providers.toml").write_text('backend = "codex"\nenabled = ["codex", "antigravity", "opencode"]\n', encoding="utf-8")

        fake_models = {
            "source": "benchmark_fixture",
            "cached": False,
            "discovered_at": time.time(),
            "models": [
                {"id": "gpt-6.2-sol", "name": "GPT-6.2-Sol", "efforts": ["low", "medium", "high"],
                 "default_effort": "medium", "availability": "prior_live_verification", "verified_efforts": ["medium"]},
                *[
                    {"id": f"opencode/model-{i}", "name": f"Model {i}", "provider_id": "opencode",
                     "efforts": ["low", "high"], "default_effort": "low", "availability": "free_catalog"}
                    for i in range(150)
                ],
            ],
        }
        with patch("src.aethel.provider_cache.status_cache_path", side_effect=lambda *_: root / "cache" / "providers-status.json"), \
             patch("src.aethel.provider_cache.model_cache_path", side_effect=lambda b, *_: root / "cache" / f"{b}-models.json"):
            provider_cache.put_cached_status("codex", {"backend": "codex", "live_enabled": True, "wsl_auth_status": "chatgpt_file_login_ready", "version": "0.177.1", "model_provider": "openai", "default_quota_group": "chatgpt"})
            provider_cache.put_cached_status("antigravity", {"backend": "antigravity", "live_enabled": True, "wsl_auth_status": "signed_in", "version": "1.5.29", "model_provider": "google", "default_quota_group": "google-antigravity"})
            provider_cache.put_cached_status("opencode", {"backend": "opencode", "live_enabled": True, "wsl_auth_status": "no_wsl_credentials", "version": "1.19.6", "model_provider": "selected_per_model", "default_quota_group": "free"})
            provider_cache.put_cached_models("codex", fake_models)

            results = {}

            async def _measure():
                with patch.object(NativeCLI, "models", return_value=fake_models), \
                     patch.object(NativeCLI, "auth", return_value={"status": "chatgpt_file_login_ready"}), \
                     patch("src.aethel.wsl_backends.wsl_batch_auth", return_value={"codex": {"status": "chatgpt_file_login_ready"}, "antigravity": {"status": "signed_in"}, "opencode": {"status": "no_wsl_credentials"}}), \
                     patch("src.aethel.wsl_backends.wsl_auth_status", return_value="signed_in"), \
                     patch("src.aethel.wsl_backends.backend_proof_ready", return_value=True), \
                     patch("src.aethel.wsl_codex.proof_ready", return_value=True), \
                     patch("src.aethel.tui.proof_ready", return_value=True):
                    app = AethelApp(state, "bench", ws, backend="codex")
                    async with app.run_test(size=(120, 36)) as pilot:
                        await pilot.pause(0.05)
                        t0 = time.monotonic()
                        app.action_pick_provider()
                        results["provider_picker_sync_push_ms"] = _ms(t0)
                        await pilot.pause(0.01)
                        results["provider_picker_open_cached_ms"] = _ms(t0)
                        await pilot.press("escape")
                        await pilot.pause(0.01)

                        t0 = time.monotonic()
                        app._switch_backend("antigravity")
                        results["provider_switch_ms"] = _ms(t0)

                        t0 = time.monotonic()
                        app.action_pick_model()
                        results["model_picker_sync_push_ms"] = _ms(t0)
                        await pilot.pause(0.01)
                        results["model_picker_open_151_models_ms"] = _ms(t0)
                        await pilot.press("escape")
                        await pilot.pause(0.01)

            asyncio.run(_measure())
            provider_cache.invalidate()
        return results


def bench_context_and_events() -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        state = State(root / "state")
        state.put_memory("bench", "semantic", "Importer validates integer totals before persistence", "user", "verified", status="verified")
        adapter, routes = Registry(state).selected("bench")

        t0 = time.monotonic()
        handoff = {"session_id": "bench-session", "workspace": str(ROOT),
                   "history": [{"request": "previous turn", "reported_progress": "fixture"}]}
        p_greet, s_greet = assemble("hi", state, "bench", routes, (), True, handoff)
        greet_cold_ms = _ms(t0)

        t0 = time.monotonic()
        p_greet2, _ = assemble("hi", state, "bench", routes, (), True, None)
        greet_warm_ms = _ms(t0)

        t0 = time.monotonic()
        p_tech, s_tech = assemble("Trace how the importer validates integer totals in code", state, "bench", routes, (), True, None)
        tech_ms = _ms(t0)

        bd_greet = measure_breakdown(p_greet, "hi", s_greet, workspace=ROOT)
        bd_tech = measure_breakdown(p_tech, "Trace how the importer validates integer totals in code", s_tech, workspace=ROOT)

        # Streaming delta parse benchmark (500 JSONL delta events).
        collector = AgentEvents("codex", lambda _ev: None)
        lines = [json.dumps({"method": "item/agentMessage/delta", "params": {"delta": f"word{i} "}}) for i in range(500)]
        t0 = time.monotonic()
        for line in lines:
            collector.feed(line)
        collector.flush_pending()
        stream_ms = _ms(t0)

        # Persistence + cancellation benchmark.
        class _FakeProvider:
            def execute(self, workspace, profile, prompt, timeout, cancelled):
                return {"status": "completed", "answer": "ok", "sessions": 1, "timings": {"cli_spawn_ms": 1.0}}

        t0 = time.monotonic()
        rep = runtime_run(state, "bench", ROOT, "execution", "hi", 30, adapter, routes, (), True, provider=_FakeProvider(), quiet=True)
        run_persist_ms = _ms(t0)

        t0 = time.monotonic()
        sess = Sessions(state, "bench")
        sid = sess.create(ROOT, "hi")
        sess.handoff_preview(sid, target_backend="antigravity")
        session_ms = _ms(t0)

        return {
            "context_greeting_cold_ms": greet_cold_ms,
            "context_greeting_warm_ms": greet_warm_ms,
            "context_technical_ms": tech_ms,
            "greeting_prompt_chars": len(p_greet),
            "greeting_breakdown": bd_greet,
            "technical_breakdown": bd_tech,
            "stream_parse_500_deltas_ms": stream_ms,
            "runtime_run_and_persist_ms": run_persist_ms,
            "runtime_timings_sample": rep.get("timings"),
            "session_create_and_handoff_ms": session_ms,
        }


def bench_workspace_copy() -> dict:
    import os

    if os.name == "nt":
        return {"skipped": "WSL POSIX runner benchmark measures /mnt/e -> /var/tmp copy_workspace and cached_runtime"}
    hermit_dir = str(ROOT / "integrations" / "hermit")
    if hermit_dir not in sys.path:
        sys.path.insert(0, hermit_dir)
    import shutil

    from opencode_runner import stage_opencode, stage_turn_workspace
    from runner_common import cached_runtime, copy_workspace
    from src.aethel.context import greeting_prompt
    from src.aethel.credential_check import NATIVE_RUNTIME
    from src.aethel.wsl_backends import BACKEND_PROOFS
 
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp)
        dst = base / "work"
        dst.mkdir()
        t0 = time.monotonic()
        count = copy_workspace(ROOT, dst, lambda: False)
        copy_ms = _ms(t0)

        empty = base / "greeting"
        empty.mkdir()
        t0 = time.monotonic()
        greeting_files, _ = stage_turn_workspace(
            {"workspace": str(ROOT), "prompt": greeting_prompt("hi")}, empty, lambda: False,
        )
        greeting_ms = _ms(t0)

        archive = ROOT / NATIVE_RUNTIME
        report = {}
        t0 = time.monotonic()
        cached_runtime(archive, base / "fb-existing", metrics=report)
        report["wall_ms"] = _ms(t0)
        cache_results = {"existing_cache": report}
        isolated_cache = base / "private-runtime"
        isolated_cache.mkdir(mode=0o700)
        with patch("runner_common._safe_private_cache_base", return_value=isolated_cache):
            for phase in ("cold", "warm"):
                metrics = {}
                t0 = time.monotonic()
                cached_runtime(archive, base / f"fb-{phase}", metrics=metrics)
                metrics["wall_ms"] = _ms(t0)
                cache_results[phase] = metrics

        binary = ROOT / "upstream/opencode-linux/bin/opencode"
        binary_results = {}
        if binary.is_file():
            proof_path = BACKEND_PROOFS["opencode"]
            proof = json.loads(proof_path.read_text(encoding="utf-8")).get("executable") if proof_path.is_file() else None
            if proof:
                t0 = time.monotonic()
                _, _, status = stage_opencode(binary, base, proof)
                binary_results["verified_executable_cache"] = {"ms": _ms(t0), "status": status}
            t0 = time.monotonic()
            shutil.copyfile(binary, base / "old-staged-binary")
            binary_results["uncached_binary_copy"] = {"ms": _ms(t0), "bytes": binary.stat().st_size}
    return {
        "workspace_copy_files": count, "workspace_copy_ms": copy_ms,
        "greeting_workspace": {"files": greeting_files, "ms": greeting_ms},
        "runtime_cache": cache_results, "opencode_binary": binary_results,
    }


def build_opencode_plan() -> dict:
    from src.aethel.wsl_backends import BACKEND_PROOFS, backend_credential_isolated

    if not backend_credential_isolated("opencode"):
        raise ValueError("Refresh the model-free OpenCode isolation proof before preparing a plan")
    proof = json.loads(BACKEND_PROOFS["opencode"].read_text(encoding="utf-8"))
    files = ("scripts/benchmark_perf.py", "src/aethel/tui.py", "src/aethel/runtime.py", "src/aethel/agent_service.py")
    payload = {
        "purpose": "opencode_oneshot_latency_and_final_render",
        "approval_required": True,
        "backend": "opencode",
        "native_version": "1.19.6",
        "model": "opencode/deepseek-v4.1-flash-free",
        "reasoning_variant": None,
        "quota_group": "opencode-zen-free",
        "credential_source": "empty_cli_home_no_provider_credentials",
        "catalog_preflight": "Confirm exact model and zero input/output prices from both pinned CLI catalogs",
        "profile": "plan",
        "task": "hi",
        "native_prompt": greeting_prompt("hi"),
        "project": "perf",
        "workspace": ".",
        "workspace_mode": "empty_greeting",
        "workspace_files": {},
        "session": "fresh_tui_without_handoff",
        "isolated_settings": {"backend": "opencode", "routing": "manual", "enabled": ["opencode"],
                              "allowed_opencode_providers": ["opencode"], "timeout": 45,
                              "model": {"opencode": "opencode/deepseek-v4.1-flash-free"}},
        "tools": "Verified one-shot Plan policy and an empty read-only workspace",
        "arms": {
            "A_native_windows": "Deferred. PATH OpenCode differs in version. A pinned Windows arm would require its own matched policy, launch timing and approval.",
            "B_native_wsl": "Measure the actual contained OpenCode CLI wall interval from arm C. This is a paired measurement within one dispatch.",
            "C_aethel_oneshot": "Submit hi once in a fresh Windows Textual session with the selected OpenCode model.",
            "D_warm_persistent": "Deferred until ACP has an independent permissions, quota and lifecycle proof.",
        },
        "maximum_acting_starts": 1,
        "maximum_editor_starts": 0,
        "maximum_concurrency": 1,
        "maximum_retries": 0,
        "runner_deadline_seconds": 45,
        "total_deadline_seconds": 75,
        "fallback": False,
        "external_writes": False,
        "learning": False,
        "promotion": False,
        "metrics": ["native_cli_wall_ms", "backend_wall_ms", "orchestration_overhead_ms",
                    "first_visible_text_offset_ms", "end_to_end_ui_ms", "observable_tool_counts", "usage", "lease_closure"],
        "sandbox_fingerprint": proof["fingerprint"],
        "native_executable_sha256": proof["executable"]["sha256"],
        "wsl_kernel": proof["kernel"],
        "host_inputs_sha256": {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest() for name in files},
    }
    digest = hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    payload["plan_sha256"] = digest
    out_path = ROOT / ".aethel" / "phase4-plans" / f"performance-opencode-{digest}.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(payload, indent=2) + "\n"
    try:
        with out_path.open("x", encoding="utf-8", newline="\n") as plan:
            plan.write(text)
    except FileExistsError:
        if out_path.read_text(encoding="utf-8") != text:
            raise ValueError("Existing performance plan content differs from its digest") from None
    return payload

def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan-opencode", action="store_true", help="Write an approval plan without dispatching")
    if parser.parse_args().plan_opencode:
        print(json.dumps(build_opencode_plan(), indent=2))
        return 0
    report = {
        "ui_and_cache": bench_ui_and_cache(),
        "context_events_persistence": bench_context_and_events(),
        "workspace_copy": bench_workspace_copy(),
        "model_starts": 0,
    }
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
