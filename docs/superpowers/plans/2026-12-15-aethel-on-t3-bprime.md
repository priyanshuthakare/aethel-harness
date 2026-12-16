# Approach B′ Implementation Plan

> **For agentic workers:** TDD where tests already exist; update EffectWorker diff after package API change.

**Goal:** Drop WSL turn gate; allow all T3 built-in providers; keep RuntimeMode user-owned.

## File map

| Path | Change |
|---|---|
| `packages/aethel-harness/src/providers.ts` | Built-in drivers + RuntimeMode constants |
| `packages/aethel-harness/src/harnessGate.ts` | New assert input; no isolation required; process-scoped admission singleton |
| `packages/aethel-harness/src/harnessGate.test.ts` | Multi-provider + no WSL proof + singleton span tests |
| `docs/superpowers/patches/effectworker-provider-turn-start.diff` | No isolate-status; pass driver |
| `docs/superpowers/patches/eval-fence-provider-session.diff` | EvalFence cwd check on ProviderSessionManager.open |
| Demos / smoke / parity / PROJECT_STATE / NEXT_ACTIONS | Reflect B′ |

## Tasks

### Task 1: providers module + gate API

- [x] Add `T3_BUILT_IN_DRIVERS`, `T3_RUNTIME_MODES`, helpers
- [x] Change `AssertCanStartTurnInput`: `providerDriver`, optional `runtimeMode`, optional `isolation` (ignored if absent)
- [x] Remove Codex-only and required isolation checks
- [x] Tests green

### Task 2: EffectWorker patch

- [x] Regenerate diff without CLI isolation
- [x] Pass resolved or empty providerDriver
- [x] Update patch notes
- [x] Process-scoped `createAdmissionFromEnv()` singleton when no DB (acting:1 spans turns)

### Task 3: Demos / smoke / docs

- [x] Replace missing-proof demo with provider allowlist demo
- [x] Update parity checklist items 1–2, 7
- [x] Update EXECUTION_STATUS / OVERNIGHT_PREVIEW

### Task 4: EvalFence call-site

- [x] Documented ProviderSessionManager cwd patch (`eval-fence-provider-session.diff`)
- [x] Setup flag `AETHEL_APPLY_EVAL_FENCE_PATCH=1`
- [x] Smoke checks patch artifact + call-site content

### Task 5: Overnight model-free finish (adapters / demos)

- [x] PreToolGate adapter + `demo_pretool_gate.mjs` + smoke artifact
- [x] DigestApproval adapter + `demo_digest_apply.mjs` + smoke artifact
- [x] aethel-context search API + presenter store options + search demo
- [x] Process-scoped admission singleton (no DB) documented in status
- [x] Product scorecard `docs/superpowers/scorecards/2026-12-15-bprime-product.md`
- [ ] Live wire PreToolGate into ProviderSessionManager tool dispatch
- [ ] Live wire DigestApproval into RuntimeRequest / apply UI
- [x] Register `aethel-context` on T3 MCP host launch path (`tools.servers` inject; live desktop `tools/list` still open)
- [ ] Live T3 desktop multi-provider exercise
- [x] Clean full `vp check` (local `pnpm check` exit 0 on patched vendor tree)
