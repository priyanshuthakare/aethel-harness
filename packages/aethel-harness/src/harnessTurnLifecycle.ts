/**
 * Model-free harness turn lifecycle: retrieve references, validate, keep with evidence.
 */
import { filterRetrievedLessons, InMemoryLessonStore, shouldStoreLesson, type HarnessLesson, type OwnerMark } from "./harnessLesson.ts"
import { isConversationalTask } from "./conversationalTask.ts"
import { validateTurn, type ProjectCheckResult, type ValidateTurnInput, type ValidatorRecord } from "./turnValidator.ts"

export type LessonReferenceLine = {
  readonly memory: string
  readonly source: string
  readonly text: string
}

export function retrieveLessonReferences(
  task: string,
  lessons: ReadonlyArray<HarnessLesson>,
): LessonReferenceLine[] {
  if (isConversationalTask(task)) return []
  return filterRetrievedLessons(task, lessons).map((lesson) => ({
    memory: lesson.id,
    source: lesson.source,
    text: lesson.body.slice(0, 1500),
  }))
}

export function runPostTurnValidation(input: ValidateTurnInput): ValidatorRecord {
  return validateTurn(input)
}

export function completeKeepStep(args: {
  store: InMemoryLessonStore
  projectKey: string
  lessonBody: string
  validator: ValidatorRecord
  ownerMark: OwnerMark | null
}): HarnessLesson | null {
  return args.store.keep({
    projectKey: args.projectKey,
    lessonBody: args.lessonBody,
    validator: args.validator,
    ownerMark: args.ownerMark,
  })
}

export type HarnessTurnSnapshot = {
  readonly harnessEnabled: true
  readonly references: LessonReferenceLine[]
  readonly validator: ValidatorRecord
  readonly keptLesson: HarnessLesson | null
  readonly storeLesson: boolean
}

export type HarnessOffTurnSnapshot = {
  readonly harnessEnabled: false
}

export function harnessTurnSnapshotWhenEnabled(
  harnessEnabled: boolean,
  args: Parameters<typeof harnessTurnSnapshot>[0],
): HarnessTurnSnapshot | HarnessOffTurnSnapshot {
  if (!harnessEnabled) return { harnessEnabled: false }
  return { ...harnessTurnSnapshot(args), harnessEnabled: true as const }
}

export function harnessTurnSnapshot(args: {
  task: string
  lessons: ReadonlyArray<HarnessLesson>
  validateInput: ValidateTurnInput
  store: InMemoryLessonStore
  projectKey: string
  lessonBody: string
  ownerMark: OwnerMark | null
}): HarnessTurnSnapshot {
  const references = retrieveLessonReferences(args.task, args.lessons)
  const validator = runPostTurnValidation(args.validateInput)
  const keptLesson = completeKeepStep({
    store: args.store,
    projectKey: args.projectKey,
    lessonBody: args.lessonBody,
    validator,
    ownerMark: args.ownerMark,
  })
  return {
    harnessEnabled: true,
    references,
    validator,
    keptLesson,
    storeLesson: shouldStoreLesson(validator.outcome, args.ownerMark),
  }
}

export type { ProjectCheckResult, OwnerMark, HarnessLesson, ValidatorRecord }