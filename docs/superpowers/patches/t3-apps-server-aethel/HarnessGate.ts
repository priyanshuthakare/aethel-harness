/**
 * T3-side harness gate wrapper (Approach B).
 * Copy/link into `apps/server/src/aethel/HarnessGate.ts` via `scripts/setup_t3_harness.sh`.
 *
 * Effect-free async API — wrap with Effect.tryPromise in EffectWorker.
 * Do not put I/O inside Orchestrator.ts.
 *
 * Prefer AethelHarnessSettings.isEnabled() for the feature flag (env + overlay).
 * isAethelHarnessEnabled() remains env-only for low-level callers.
 */
export {
  AdmissionDenied,
  AdmissionService,
  assertCanStartTurn,
  createAdmissionFromEnv,
  createCliIsolationPort,
  finishTurnLease,
  HarnessBlocked,
  isAethelHarnessEnabled,
  type AssertCanStartTurnInput,
  type IsolationStatus,
  type IsolationStatusPort,
  type Lease,
} from "@aethel/harness"
