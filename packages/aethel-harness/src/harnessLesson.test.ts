import assert from "node:assert/strict"
import { test } from "node:test"
import {
  buildLessonDraft,
  filterRetrievedLessons,
  InMemoryLessonStore,
  shouldStoreLesson,
  type HarnessLesson,
} from "./harnessLesson.ts"
import type { ValidatorRecord } from "./turnValidator.ts"
import { validateTurn } from "./turnValidator.ts"

function lesson(body: string, projectKey = "demo"): HarnessLesson {
  return {
    id: "a",
    projectKey,
    kind: "procedural",
    status: "verified",
    sensitivity: "private",
    body,
    source: "harness_lesson",
    provenance: "test",
    tags: [],
    updated: "2026-01-01T00:00:00.000Z",
  }
}

const passValidator: ValidatorRecord = validateTurn({
  workspaceRoot: "/tmp/ws",
  changedPaths: ["price.py"],
  check: { started: true, exitCode: 0, testCount: 2, hasTestsDir: true },
})

test("greetings retrieve no lessons", () => {
  const lessons = [lesson("Always run the importer tests after editing price.py")]
  assert.deepEqual(filterRetrievedLessons("hi", lessons), [])
})

test("retrieval matches task tokens in lesson body up to five", () => {
  const lessons = [
    lesson("Importer totals live in price.py; run unittest after edits"),
    lesson("Unrelated docker notes"),
  ]
  const got = filterRetrievedLessons("fix importer totals in price.py", lessons)
  assert.equal(got.length, 1)
  assert.match(got[0].body, /price\.py/)
})

test("keep only when validator passed and owner marked successful", () => {
  assert.equal(shouldStoreLesson("pass", "successful"), true)
  assert.equal(shouldStoreLesson("pass", "not_successful"), false)
  assert.equal(shouldStoreLesson("fail", "successful"), false)
  assert.equal(shouldStoreLesson("unmeasured", "successful"), false)
  assert.equal(shouldStoreLesson("pass", null), false)
})

test("store always records evidence even when lesson is rejected", () => {
  const store = new InMemoryLessonStore()
  const kept = store.keep({
    projectKey: "demo",
    lessonBody: "Run tests after editing price.py",
    validator: passValidator,
    ownerMark: "not_successful",
  })
  assert.equal(kept, null)
  assert.ok(store.getEvidence(passValidator.digest))
})

test("lesson body rejects secrets", () => {
  assert.throws(
    () => buildLessonDraft({ projectKey: "demo", body: "token ghp_abcdef1234567890" }),
    /secret material/,
  )
})

test("store keeps lesson when pass and successful", () => {
  const store = new InMemoryLessonStore()
  const kept = store.keep({
    projectKey: "demo",
    lessonBody: "Run tests after editing price.py",
    validator: passValidator,
    ownerMark: "successful",
  })
  assert.ok(kept)
  assert.equal(store.list("demo").length, 1)
})