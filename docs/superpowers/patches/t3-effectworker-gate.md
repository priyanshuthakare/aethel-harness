# Patch note: EffectWorker harness gate (pending apply in T3 checkout)

**Target file:** `apps/server/src/orchestration-v2/EffectWorker.ts`  
**Seam:** `case "provider-turn.start":` (T3 ref `c6ee9f78`, ~line 277)

## Intent

When `aethelHarness.enabled` / `AETHEL_HARNESS=1`:

1. Call `HarnessGate.assertCanStartTurn` before `startRun(...)`.
2. Fail closed if `aethel isolate-status --backend codex --json` reports `ok: false`.
3. Reserve an acting lease via `@aethel/harness` `AdmissionService.daily()`.
4. Finish the lease when the turn finalizes (pair with existing run finalization).

Do **not** put I/O inside `Orchestrator.ts`.

## Apply status

- [ ] `apps/server/src/aethel/HarnessGate.ts` added in T3 checkout
- [ ] EffectWorker case patched
- [ ] Focused `vp test run` green
- [ ] Linked via `scripts/setup_t3_harness.sh`

Until checked, Aethel Python preview + `@aethel/harness` package tests are the ready surface.
