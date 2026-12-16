import assert from "node:assert/strict"
import { test } from "node:test"
import { harnessTurnSnapshot, harnessTurnSnapshotWhenEnabled } from "./harnessTurnLifecycle.ts"
import { InMemoryLessonStore, type HarnessLesson } from "./harnessLesson.ts"

function lesson(body: string): HarnessLesson {
  return {
    id: "mem1",
    projectKey: "demo",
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

test("harness off does not retrieve validate or keep", () => {
  const off = harnessTurnSnapshotWhenEnabled(false, {
    task: "fix price.py",
    lessons: [lesson("price.py guidance")],
    validateInput: {
      workspaceRoot: "/tmp/ws",
      changedPaths: ["price.py"],
      check: { started: true, exitCode: 0, testCount: 1, hasTestsDir: true },
    },
    store: new InMemoryLessonStore(),
    projectKey: "demo",
    lessonBody: "x",
    ownerMark: "successful",
  })
  assert.equal(off.harnessEnabled, false)
})

test("greeting turn skips references and cannot keep unmeasured lessons", () => {
  const snapshot = harnessTurnSnapshot({
    task: "hi",
    lessons: [lesson("price.py importer guidance")],
    validateInput: { workspaceRoot: "/tmp/ws", changedPaths: [], check: null },
    store: new InMemoryLessonStore(),
    projectKey: "demo",
    lessonBody: "ignored",
    ownerMark: "successful",
  })
  assert.deepEqual(snapshot.references, [])
  assert.equal(snapshot.harnessEnabled, true)
  assert.equal(snapshot.validator.outcome, "unmeasured")
  assert.equal(snapshot.keptLesson, null)
  assert.equal(snapshot.storeLesson, false)
})

test("productive turn can retrieve and keep after pass", () => {
  const snapshot = harnessTurnSnapshot({
    task: "fix importer totals in price.py",
    lessons: [lesson("After price.py edits run python -m unittest discover -s tests")],
    validateInput: {
      workspaceRoot: "/tmp/ws",
      changedPaths: ["price.py"],
      check: { started: true, exitCode: 0, testCount: 4, hasTestsDir: true },
    },
    store: new InMemoryLessonStore(),
    projectKey: "demo",
    lessonBody: "Run unittest after price.py importer edits",
    ownerMark: "successful",
  })
  assert.equal(snapshot.references.length, 1)
  assert.equal(snapshot.validator.outcome, "pass")
  assert.ok(snapshot.keptLesson)
})