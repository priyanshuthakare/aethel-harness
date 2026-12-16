#!/usr/bin/env node
/**
 * Model-free proof of harness validator + lesson keep/retrieve (slice 1).
 */
import { harnessTurnSnapshotWhenEnabled } from "../packages/aethel-harness/src/harnessTurnLifecycle.ts"
import { InMemoryLessonStore } from "../packages/aethel-harness/src/harnessLesson.ts"
import { DEFAULT_PROJECT_CHECK } from "../packages/aethel-harness/src/turnValidator.ts"

const store = new InMemoryLessonStore()
const lessonBody = "After importer edits in price.py, run the project unittest suite."
const first = harnessTurnSnapshotWhenEnabled(true, {
  task: "fix importer totals in price.py",
  lessons: [],
  validateInput: {
    workspaceRoot: process.cwd(),
    changedPaths: ["price.py"],
    check: {
      started: true,
      exitCode: 0,
      testCount: 2,
      hasTestsDir: true,
      command: DEFAULT_PROJECT_CHECK,
    },
  },
  store,
  projectKey: "smoke",
  lessonBody,
  ownerMark: "successful",
})

if (first.harnessEnabled !== true || first.validator.outcome !== "pass" || !first.keptLesson) {
  console.error("first turn: expected pass + kept lesson", first)
  process.exit(1)
}

const second = harnessTurnSnapshotWhenEnabled(true, {
  task: "fix importer totals in price.py",
  lessons: store.list("smoke"),
  validateInput: { workspaceRoot: process.cwd(), changedPaths: [], check: null },
  store,
  projectKey: "smoke",
  lessonBody: "ignored",
  ownerMark: null,
})

if (second.harnessEnabled !== true || second.references.length < 1) {
  console.error("second turn: expected retrieved lesson reference", second)
  process.exit(1)
}

const greeting = harnessTurnSnapshotWhenEnabled(true, {
  task: "hi",
  lessons: store.list("smoke"),
  validateInput: { workspaceRoot: process.cwd(), changedPaths: [], check: null },
  store,
  projectKey: "smoke",
  lessonBody: "ignored",
  ownerMark: "successful",
})

if (greeting.harnessEnabled !== true || greeting.references.length !== 0) {
  console.error("greeting: expected no lesson references", greeting)
  process.exit(1)
}

console.log("demo_harness_validator_loop: ok")