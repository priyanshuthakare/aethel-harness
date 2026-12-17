# Next actions

## Harness validator and lesson loop

Owner-approved direction: harness on retrieves verified lessons, validates the finished turn, and keeps a lesson only after a pass and an owner success mark. Spec: [superpowers/specs/2026-12-16-harness-validator-loop-design.md](superpowers/specs/2026-12-16-harness-validator-loop-design.md). **Done:** model-free slice 1 (`npm test` in `packages/aethel-harness`, `demo_harness_validator_loop.mjs`). **Next:** wire desktop turn end (validator UI + owner mark) and run the real project check helper; terminal parity after desktop. No live model turn without a fresh exact-plan digest.

## Aethel-on-T3 (Approach B′ default)

**B′ (owner-approved):** T3 control plane + Aethel harness; **no WSL turn gate**; **all T3 built-in providers**; **RuntimeMode user-owned** (switchable in T3). Context-mode algorithms stay harness-owned (no ELv2 npm plugin in Codex).

- Spec: [superpowers/specs/2026-12-15-aethel-on-t3-bprime-design.md](superpowers/specs/2026-12-15-aethel-on-t3-bprime-design.md)
- Plan: [superpowers/plans/2026-12-15-aethel-on-t3-bprime.md](superpowers/plans/2026-12-15-aethel-on-t3-bprime.md)
- Parity: [superpowers/checklists/t3-parity.md](superpowers/checklists/t3-parity.md)
- Status: [superpowers/EXECUTION_STATUS.md](superpowers/EXECUTION_STATUS.md)
- Scorecard: [superpowers/scorecards/2026-12-15-bprime-product.md](superpowers/scorecards/2026-12-15-bprime-product.md) (~95% model-free / ~78% full)

**Wake:** `bash scripts/smoke_harness_preview.sh`. Model-free B′ preview is usable. Local T3 `pnpm check` passed after relinking the worktree harness package. Headless `t3 serve` + `t3 project add` worked with zero model sessions. **Owner hard block:** live T3 desktop multi-provider turns. Remaining wires: PreToolGate live PSM dispatch; live provider `tools/list`; digest RuntimeRequest fields. No live model turns without a fresh exact-plan digest.

## Windows packaged launcher

Download the `aethel-windows-launcher` artifact from the GitHub Actions `Windows packaged launcher` run. Extract, then `powershell -ExecutionPolicy Bypass -File .\install.ps1`. Keep the extracted folder in place. Daily Codex still needs the existing WSL setup.

## Windows desktop app

Download the `aethel-windows-desktop` artifact from the GitHub Actions [Windows desktop app](https://github.com/priyanshuthakare/aethel-harness/actions/workflows/windows-desktop.yml) run on `main`, or use a **GitHub Release** from workflow *Aethel desktop release* (tag `desktop/v*`) for in-app updates — see [DESKTOP_UPDATES.md](DESKTOP_UPDATES.md). **Harness desktop (pre-release):** Run `bash scripts/verify_desktop_harness_patches.sh` locally before tagging a desktop build; CI runs it in the Windows desktop workflow. Stack on `main`: auth import (`0c29c76`), web UI patch + fail-closed setup (`8ea148b`), harness block settlement + paths (`f7807d2`), plus later release-prep gates. Install only from a **green** [Windows desktop app](https://github.com/priyanshuthakare/aethel-harness/actions/workflows/windows-desktop.yml) run after those commits. Run `Aethel-*-x64.exe`. Overnight handoff: [OVERNIGHT_DESKTOP.md](OVERNIGHT_DESKTOP.md). The installer writes `%LOCALAPPDATA%\Programs\Aethel`, keeps `%APPDATA%\aethel` and `%USERPROFILE%\.aethel`, and does not use the other desktop app's program folder, profile, home, `t3` command, or port 3773. If SmartScreen blocks the unsigned installer, choose More info, then Run anyway. Open **Aethel**. Set `AETHEL_HARNESS=1` only when the harness should run. Live model turns still need a fresh exact-plan digest. If an earlier installer wrote `Aethel.exe` into `%LOCALAPPDATA%\Programs\t3code`, reinstall the desktop app that already used that folder and keep `%APPDATA%\t3code-v2` plus `%USERPROFILE%\.t3`.

## Windows beta

The two-turn approval was consumed and both disposable changes were reversed. No plan or patch is awaiting approval. See [decisions](DECISIONS.md) for digests. Keep this repository private. Before external distribution, the owner must choose the project's license and review third-party notices. Have a new tester complete personal WSL login and check the opening on a physical terminal. Any new live acceptance run needs a new exact plan and approval.

## Historical notes

The finalized native WSL versus Aethel Zen plan is blocked by native retries. Do not request approval until the one-POST-per-arm limit and an independently restricted native baseline are verified. The builder remains unstarted. [Plan digest and model-free results](OPENCODE_DIAGNOSTICS.md)

The retained Zen timeout is still unresolved. Use the [isolated diagnostic comparison](OPENCODE_DIAGNOSTICS.md) only with separate approval and an eligible baseline. The prior smoke and comparison plans are spent. Preserve the accepted Codex specification (file SHA-256 187198a56b19332d106f1c8651ccea86415bf58435e8878d0074c5dbab9a3922), the fixture base hash and the unused conditional builder allowance. Do not promote OpenCode ACP into ordinary execution.

The latest bundled-catalog live validation timed out without native output and its approval is spent. The conditional OpenCode builder did not run. Keep its allowance unused and retain the accepted Codex specification and original base hash. See [the gate receipt](PHASE4_GATE.md).

Use `/prewarm` to prepare the currently selected project's Codex workspace without a model start. Future OpenCode diagnostics use the new paired draft and require exact approval after a secure dry run. Keep ordinary persistent ACP and Antigravity blocked.

Both latest approvals are spent. No patch is available to approve. Keep native ACP gated and do not reuse any prior immutable digest after the Smart Mode fixes. The remaining live blocker is an accepted OpenCode response and a completed read-only builder proposal. [Latest approved execution results](PHASE4_GATE.md)

## Current gate, December 12, 2026

Both WSL proofs were refreshed model-free after connecting native OpenCode ACP (`AcpSessionController`, `PrivateAcpStdio`, `opencode acp`, `integrations/hermit/opencode_runner.py --acp-server`, `PersistentWslOpenCode`, `agent_service.run_turn(..., persistent_opencode=...)`) and fixing `acp_server_main()` import ordering. OpenCode fingerprint `81a249c77613afea56ac39543e212859c4420fc267a869d061774172dd10dca9` and Codex fingerprint `f9ce6be7836c711948367aa427d3a3ff26733568a05761baad08682c71bcc0d2` both report `status: verified` with `model_sessions: 0`. Re-run the same commands whenever covered files change.

```powershell
.\aethel.cmd providers check opencode
.\aethel.cmd providers check codex
```

Prepared immutable approval plans (awaiting explicit approval; zero unapproved live runs):
- OpenCode ACP cold+warm (`.aethel/phase4-plans/opencode-acp.json`): `06a0da6531fd98af34531a6d126571b5344488dac8092ee17eb9c4059c5e9668` — **prewarmed (`worker_pid: 27388`, `warm_session: true`, `0.51s` local orchestration), `turn_1` timed out at `cli_exit_ms: 88530.48` with `0` events**; Turn 2 skipped, one-shot OpenCode retained by default.
- Cross-provider Codex-planner -> OpenCode-builder (`.aethel/phase4-plans/cross-provider-codex-opencode.json`): `bdcb30aa47f164da4fe0d4d276a1bbf58eb6ebfb838b55292d6ca19384c5f52e` — **Codex planner hit `sandbox_setup_ms: 62701.67` leaving only `5.01s` for `codex exec`, ended `cancelled` at `102.53s`**; OpenCode builder skipped, `AUTONOMOUS_MULTI_MODEL_ENABLED = False` retained.
- Codex smoke (`.aethel/phase4-plans/codex.json`): `10b9113e5a563e1c56aef2195d699e492c1d9aecae0337168b9b08529468afb1`
- OpenCode one-shot (`.aethel/phase4-plans/opencode.json`): `541b73fc41c016d4df4022db95679b39d0536313456e08268ec694e9b307a1b6`
- Antigravity (`.aethel/phase4-plans/antigravity.json`, blocked `same_uid_credential_isolation.verified: false`): `019eb0aebe55f7bcd53bcb44bb4012dc8a3b2d2b40517231010203abc77c3e20` (not approved for execution)

Ordinary persistent OpenCode ACP remains off by default until live ACP verification succeeds. Phase 5 remains paused.

The `b2c55668…` authorization is complete and spent. Review [the new ACP and cross-provider plans](PHASE4_GATE.md). Keep native ACP gated on its private dispatch binding. Finalize the cross-provider acceptance-driver preflight before requesting exact approval. Phase 5 remains paused.

The `8b68fe8b…` practical plan is closed after one cold acting start. The next eligible plan is `b2c55668b7b4d750e15b2b80efb5f8e45e2854baaf07de501b5d9a8bff5acd27` and needs fresh exact approval. The staged driver is `.aethel/codex-tool-host-once.py`. On a fresh checkout restore the pinned helper by extracting member `package/vendor/x86_64-unknown-linux-musl/bin/codex-code-mode-host` from the existing `upstream/codex-linux-0.177.1/openai-codex-0.177.1-linux-x64.tgz` into `upstream/codex-linux-0.177.1`. The expected helper SHA-256 is `c44160dedf11941afb996a4d320058faf6eb5635d62ac74421f2ca1fb6286871`. OpenCode ACP and the cross-provider proposal remain gated. See [the gate](PHASE4_GATE.md).

See [targeted blocker resolution](PHASE4_GATE.md). The criteria-aware driver is staged at `.aethel/codex-acceptance-once.py` and remains unexecuted. It checks the exact plan and stops before turn two unless turn one passes the specified acceptance criteria. The old two-turn approval is spent. Keep ordinary ACP and Antigravity disabled. The patch fixture is local and deterministic. Phase 5 remains paused.

The approved Codex digest `c45fd615d8413ecfa4489ec63af108cea9bf2e92ab78242fecdd0f0e5d77e235` has been used. Diagnose Codex workspace-tool startup with a model-free probe before preparing another live plan. The OpenCode ACP and cross-provider implementation drafts remain blocked. Phase 5 remains paused.

Review [the Phase 4 gate](PHASE4_GATE.md). Continue offline on private OpenCode ACP transport, implementation authorization and patch rollback. Keep Phase 5 and Antigravity execution blocked.

The one-start OpenCode performance plan `1321e235c81eeaac49a4779a9f96c58df0205cef2c8d40ea3c0fc414aa6fb6fa` completed and its authorization is spent. [The live comparison](PERFORMANCE.md) documents the faster runner interval, visible transcript, and slow readiness and cache checks. Any further model-backed measurement requires a separately approved plan.

The current model-free workflows are available from the Windows checkout.

```powershell
# From the checkout
.\aethel.cmd providers doctor
.\.venv\Scripts\python.exe scripts\benchmark_perf.py --plan-opencode
.\.venv\Scripts\python.exe -m unittest discover -s tests
wsl -d Ubuntu-24.04 --cd $PWD.Path --exec /usr/bin/python3 -m unittest discover -s tests
```

When files covered by the sandbox proof change, refresh the affected proof via `.\aethel.cmd providers check opencode` or `.\aethel.cmd providers check codex`. These checks use zero model starts. Run `/perf` in the terminal to inspect the latest project run. Use `/perf RUN_ID` for a particular run.

The next persistent OpenCode work is to bind the verified offline `AcpSessionController` to a disposable native ACP worker inside the sandbox and exercise admission at prompt dispatch, active cancellation, deadline propagation, no duplicate dispatch and workspace invalidation against that native transport. The idle protocol, sandbox canary and independent admission gate have passed; the deterministic controller lifecycle and a real POSIX `PrivateAcpStdio` reuse test also pass. Keep measured readiness and executable verification costs visible in future work. Keep it out of daily routing until verified. Antigravity still requires a credential isolation design. Keep the seed adapter active and retain the historical Harness² receipts.

