/**
 * Model-free post-turn validator for the harness lesson loop.
 */
import * as NodePath from "node:path"
import { createHash } from "node:crypto"
import { isForbiddenMountPath } from "./evalFence.ts"

export const DEFAULT_PROJECT_CHECK = ["python3", "-B", "-m", "unittest", "discover", "-s", "tests"] as const

export type ValidatorOutcome = "pass" | "fail" | "unmeasured"

export type ProjectCheckResult = {
  readonly started: boolean
  readonly exitCode?: number
  readonly testCount?: number
  readonly timedOut?: boolean
  readonly hasTestsDir?: boolean
  readonly command?: ReadonlyArray<string>
}

export type ValidateTurnInput = {
  readonly workspaceRoot: string
  readonly changedPaths: ReadonlyArray<string>
  readonly check?: ProjectCheckResult | null
}

export type ValidatorRecord = {
  readonly outcome: ValidatorOutcome
  readonly changedPaths: ReadonlyArray<string>
  readonly checkCommand: ReadonlyArray<string>
  readonly exitCode: number | null
  readonly testCount: number | null
  readonly digest: string
}

function normalizeUnderRoot(workspaceRoot: string, candidate: string): string | null {
  const root = NodePath.resolve(workspaceRoot)
  const abs = NodePath.resolve(root, candidate)
  const rel = NodePath.relative(root, abs)
  if (rel.startsWith("..") || NodePath.isAbsolute(rel)) return null
  return rel.split(NodePath.sep).join("/")
}

function recordPayload(input: ValidateTurnInput, outcome: ValidatorOutcome): Omit<ValidatorRecord, "digest"> {
  const check = input.check ?? null
  return {
    outcome,
    changedPaths: [...input.changedPaths],
    checkCommand: [...(check?.command ?? DEFAULT_PROJECT_CHECK)],
    exitCode: check?.started ? (check.exitCode ?? null) : null,
    testCount: check?.started ? (check.testCount ?? null) : null,
  }
}

function digestRecord(body: Omit<ValidatorRecord, "digest">): string {
  return createHash("sha256").update(JSON.stringify(body)).digest("hex")
}

export function validateTurn(input: ValidateTurnInput): ValidatorRecord {
  const normalized: string[] = []
  for (const path of input.changedPaths) {
    const rel = normalizeUnderRoot(input.workspaceRoot, path)
    if (!rel) {
      const body = recordPayload(input, "fail")
      return { ...body, digest: digestRecord(body) }
    }
    if (isForbiddenMountPath(rel)) {
      const body = recordPayload(input, "fail")
      return { ...body, digest: digestRecord(body) }
    }
    normalized.push(rel)
  }

  const check = input.check ?? null
  const hasChanges = normalized.length > 0
  if (!hasChanges && (!check || !check.started)) {
    const body = recordPayload(input, "unmeasured")
    return { ...body, digest: digestRecord(body) }
  }

  if (!check || !check.started) {
    const body = recordPayload({ ...input, changedPaths: normalized }, "unmeasured")
    return { ...body, digest: digestRecord(body) }
  }

  if (check.hasTestsDir === false) {
    const body = recordPayload({ ...input, changedPaths: normalized }, "unmeasured")
    return { ...body, digest: digestRecord(body) }
  }

  if (check.timedOut || (check.exitCode ?? 1) !== 0) {
    const body = recordPayload({ ...input, changedPaths: normalized }, "fail")
    return { ...body, digest: digestRecord(body) }
  }

  if ((check.testCount ?? 0) < 1) {
    const body = recordPayload({ ...input, changedPaths: normalized }, "unmeasured")
    return { ...body, digest: digestRecord(body) }
  }

  const body = recordPayload({ ...input, changedPaths: normalized }, "pass")
  return { ...body, digest: digestRecord(body) }
}

export function lessonEligible(outcome: ValidatorOutcome): boolean {
  return outcome === "pass"
}