import { createHash, randomUUID } from "node:crypto"
import { contentTokens, isConversationalTask } from "./conversationalTask.ts"
import { rejectSecrets } from "./harnessSecrets.ts"
import type { ValidatorOutcome, ValidatorRecord } from "./turnValidator.ts"
import { lessonEligible } from "./turnValidator.ts"

export type OwnerMark = "successful" | "not_successful"

export type HarnessLesson = {
  readonly id: string
  readonly projectKey: string
  readonly kind: "procedural"
  readonly status: "verified"
  readonly sensitivity: "private"
  readonly body: string
  readonly source: string
  readonly provenance: string
  readonly tags: ReadonlyArray<string>
  readonly updated: string
}

export type LessonEvidence = {
  readonly validator: ValidatorRecord
  readonly ownerMark: OwnerMark | null
  readonly storedAt: string
}

const MAX_LESSON_BODY = 12_000

export function filterRetrievedLessons(
  task: string,
  lessons: ReadonlyArray<HarnessLesson>,
  limit = 5,
): HarnessLesson[] {
  if (isConversationalTask(task)) return []
  const tokens = contentTokens(task)
  const selected: HarnessLesson[] = []
  for (const lesson of lessons) {
    if (lesson.kind !== "procedural" || lesson.status !== "verified" || lesson.sensitivity !== "private") {
      continue
    }
    if (tokens.size > 0) {
      const body = lesson.body.toLowerCase()
      if (![...tokens].some((tok) => body.includes(tok))) continue
    }
    selected.push(lesson)
    if (selected.length >= limit) break
  }
  return selected
}

export function shouldStoreLesson(outcome: ValidatorOutcome, ownerMark: OwnerMark | null): boolean {
  return lessonEligible(outcome) && ownerMark === "successful"
}

export function buildLessonDraft(args: {
  projectKey: string
  body: string
  source?: string
  provenance?: string
  tags?: ReadonlyArray<string>
  now?: string
}): HarnessLesson {
  const body = args.body.trim()
  if (!body || body.length > MAX_LESSON_BODY) {
    throw new Error("Lesson body must be 1 to 12000 characters")
  }
  const source = (args.source ?? "lesson").trim()
  const provenance = (args.provenance ?? "owner_kept_after_validator_pass").trim()
  if (!source || !provenance) throw new Error("Lesson source and provenance are required")
  rejectSecrets([args.projectKey, body, source, provenance, ...(args.tags ?? [])].join(" "))
  const updated = args.now ?? new Date().toISOString()
  const digest = createHash("sha256")
    .update(JSON.stringify([args.projectKey, "procedural", body, source, provenance, args.tags ?? []]))
    .digest("hex")
  return {
    id: digest.slice(0, 32),
    projectKey: args.projectKey,
    kind: "procedural",
    status: "verified",
    sensitivity: "private",
    body,
    source,
    provenance,
    tags: [...(args.tags ?? [])],
    updated,
  }
}

export function createEvidenceRecord(args: {
  validator: ValidatorRecord
  ownerMark: OwnerMark | null
  now?: string
}): LessonEvidence {
  return {
    validator: args.validator,
    ownerMark: args.ownerMark,
    storedAt: args.now ?? new Date().toISOString(),
  }
}

/** Simple in-memory lesson store for tests and desktop wiring. */
export class InMemoryLessonStore {
  private readonly lessons = new Map<string, HarnessLesson>()
  private readonly evidence = new Map<string, LessonEvidence>()

  list(projectKey: string): HarnessLesson[] {
    return [...this.lessons.values()]
      .filter((l) => l.projectKey === projectKey)
      .sort((a, b) => (a.updated < b.updated ? 1 : -1))
  }

  keep(args: {
    projectKey: string
    lessonBody: string
    validator: ValidatorRecord
    ownerMark: OwnerMark | null
  }): HarnessLesson | null {
    const evidence = createEvidenceRecord({
      validator: args.validator,
      ownerMark: args.ownerMark,
    })
    this.evidence.set(args.validator.digest, evidence)
    if (!shouldStoreLesson(args.validator.outcome, args.ownerMark)) return null
    const draft = buildLessonDraft({
      projectKey: args.projectKey,
      body: args.lessonBody,
    })
    const lesson: HarnessLesson = { ...draft, id: randomUUID().replace(/-/g, "") }
    this.lessons.set(lesson.id, lesson)
    return lesson
  }

  getEvidence(digest: string): LessonEvidence | undefined {
    return this.evidence.get(digest)
  }
}