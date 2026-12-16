/**
 * T3 harness gate wrapper (Approach B′).
 * Effect-free; wrap with Effect.tryPromise in EffectWorker.
 * WSL isolation ports are not re-exported on this adapter.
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
} from "@aethel/harness";
