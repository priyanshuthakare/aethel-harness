/**
 * T3-side harness gate wrapper (Approach B′).
 * Copy/link into `apps/server/src/aethel/HarnessGate.ts` via `scripts/setup_t3_harness.sh`.
 *
 * Effect-free async API — wrap with Effect.tryPromise in EffectWorker.
 * Do not put I/O inside Orchestrator.ts.
 *
 * B′ surface for EffectWorker: assertCanStartTurn, finishTurnLease,
 * createAdmissionFromEnv, and harness enable helpers. WSL isolation ports are
 * intentionally not re-exported here (legacy helpers remain on `@aethel/harness`
 * for package tests / migration only).
 *
 * Prefer AethelHarnessSettings.isEnabled() for the feature flag (env + overlay).
 * isAethelHarnessEnabled() remains env-only for low-level callers.
 */
export {
  AdmissionDenied,
  AdmissionService,
  assertCanStartTurn,
  createAdmissionFromEnv,
  finishTurnLease,
  HarnessBlocked,
  isAethelHarnessEnabled,
  type AssertCanStartTurnInput,
  type Lease,
} from "@aethel/harness"
