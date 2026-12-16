export {
  ADMISSION_LIMITS,
  CONTEXT_BUDGET,
  type Role,
} from "./constants.ts"
export {
  T3_BUILT_IN_DRIVERS,
  T3_RUNTIME_MODES,
  isT3BuiltInDriver,
  isT3RuntimeMode,
  type T3BuiltInDriver,
  type T3RuntimeMode,
} from "./providers.ts"
export {
  AETHEL_HARNESS_SETTING_KEY,
  isAethelHarnessEnabled,
  resolveAethelHarnessEnabled,
  type ResolveAethelHarnessEnabledInput,
} from "./aethelHarnessSettings.ts"
export {
  HARNESS_ASPECT_KEYS,
  DEFAULT_HARNESS_ASPECTS,
  resolveHarnessAspects,
  aspectEnabled,
  type HarnessAspectKey,
  type HarnessAspects,
} from "./harnessAspects.ts"
export {
  HARNESS_ACTIVITY_PHASES,
  harnessActivityChipLabel,
  harnessActivityTooltipLines,
  initialHarnessActivity,
  type HarnessActivityPhase,
  type HarnessThreadActivity,
} from "./harnessActivity.ts"
export {
  parseHarnessSettingsOverlay,
  resolveHarnessSettings,
  effectiveHarnessActive,
  type HarnessSettingsOverlay,
  type ResolvedHarnessSettings,
} from "./harnessSettingsOverlay.ts"
export {
  AdmissionDenied,
  AdmissionService,
  type Lease,
  type RoleCaps,
} from "./admission.ts"
// AdmissionService.openDaily(path) / open(path) share a SQLite ledger across processes.
export { approvalDigest, assertApplyAllowed } from "./digest.ts"
export {
  decidePreTool,
  presentToolResult,
  type PreToolDecision,
} from "./contextBudget.ts"
export {
  ContextBudgetStore,
  type SearchHit,
} from "./contextBudgetStore.ts"
export {
  AETHEL_CONTEXT_SEARCH_TOOL,
  AETHEL_CONTEXT_SEARCH_TOOL_NAME,
  AETHEL_CONTEXT_SERVER_NAME,
  handleAethelContextToolCall,
  openContextBudgetStore,
  resolveContextDbPath,
  searchContext,
  type AethelContextToolCall,
  type AethelContextToolResult,
  type OpenContextStoreOptions,
  type SearchContextInput,
} from "./aethelContextSearch.ts"
export { selectMcpServers, type McpPolicyInput } from "./spawnPolicy.ts"
export {
  FORBIDDEN_SUBSTRINGS,
  assertMountPathsAllowed,
  findForbiddenSubstrings,
  isForbiddenMountPath,
  type EvalFenceHit,
} from "./evalFence.ts"
export {
  maybePresentTurnItemUpdated,
  present as presentFlaggedToolResult,
  type MaybePresentTurnItemUpdatedOptions,
  type PresentToolResultInput,
} from "./toolResultPresenter.ts"
export {
  contentTokens,
  isConversationalTask,
} from "./conversationalTask.ts"
export {
  DEFAULT_PROJECT_CHECK,
  lessonEligible,
  validateTurn,
  type ProjectCheckResult,
  type ValidateTurnInput,
  type ValidatorOutcome,
  type ValidatorRecord,
} from "./turnValidator.ts"
export {
  buildLessonDraft,
  createEvidenceRecord,
  filterRetrievedLessons,
  InMemoryLessonStore,
  shouldStoreLesson,
  type HarnessLesson,
  type LessonEvidence,
  type OwnerMark,
} from "./harnessLesson.ts"
export {
  completeKeepStep,
  harnessTurnSnapshot,
  harnessTurnSnapshotWhenEnabled,
  retrieveLessonReferences,
  runPostTurnValidation,
  type HarnessOffTurnSnapshot,
  type HarnessTurnSnapshot,
  type LessonReferenceLine,
} from "./harnessTurnLifecycle.ts"
export {
  assertCanStartTurn,
  createAdmissionFromEnv,
  /** @deprecated Approach B′ — WSL CLI helper; not on T3 adapter surface. */
  createCliIsolationPort,
  finishTurnLease,
  HarnessBlocked,
  resetProcessScopedAdmissionForTests,
  type AssertCanStartTurnInput,
  /** @deprecated Approach B′ — kept for tests / migration. */
  type IsolationStatus,
  /** @deprecated Approach B′ — kept for tests / migration. */
  type IsolationStatusPort,
} from "./harnessGate.ts"
