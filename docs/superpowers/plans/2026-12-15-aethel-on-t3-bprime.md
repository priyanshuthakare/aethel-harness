# Approach B′ Implementation Plan

> **For agentic workers:** TDD where tests already exist; update EffectWorker diff after package API change.

**Goal:** Drop WSL turn gate; allow all T3 built-in providers; keep RuntimeMode user-owned.

## File map

| Path | Change |
|---|---|
| `packages/aethel-harness/src/providers.ts` | Built-in drivers + RuntimeMode constants |
| `packages/aethel-harness/src/harnessGate.ts` | New assert input; no isolation required |
| `packages/aethel-harness/src/harnessGate.test.ts` | Multi-provider + no WSL proof tests |
| `docs/superpowers/patches/effectworker-provider-turn-start.diff` | No isolate-status; pass driver |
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

### Task 3: Demos / smoke / docs

- [x] Replace missing-proof demo with provider allowlist demo
- [x] Update parity checklist items 1–2, 7
- [x] Update EXECUTION_STATUS / OVERNIGHT_PREVIEW
