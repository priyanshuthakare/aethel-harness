/**
 * Per-thread harness activity and pending review (Aethel-owned JSON store).
 */
import { readFileSync, mkdirSync, writeFileSync, existsSync } from "node:fs"
import { dirname, join } from "node:path"
import {
  initialHarnessActivity,
  type HarnessThreadActivity,
} from "@aethel/harness"
import type { OwnerMark, ValidatorRecord } from "@aethel/harness"

export type HarnessPendingReview = {
  readonly runId: string
  readonly validator: ValidatorRecord
  readonly ownerMark: OwnerMark | null
}

export type HarnessThreadRecord = {
  readonly activity: HarnessThreadActivity
  readonly pendingReview: HarnessPendingReview | null
}

type StoreFile = {
  threads: Record<string, HarnessThreadRecord>
}

function storePath(projectRoot: string): string {
  return join(projectRoot, ".aethel", "harness-thread-state.json")
}

function readStore(projectRoot: string): StoreFile {
  const path = storePath(projectRoot)
  try {
    if (!existsSync(path)) return { threads: {} }
    const raw = JSON.parse(readFileSync(path, "utf8")) as StoreFile
    return { threads: raw.threads ?? {} }
  } catch {
    return { threads: {} }
  }
}

function writeStore(projectRoot: string, store: StoreFile): void {
  const path = storePath(projectRoot)
  mkdirSync(dirname(path), { recursive: true })
  writeFileSync(path, `${JSON.stringify(store, null, 2)}\n`, "utf8")
}

export function getThreadRecord(
  projectRoot: string,
  threadId: string,
): HarnessThreadRecord {
  const store = readStore(projectRoot)
  return (
    store.threads[threadId] ?? {
      activity: initialHarnessActivity(),
      pendingReview: null,
    }
  )
}

export function setThreadActivity(
  projectRoot: string,
  threadId: string,
  activity: HarnessThreadActivity,
): void {
  const store = readStore(projectRoot)
  const prev = store.threads[threadId] ?? {
    activity: initialHarnessActivity(),
    pendingReview: null,
  }
  store.threads[threadId] = { ...prev, activity }
  writeStore(projectRoot, store)
}

export function setPendingReview(
  projectRoot: string,
  threadId: string,
  pending: HarnessPendingReview | null,
): void {
  const store = readStore(projectRoot)
  const prev = store.threads[threadId] ?? {
    activity: initialHarnessActivity(),
    pendingReview: null,
  }
  store.threads[threadId] = { ...prev, pendingReview: pending }
  writeStore(projectRoot, store)
}

export function clearReviewAfterMark(
  projectRoot: string,
  threadId: string,
  ownerMark: OwnerMark,
): HarnessThreadRecord {
  const store = readStore(projectRoot)
  const prev = store.threads[threadId]
  if (!prev?.pendingReview) {
    return getThreadRecord(projectRoot, threadId)
  }
  const next: HarnessThreadRecord = {
    activity: {
      phase: "idle",
      updatedAt: new Date().toISOString(),
      validatorOutcome: prev.pendingReview.validator.outcome,
      detailLines: [`Owner mark: ${ownerMark}`],
    },
    pendingReview: null,
  }
  store.threads[threadId] = next
  writeStore(projectRoot, store)
  return next
}