# Patch note: EffectWorker harness gate (Approach B′)

**Target file:** `apps/server/src/orchestration-v2/EffectWorker.ts`  
**Seam:** `case "provider-turn.start":`  
**Diff:** [effectworker-provider-turn-start.diff](./effectworker-provider-turn-start.diff)  
**Gate source:** [t3-apps-server-aethel/HarnessGate.ts](./t3-apps-server-aethel/HarnessGate.ts)  
**Logic:** `packages/aethel-harness/src/harnessGate.ts`

## Intent

When `AethelHarnessSettings.isEnabled()`:

1. Resolve provider driver from the run’s `providerInstanceId` (best-effort).
2. Optionally read `defaultRuntimeMode` (user-owned — never capped by harness).
3. Call `assertCanStartTurn` — **no WSL / isolate-status**.
4. Allow all T3 built-in drivers; block unknown drivers.
5. Finish lease after `startRun` settles.
6. `createAdmissionFromEnv()` uses a **process-scoped** in-memory daily singleton when `AETHEL_ADMISSION_DB` is unset (**one concurrent acting lease**; finish the lease after each turn so the next message can start). Set `AETHEL_ADMISSION_DB` for a durable SQLite ledger across processes.

## Apply

Regenerate `effectworker-*.diff` against `AETHEL_T3_REF` in `scripts/setup_t3_harness.sh` (desktop CI pins that commit, not `main`).

```bash
AETHEL_APPLY_EFFECTWORKER_PATCH=1 bash scripts/setup_t3_harness.sh
```

## Apply status

- [x] No WSL proof on turn start
- [x] Multi-provider built-in allowlist
- [x] RuntimeMode user-owned
- [x] Admission + finishTurnLease
- [x] Process-scoped createAdmissionFromEnv singleton (no-DB path)
