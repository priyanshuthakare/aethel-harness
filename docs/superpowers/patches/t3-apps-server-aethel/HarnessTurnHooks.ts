/**
 * Harness turn lifecycle hooks for EffectWorker (phases + post-turn validation).
 */
import * as AethelHarnessSettings from "./AethelHarnessSettings.ts"
import * as HarnessThreadState from "./HarnessThreadState.ts"
import {
  aspectEnabled,
  retrieveLessonReferences,
  runPostTurnValidation,
  shouldStoreLesson,
  type HarnessThreadActivity,
  type ProjectCheckResult,
} from "@aethel/harness"

import { FileLessonStore } from "./HarnessLessonPersistence.ts"

const lessonStore = new FileLessonStore()

function nowActivity(
  partial: Omit<HarnessThreadActivity, "updatedAt">,
): HarnessThreadActivity {
  return { ...partial, updatedAt: new Date().toISOString() }
}

export function onTurnGateFailed(args: {
  projectRoot: string
  threadId: string
  runId: string
  message: string
}): void {
  HarnessThreadState.setThreadActivity(
    args.projectRoot,
    args.threadId,
    nowActivity({
      phase: "idle",
      runId: args.runId,
      detailLines: [args.message],
    }),
  )
}

export function onTurnGateStart(args: {
  projectRoot: string
  threadId: string
  runId: string
  taskText: string
}): void {
  const settings = AethelHarnessSettings.resolveForProject(args.projectRoot)
  if (!settings.masterEnabled) return
  if (!aspectEnabled(settings.aspects, "protect")) return
  HarnessThreadState.setThreadActivity(
    args.projectRoot,
    args.threadId,
    nowActivity({ phase: "gate", runId: args.runId }),
  )
}

export function onTurnGatePassed(args: {
  projectRoot: string
  threadId: string
  runId: string
  taskText: string
}): void {
  const settings = AethelHarnessSettings.resolveForProject(args.projectRoot)
  if (!settings.masterEnabled) return
  if (!aspectEnabled(settings.aspects, "remember")) {
    HarnessThreadState.setThreadActivity(
      args.projectRoot,
      args.threadId,
      nowActivity({ phase: "work", runId: args.runId }),
    )
    return
  }
  const refs = retrieveLessonReferences(args.taskText, lessonStore.list(args.projectRoot))
  HarnessThreadState.setThreadActivity(
    args.projectRoot,
    args.threadId,
    nowActivity({
      phase: refs.length > 0 ? "lessons" : "work",
      runId: args.runId,
      lessonCount: refs.length,
    }),
  )
}

export function onTurnWorkStarted(args: {
  projectRoot: string
  threadId: string
  runId: string
}): void {
  const settings = AethelHarnessSettings.resolveForProject(args.projectRoot)
  if (!settings.masterEnabled) return
  HarnessThreadState.setThreadActivity(
    args.projectRoot,
    args.threadId,
    nowActivity({ phase: "work", runId: args.runId }),
  )
}

export function onValidationStart(args: { projectRoot: string; threadId: string; runId: string }): void {
  HarnessThreadState.setThreadActivity(
    args.projectRoot,
    args.threadId,
    nowActivity({ phase: "validate", runId: args.runId }),
  )
}

function applyTurnCompleted(args: {
  projectRoot: string
  threadId: string
  runId: string
  taskText: string
  workspaceRoot: string
  changedPaths: ReadonlyArray<string>
  check?: ProjectCheckResult | null
}): void {
  const settings = AethelHarnessSettings.resolveForProject(args.projectRoot)
  if (!settings.masterEnabled) return
  if (!aspectEnabled(settings.aspects, "check")) {
    HarnessThreadState.setThreadActivity(
      args.projectRoot,
      args.threadId,
      nowActivity({ phase: "idle", runId: args.runId }),
    )
    return
  }
  const validator = runPostTurnValidation({
    workspaceRoot: args.workspaceRoot,
    changedPaths: args.changedPaths,
    check: args.check ?? null,
  })
  HarnessThreadState.setPendingReview(args.projectRoot, args.threadId, {
    runId: args.runId,
    validator,
    ownerMark: null,
  })
  HarnessThreadState.setThreadActivity(
    args.projectRoot,
    args.threadId,
    nowActivity({
      phase: "review",
      runId: args.runId,
      validatorOutcome: validator.outcome,
      detailLines: [
        `Check command: ${validator.checkCommand.join(" ")}`,
        validator.testCount != null ? `Tests: ${validator.testCount}` : "Tests: —",
      ],
    }),
  )
}

export function onTurnCompleted(args: {
  projectRoot: string
  threadId: string
  runId: string
  taskText: string
  workspaceRoot: string
  changedPaths: ReadonlyArray<string>
  check?: ProjectCheckResult | null
}): void {
  applyTurnCompleted(args)
}

export async function onTurnCompletedAsync(args: {
  projectRoot: string
  threadId: string
  runId: string
  taskText: string
  workspaceRoot: string
  changedPaths: ReadonlyArray<string>
  check?: ProjectCheckResult | null
}): Promise<void> {
  applyTurnCompleted(args)
}

export function submitOwnerMark(args: {
  projectRoot: string
  threadId: string
  mark: "successful" | "not_successful"
  lessonBody?: string
}): HarnessThreadState.HarnessThreadRecord {
  const record = HarnessThreadState.getThreadRecord(args.projectRoot, args.threadId)
  const pending = record.pendingReview
  const settings = AethelHarnessSettings.resolveForProject(args.projectRoot)
  if (settings.masterEnabled && settings.aspects.remember && pending &&
      shouldStoreLesson(pending.validator.outcome, args.mark)) {
    lessonStore.keep({
      projectKey: args.projectRoot,
      lessonBody: args.lessonBody ?? "Lesson from desktop harness review.",
      validator: pending.validator,
      ownerMark: args.mark,
    })
  }
  return HarnessThreadState.clearReviewAfterMark(args.projectRoot, args.threadId, args.mark)
}