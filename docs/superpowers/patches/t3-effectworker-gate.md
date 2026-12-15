# Patch note: EffectWorker harness gate

**Target file:** `apps/server/src/orchestration-v2/EffectWorker.ts`  
**Seam:** `case "provider-turn.start":` (T3 ref `c6ee9f78`, ~line 277)  
**Diff:** [effectworker-provider-turn-start.diff](./effectworker-provider-turn-start.diff)  
**Gate source (Aethel-tracked):** [t3-apps-server-aethel/HarnessGate.ts](./t3-apps-server-aethel/HarnessGate.ts)  
**Logic + tests (Aethel package):** `packages/aethel-harness/src/harnessGate.ts`

## Intent

When `AethelHarnessSettings.isEnabled()` is true (`AETHEL_HARNESS=1` or overlay `aethelHarness.enabled`):

1. Call `HarnessGate.assertCanStartTurn` before `startRun(...)`.
2. Fail closed if `aethel --json isolate-status --backend codex` reports `ok: false`.
3. Reserve an acting lease via `createAdmissionFromEnv()` (`AETHEL_ADMISSION_DB` → SQLite `openDaily`, else in-memory `daily()`).
4. Finish the lease after `startRun` settles via `finishTurnLease` (success → `completed`, failure → `failed`). RunFinalizationService pairing remains optional hardening.

Do **not** put I/O inside `Orchestrator.ts`.

## Apply

```bash
bash scripts/setup_t3_harness.sh   # installs HarnessGate.ts + links package
AETHEL_APPLY_EFFECTWORKER_PATCH=1 bash scripts/setup_t3_harness.sh
```

Or manually from the T3 checkout root:

```bash
patch -p1 < /path/to/aethel/docs/superpowers/patches/effectworker-provider-turn-start.diff
```

The patched case is wrapped in `// #region aethel-harness` … `// #endregion aethel-harness`.

## Apply status

- [x] `apps/server/src/aethel/HarnessGate.ts` template tracked under Aethel patches; installed into local T3 by setup
- [x] `@aethel/harness` `assertCanStartTurn` + `finishTurnLease` + node:test coverage
- [x] EffectWorker case diff checked in (apply optional via env); includes lease finish on settle
- [x] Linked via `scripts/setup_t3_harness.sh` on this machine (vendor symlink)
- [ ] `aethelHarness.enabled` server setting registered (env `AETHEL_HARNESS=1/true/yes` for now)
- [ ] Focused `vp test run` green (requires full T3 Node 26 toolchain)
- [x] Shared admission ledger via `AdmissionService.openDaily(path)` / `AETHEL_ADMISSION_DB` (SQLite)
- [x] Wire EffectWorker to `createAdmissionFromEnv()` (uses `AETHEL_ADMISSION_DB` when set)

Until a full T3 server is running with the patch, Aethel Python preview + `@aethel/harness` package tests remain the primary ready surface.
