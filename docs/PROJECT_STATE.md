# Project state

## Harness validator and lesson loop, December 16, 2026

The owner approved the turn lifecycle: retrieve verified lessons, validate the finished turn, and keep a lesson only after a validator pass and an owner success mark. The desktop app is the primary surface. The written spec is waiting for review before implementation. See [the design](superpowers/specs/2026-12-16-harness-validator-loop-design.md). No live model session was started for this decision.

## Aethel-on-T3 planning, December 15, 2026

Approach **B′** (owner-approved): T3 Code as control plane; Aethel harness for admission, digests, and session controls; **T3 provider-native RuntimeMode** (user switches modes — not harness-capped); **no WSL turn-start gate**; **all T3 built-in providers**.

**Context, December 16, 2026:** desktop sessions use the local [context-mode](https://github.com/mksglu/context-mode) plugin 2.2.20 by default. Aethel injects that MCP server even when the harness flag is off, and the first session runs the plugin's own setup so hooks are installed. Aethel no longer stubs tool output or injects `aethel-context`. The context-mode gateway is not used. The older harness-owned stub and FTS helpers remain in the package for the earlier preview commands.

**T3 sandbox research** ([research note](superpowers/research/2026-12-15-t3-sandbox-and-providers.md)): T3 has no first-party OS sandbox. Isolation is provider-native via `RuntimeMode` → adapter `sandboxPolicy`. Built-ins: codex, claudeAgent, cursor, fx, opencode, antigravity, kiro, pi, muse, acpRegistry.

**Preview:** `bash scripts/smoke_harness_preview.sh`. Scorecard: [2026-12-15-bprime-product.md](superpowers/scorecards/2026-12-15-bprime-product.md) (~95% model-free / ~78% full). Local T3 `pnpm check` passed; headless `t3 serve` + project add worked. Open wires: PreToolGate live PSM dispatch; live provider `tools/list`; digest RuntimeRequest honestly blocked. Hard block: live T3 desktop multi-provider turns. No live model sessions in this pass.

## Windows packaged launcher, December 16, 2026

GitHub Actions workflow `.github/workflows/windows-launcher.yml` builds `aethel-windows-launcher-<version>.zip` on `windows-latest`. The zip is a relocatable checkout plus `install.ps1`. It does not bundle Python, WSL, Docker, Codex, or logins. Daily Codex isolation remains `setup_beta.py`.

## Windows desktop app, December 16, 2026

GitHub Actions workflow `.github/workflows/windows-desktop.yml` applies the Aethel harness patches and packages an unsigned Windows x64 NSIS installer. The installed window is **Aethel**. The installer uses `%LOCALAPPDATA%\Programs\Aethel`, profile `%APPDATA%\aethel`, backend home `%USERPROFILE%\.aethel`, WSL and SSH state under `$HOME/.aethel`, the `aethel` command, and backend port 4783. It can stay installed beside the other desktop app. The build embeds the Linux CLI archive as the managed WSL runtime. Live provider turns still need a fresh exact-plan digest. The earlier installer could write into the other app's program folder; that install needs the other app reinstalled after `Aethel.exe` is removed from `%LOCALAPPDATA%\Programs\t3code`.

## Windows beta, December 15, 2026

Use the [quick start](../README.md#quick-start), [daily guide](DAILY_USE.md), [checklist](V1.md) and [decisions](DECISIONS.md). These supersede previous instructions below. Codex is the sole supported backend. The approved two-turn context and multi-file edit test passed before portability changes. Apply, isolated tests and rollback passed. A fresh clone and new ordinary WSL2 user passed setup and model-free isolation. No login was copied. Other providers are discovery-only.

## Prior verification and blockers

- **Codex planner, builder, and apply.** The approved planner produced the accepted timeout specification. A separately approved Sol Medium builder received only a read-only copy of the fixture and proposed the exact replacement. Startup took 11.54 s and the native turn took 6.19 s. One acting lease completed and closed with zero editors, retries, or fallback. The separately approved host apply changed only `request_timeout_seconds` from 15 to 20 on the temporary copy. Fixture acceptance and deterministic rollback checks passed. Verification of this workflow covers the fixture only. [Planner evidence](PHASE4_GATE.md) and [startup measurements](PERFORMANCE.md#model-free-codex-prewarm).
- **Smart Mode.** One approved Balanced greeting through the plain terminal selected persistent WSL Codex `gpt-6.2-sol` at medium reasoning. The empty read-only workspace stayed unchanged. Startup took 12.60 s, native dispatch to completion took 4.67 s, and submission through the saved report took 17.89 s. One acting lease completed and closed with zero editors, retries, or fallback. This verifies greeting dispatch. `/route` now checks the same execution proof as submission, and routing excludes models with a measured quota of zero. Quota balances without a measurement remain unknown.
- **OpenCode.** Pinned OpenCode 1.19.6 verified `opencode/muse-ember-1.1-free` on one approved Responses API greeting in an empty read-only WSL sandbox. It returned exactly `OK` in 13.06 s host wall time, including 6.01 s of native CLI time. One acting lease closed, zero files were staged, and no retry or fallback was observed. Planning and editing with Muse remain unverified. DeepSeek Flash Free remains configured and hit its free usage limit in native Windows testing. The cause of the earlier managed WSL timeouts remains unconfirmed. Persistent ACP stays disabled for daily routing. [DeepSeek quota evidence](CLAUDE_REVIEW_REPORT.md#3-log-comparison--redacted-excerpts) and [request-count checks](OPENCODE_DIAGNOSTICS.md).
- **Antigravity.** Discovery only. The outer sandbox check does not establish credential isolation from agent-controlled processes running under the CLI UID. The same-UID probe demonstrated that such processes could read the staged dummy OAuth credential, so live execution stays blocked. [Credential findings](CLAUDE_REVIEW_REPORT.md#6-antigravity-findings-agy-binary-vs-srcaethelantigravity_profilepy).

The model-free OpenCode proof verified fingerprint `97dd8561e87f9dbca00389665d830382de181eb948f30d7654b309f273ff600b`, the Plan tool policy, and zero-cost DeepSeek and Muse catalog entries with zero model sessions. The Muse live approval `1843015e1ac79bae5afd1754cdcb1668a2ccf76028eb2f9a54a9e7f588c0e676` is spent. Its receipt is in `.aethel/live-performance/muse-greeting-1843015e1ac79bae5afd1754cdcb1668a2ccf76028eb2f9a54a9e7f588c0e676/`.

The Smart Mode greeting approval `01cee8c47dee592025aacf01ab4f7e75c41e9285fdbd42f108c60683719507d0` is spent. Its receipt is in `.aethel/live-performance/smart-mode-greeting-01cee8c47dee592025aacf01ab4f7e75c41e9285fdbd42f108c60683719507d0/`.

The frozen specification SHA-256 is `187198a56b19332d106f1c8651ccea86415bf58435e8878d0074c5dbab9a3922`. The frozen fixture remains at SHA-256 `26082d7b9710b4269138ab07f0ae5e54f489e529376af7eb7a8221cad21312f5`. The temporary applied copy is `4820210e7aa32bd7e6a3148279b3a8f69f2217fb2333e0c6f2738e544157ac4c`.

The local builder plan `37d346f5c42d1140bd4ebb75d45467fb0deb4d540120b7b9776595303f4a4c72` and patch approval `4141c2750a5a45ca4587517e130fffbb4a92a35cb26c9b1b2f959ddfb4bf17b0` are spent. The retained `summary.json` and `patch-application.json` are in `.aethel/live-performance/builder-37d346f5c42d1140bd4ebb75d45467fb0deb4d540120b7b9776595303f4a4c72/`.

## Next steps

1. Preserve the frozen Codex fixture and the planner, builder, and apply receipts. Require a fresh exact plan for any additional model-backed validation and separate digest approval for any proposed patch.
2. Keep Muse scoped to the greeting test. Obtain fresh exact-plan approval for any further turn and wait for DeepSeek free quota before retesting that model. Finish the model-free one-POST and independently isolated baseline checks before seeking approval for the native comparison. Keep persistent ACP out of daily routing until its live gate passes.
3. Keep Antigravity discovery-only until an independent credential boundary prevents agent-controlled reads and passes a model-free isolation probe.

## Earlier Phase 4 work

Protected Codex builder startup now verifies an ext4 executable cache, initializes App Server and opens the ephemeral thread before the turn budget or session admission starts. The model-free startup check reached thread readiness with zero sessions. [Startup measurements](PERFORMANCE.md#model-free-codex-prewarm)

OpenCode CLI and ACP now disable native title generation. The pinned fixture confirmed that a retryable HTTP 503 still causes two inference POSTs in one native turn. The finalized Zen comparison stays blocked by request enforcement and native baseline prerequisites. Smart Mode remains single-model and the accepted planner specification is preserved. [Request-count verification](OPENCODE_DIAGNOSTICS.md)

The earlier DeepSeek diagnostic pass verified native JSON POST and SSE delivery over Hermit's proxy and Bubblewrap in CLI and ACP. A denied background npm plugin install did not prevent fixture completion. At that stage, the provider-side inference boundary for those timed-out DeepSeek runs remained unverified. Native stage capture and the inert planner/builder flow now have deterministic coverage. Smart Mode still routes ordinary prompts to one live-qualified Codex backend, with autonomous orchestration disabled. [Diagnostic evidence](OPENCODE_DIAGNOSTICS.md)

The catalog correction eliminated the catalog CONNECT in the approved OpenCode live turn. The turn still ended at its deadline without native output. Builder dispatch was withheld, so no patch was produced. Automatic routing remains limited to the previously qualified persistent Codex path. [Evidence](PHASE4_GATE.md)

Smart Mode now selects one live-qualified backend for ordinary interactive submissions. The bounded policy currently selects only persistent Codex Sol Medium. OpenCode Zen uses its pinned bundled catalog without expanding egress. Model-free Codex and ACP prewarming and both refreshed proofs passed. The accepted planner specification and two fresh approval-only plans are retained. [P0 results](PHASE4_GATE.md)

In the earlier cross-provider run, the approved strict Codex planner completed and validated the portable specification. The OpenCode builder and both OpenCode diagnostic arms ended without a model answer. All four acting leases closed. Smart Mode command rendering and workload-aware telemetry were corrected after the freeze. That run preceded operational single-model routing. The live cross-provider gate remains open. [Run evidence](PHASE4_GATE.md)

Both approved Codex acceptance turns completed. The cold turn verified two workspace commands and the warm turn verified reuse of the same App Server and native thread. The approval is spent. The remaining Phase 4 gate is the live cross-provider workflow; ACP remains independently gated and Antigravity deferred. [Evidence and pending plans](PHASE4_GATE.md)

The inert planner/builder regression covers two acting leases, zero editors, rejected parallel and extra starts, stale base rejection, a separately approved patch, deterministic validation and rollback. The model-free Codex specialist discovery timed out at native model/list and returned only the previously verified Sol Medium entry. Specialist eligibility remains unverified. The Codex specification and original fixture base hash were preserved.

## Consecutive greeting and cache fix, December 12, 2026

The two latest OpenCode greeting receipts exposed a context leak: a conversational turn still received the portable handoff, so the runner staged 113 files and the model answered with repository status. Conversational prompts now bypass the handoff, memory, skills and repository references entirely and use the empty workspace; a following substantive prompt restores the normal handoff and snapshot path. The greeting still carries the workspace permission policy and a short reply-style constraint, so the model answers naturally without narrating its mode.

Repeated large-artifact verification now uses owner-private stat identities with full SHA-256 fallback: the staged OpenCode executable, the extracted Hermit runtime and the backend fingerprint no longer re-hash unchanged 215 MB and 64 MB inputs every turn. Model-free WSL measurements show 10 ms verified executable reuse, 41–143 ms warm runtime verification and 114 ms warm proof fingerprinting. The greeting workspace stages zero files in about 4 ms. These are component measurements, not a new live turn. [Performance evidence](PERFORMANCE.md)

The offline `AcpSessionController` now reuses one exact-scope private ACP worker only after completed turns and closes it on cancellation, deadline, crash, workspace change or idle expiry. Admission remains at `session/prompt`; no post-dispatch retry is allowed. Deterministic and real-POSIX-transport tests pass. It is not wired into daily routing, and a live native OpenCode prompt is still unapproved.

Both WSL proofs were refreshed model-free after the edits. OpenCode reported `46f2721ac045e9a985c6eec6d970545cf3e1b6ae91448eb332eced44b6db0656` in 18.36 s and Codex `0df8f03d78cb74dcf00ad0c7ef873339b0c713c7bcb8b31d568a593cada91965` in 12.30 s, each with zero model sessions. OpenCode runtime verification was 1.89 s on a verified cache hit. Re-run the checks after any further covered edit:

```powershell
.\aethel.cmd providers check opencode
.\aethel.cmd providers check codex
```

No authenticated model start occurred in this work. Full deterministic discovery passes 103 tests on Windows (13 skips) and 103 in WSL (5 skips).


Practical validation stopped after the unsuccessful Codex cold task. Both ordinary runners now stage the missing release tool host. The offline fixture, model-free native ACP checks, and Codex helper and isolation checks passed. See [the gate](PHASE4_GATE.md). Phase 5 remains paused.

[Targeted blocker resolution](PHASE4_GATE.md) verifies the protected Codex thread profile and read-only command path offline. Historical startup cause is undetermined. Explicit task acceptance, inert ACP composition and offline patch workflow are in place. Zero authenticated starts ran. Phase 4 remains open.

The final Phase 4 Codex authorization is spent. The cold and warm turns reused one native App Server thread with two completed leases. Both answers reported a workspace-tool startup failure. The ACP stdio and POSIX single-file patch helpers are deterministic building blocks. See [the gate](PHASE4_GATE.md) for remaining integration and security blockers.

## Phase 4 completion gate

Phase 4 remains open. [The completion gate](PHASE4_GATE.md) records warm model-free OpenCode readiness at 86–150 ms, native verification variability, stronger Codex workspace invalidation, offline ACP dispatch tests, and the remaining security and implementation blocks. The gate used zero model starts. Phase 5 remains paused.

## Prior performance handoff

The approved OpenCode latency turn `1081c24f9e824238bd83a32fa4a81f6a` completed in 19.349 s to final UI refresh. Terminal and SQLite answers matched. The runner improved from 14.283 s to 12.044 s, while host readiness took 6.007 s and the old UI duration is unavailable on the new boundary. The approved one-start budget is spent. An offline ACP check verified idle cancellation handling, clean EOF exit and a sandbox canary for project isolation. It did not dispatch any prompts. See [the live comparison](PERFORMANCE.md).

The exact `hi` receipt is `925311987c4840b1897fefb1d80b4cac` in SQLite and `fa86c00941e3486485cb6e2d2ba0ee9e` in WSL. It retained a 35-character OpenCode answer. The TUI now reconciles pre-mount and final-only responses, and keeps native text timing separate from refreshed UI timing. OpenCode verifies a private Linux executable cache and skips the workspace snapshot for exact stand-alone greetings. Substantive tasks still use fresh read-only snapshots.

Codex and bounded OpenCode passed renewed model-free WSL isolation checks. The OpenCode ACP transport and selected Plan/model configuration worked offline. Persistent OpenCode execution remains pending its own security and lifecycle verification. Antigravity stays blocked by its same-UID OAuth exposure. The seed remains active. This handoff used zero model starts.

See [the performance report](PERFORMANCE.md), [test results](TEST_RESULTS.md) and the [earlier handoff](NEXT_ACTIONS.md). Earlier Phase 4 proof hashes and approval plans below are historical.

## Prior phases

Workspace is the local checkout. The Windows CLI is Python 3.13.7, SQLite 3.50.4 and Codex CLI 0.177.1. Windows ChatGPT login previously completed one real read-only smoke task. The seed remains the active routing adapter.

Hermit 0.2.0 and Harness² 0.1.0 are pinned and verified in Linux Docker. The current offline image is aethel-hermit:8281dae at sha256:38bc537f749a6c3f8bce4edace1707fea7fd530b0c5656cdb5aff5d9013d99d1. Native Hermit and Linux Codex runtime files are staged under .aethel/native-hermit and upstream/codex-linux-0.177.1. Ubuntu-24.04 WSL supports the nested sandbox. The original Ubuntu registration still has its missing-VHDX problem.

The ordinary WSL account aethel (UID 1000) has a private mode-0600 ChatGPT file login verified through Codex 0.177.1. The current pilot runner is explicit and one-shot per plan. It fixes the upstream adapter scaffold, allows instruction and skill text, uses actual Hermit worker paths, resolves the protected Codex profile, limits model egress to the subscription hosts and shares one SQLite admission ledger. The local evaluator keeps held-out inputs and scoring outside both roles. The role caps are four acting and four editor starts with a 720-second total deadline.

Plan `aec73a4ca3fe9375b087f7b76f065077c9899003746e4a9d3984941c6f35f534` has three matching reports under .aethel. See TEST_RESULTS.md for their exact paths. The authenticated Hermit check passed with no task probe. No live pilot starts until the user explicitly approves the exact digest. At that checkpoint, the first Windows smoke was the only model session.

The Windows suite passed 32 tests with one WSL-only case skipped. That case passed separately in WSL. The managed write path blocked the root Git checkpoint at that stage. See NEXT_ACTIONS.md for exact commands and HERMIT.md for rebuild and operator instructions.

The approved one-shot plan `aec73a4ca3fe9375b087f7b76f065077c9899003746e4a9d3984941c6f35f534` reached the real upstream Trainer. The step failed before model launch. Its ledger recorded zero acting and zero editor starts. Both roles use absolute worker paths, and Hermit hid the chosen `/home` ancestor. The candidate gate also rejected Harness²'s conversion of four scaffold READMEs from CRLF to LF. The original evidence remains under `$HOME/.local/state/aethel/pilots/aec73a4ca3fe9375b087f7b76f065077c9899003746e4a9d3984941c6f35f534`. The older report said “finished” because a summary was written. The Trainer step and admission ledger establish the failed outcome.

The recovery places the private case under `/var/tmp`, preserves the pinned seed bytes and accepts only Harness²'s exact CRLF-to-LF conversion of four known README files in a materialized candidate, and uses the upstream step result in the CLI exit status. The rehearsal also pins Harness²'s temporary editor staging directory, grants the actor its installed `packaging` dependency for nested adapter checks, and uses the clean rollout export for the reference retry. Plan `2bc47cc5bd34c22536e0cb574fd786515f7eca3b4209eb5a4fda5480aff31fb9` passed the real Trainer rehearsal with four acting and four editor sandbox probes, zero active leases and zero model sessions. Its upstream step had no model response and recorded a failed learning step. Both native role probes and the signed-in `aethel` no-task preflight passed for this digest.

The explicitly approved plan `2bc47cc5bd34c22536e0cb574fd786515f7eca3b4209eb5a4fda5480aff31fb9` completed one live upstream Harness² task in 153.36 seconds including launch. The Trainer recorded `done` and the upstream method recorded `ok`. Four acting and four editor sessions started and completed, peak concurrency was one, and zero leases remained. Baseline and all three stage probes scored 1.0. INV and DOM fell back after Hermit's upstream fixed-file check rejected four LF-normalized README stubs. AGG fell back after editor admission was exhausted. The selected result came from the aggregate fallback. The observed adapter instructions and skills matched the seed, and the experience library stayed empty. No promotion occurred.

The approved source, fixture fingerprints and reproducible seed are snapshotted in `.aethel/recovery/2bc47cc5bd34c22536e0cb574fd786515f7eca3b4209eb5a4fda5480aff31fb9/`. The actual native receipt lives in `$HOME/.local/state/aethel/pilots/2bc47cc5bd34c22536e0cb574fd786515f7eca3b4209eb5a4fda5480aff31fb9/`. The current source includes a post-run deterministic compatibility fix that normalizes the four README stubs in the temporary Hermit reference template before exporting its seed. The real upstream materialization and check_spec passed after that fix and still rejected a substantive scaffold edit. The current source digest is `0197e003aee706765ea35dfe7853a8ac50934441657645da1a89373029c640f4`. The seed remains active.

Phase 2 replaces the pilot's ceiling task with the fixed receipts-train case from `benchmarks/personal/`. The original task and actual receipt are retained. The revised plan `3da51033e37377074177a9c0390fa0c74669149d8083bc43287f94065b557258` uses the same model and seed instructions. Its four editor starts are reserved by stage for INV, DOM, Compose and Reflect. The actual upstream Trainer fixture rehearsal passed with four acting and four editor probes, no active leases, distinct candidates and a fixture-only experience artifact. The final version applies the first-party text-only gate to the upstream snapshot before the actual upstream check and preserves vetted candidate snapshots and upstream experience text for review. Evidence is in `.aethel/pilot-rehearsal-8aee5172ff464681aa0c05d06c2f7c38/result.json`. The revised task baseline is unmeasured. See PHASE2.md for the failure analysis and evaluation rules. The closed exec and egress probes and authenticated preflight match this digest. The immutable manifest is `.aethel/phase2-plan-3da51033e37377074177a9c0390fa0c74669149d8083bc43287f94065b557258.json`. The approved Phase 2 run completed in 149.56 seconds. Four acting and four editor starts completed with peak concurrency one and zero leases left. Baseline and all three probes scored 1.0, satisfied all five constraints, and used zero observable tools. INV, DOM and AGG completed without fallback and deliberately kept the seed. Reflect completed its model call and produced no retained experience entry. There is no distinct candidate for held-out evaluation. The seed is active.

The consumed digest's native receipt is `$HOME/.local/state/aethel/pilots/3da51033e37377074177a9c0390fa0c74669149d8083bc43287f94065b557258/`. Retained evidence includes the upstream reports, aggregate and per-role admissions, three harvested proposal inventories, editor audit metadata and redacted event metadata. The corresponding Windows summary is `.aethel/phase2-live-summary-3da51033e37377074177a9c0390fa0c74669149d8083bc43287f94065b557258.json`. See PHASE2.md for the comparison.


Phase 3 closes the fixed live pilot and prioritizes ordinary work. The existing Codex task path now records objectives, categories, selected context, structured tool failures and effective model settings. User feedback and evaluations are separate project-scoped records. The model-free detector consolidates similar observations, emits explicit skip reasons and can stage a user-requested skill-routing change for validation. A training-only baseline plan can be prepared for at most three acting starts. It has no execution entry point. The seed remains active. See PHASE3.md for the receipt audit, capability review and Hermit method comparison.


The Phase 3 first-party recovery snapshot is `.aethel/recovery/phase3-failure-driven-20261212/`. The existing pilot receipts and snapshots remain in place. No Git permissions were changed.


Phase 4 adds the Pi/OpenCode-inspired Textual + Rich TUI (`src/aethel/tui.py`) with an OpenCode-style block-letter `AETHEL HARNESS` fresh-session welcome wordmark, real OS clipboard & selection bindings (`src/aethel/clipboard.py`), atomic & symlink-safe non-blocking provider/model caches (`src/aethel/provider_cache.py`), unified WSL diagnostics (`aethel providers doctor`), owner-private integrity-verified runtime extraction (`cached_runtime`), isolated OpenCode ACP integration (`src/aethel/acp_controller.py`, `src/aethel/acp_opencode.py`, `src/aethel/acp_turn.py`, `integrations/hermit/acp_opencode.py`, `integrations/hermit/acp_stdio.py`, `integrations/hermit/opencode_runner.py --acp-server`, `PersistentWslOpenCode` — wired into `agent_service.run_turn(..., persistent_opencode=...)`, off by default for ordinary execution until live ACP verification passes), workspace-free greeting staging (`stage_turn_workspace` zero-file empty greeting vs snapshot invalidation), fail-closed Antigravity same-UID credential boundary enforcement (`live_enabled: False` / discovery-only), warm sandboxed Codex App-Server session support (`codex_app_runner.py`, `PersistentWslCodex`), split-secret incremental streaming (`agent_events.py`), and monotonic stage timings (`runtime.py`). WSL isolation proof fingerprints at that checkpoint (`model_sessions: 0`): Codex `f9ce6be7836c711948367aa427d3a3ff26733568a05761baad08682c71bcc0d2`, OpenCode `81a249c77613afea56ac39543e212859c4420fc267a869d061774172dd10dca9` (`plan_tool_policy.ok: true`), Antigravity `5573383735ce1f814ba7530fcfc61fd7abc67a90e74f11c344b1cb72686860fb` (`same_uid_credential_isolation.verified: false`, blocked). Plans recorded at that checkpoint: OpenCode ACP cold+warm (`opencode-acp.json`) `06a0da6531fd98af34531a6d126571b5344488dac8092ee17eb9c4059c5e9668`, Codex-planner -> OpenCode-builder (`cross-provider-codex-opencode.json`) `bdcb30aa47f164da4fe0d4d276a1bbf58eb6ebfb838b55292d6ca19384c5f52e`, Codex smoke `10b9113e5a563e1c56aef2195d699e492c1d9aecae0337168b9b08529468afb1`, OpenCode smoke `541b73fc41c016d4df4022db95679b39d0536313456e08268ec694e9b307a1b6`, and Antigravity (blocked) `019eb0aebe55f7bcd53bcb44bb4012dc8a3b2d2b40517231010203abc77c3e20`. Recovery snapshot is `.aethel/recovery/phase4-tui-completion-20261212/`. See PHASE4.md, TEST_RESULTS.md, and DAILY_USE.md.
