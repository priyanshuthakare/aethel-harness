import assert from "node:assert/strict"
import { mkdtempSync, mkdirSync, rmSync, writeFileSync } from "node:fs"
import { tmpdir } from "node:os"
import { join } from "node:path"
import { test } from "node:test"
import { lessonEligible, validateTurn } from "./turnValidator.ts"

const workspace = mkdtempSync(join(tmpdir(), "aethel-validator-"))

test("pass when paths stay in workspace and tests passed", () => {
  const result = validateTurn({
    workspaceRoot: workspace,
    changedPaths: ["src/foo.py"],
    check: { started: true, exitCode: 0, testCount: 3, hasTestsDir: true },
  })
  assert.equal(result.outcome, "pass")
  assert.ok(lessonEligible(result.outcome))
  assert.match(result.digest, /^[a-f0-9]{64}$/)
})

test("fail when a changed path escapes the workspace", () => {
  const result = validateTurn({
    workspaceRoot: workspace,
    changedPaths: ["../outside.py"],
    check: { started: true, exitCode: 0, testCount: 1, hasTestsDir: true },
  })
  assert.equal(result.outcome, "fail")
})

test("fail when a changed path hits the eval fence", () => {
  const result = validateTurn({
    workspaceRoot: workspace,
    changedPaths: ["benchmarks/personal/private/secret.txt"],
    check: { started: true, exitCode: 0, testCount: 1, hasTestsDir: true },
  })
  assert.equal(result.outcome, "fail")
})

test("unmeasured when there are no changes and no check", () => {
  const result = validateTurn({
    workspaceRoot: workspace,
    changedPaths: [],
    check: null,
  })
  assert.equal(result.outcome, "unmeasured")
  assert.equal(lessonEligible(result.outcome), false)
})

test("unmeasured when tests collected zero cases", () => {
  const result = validateTurn({
    workspaceRoot: workspace,
    changedPaths: ["README.md"],
    check: { started: true, exitCode: 0, testCount: 0, hasTestsDir: true },
  })
  assert.equal(result.outcome, "unmeasured")
})

test("fail when the project check exits nonzero", () => {
  const result = validateTurn({
    workspaceRoot: workspace,
    changedPaths: ["price.py"],
    check: { started: true, exitCode: 1, testCount: 2, hasTestsDir: true },
  })
  assert.equal(result.outcome, "fail")
})

test("unmeasured when the project has no tests directory", () => {
  const result = validateTurn({
    workspaceRoot: workspace,
    changedPaths: ["price.py"],
    check: { started: true, exitCode: 0, testCount: 1, hasTestsDir: false },
  })
  assert.equal(result.outcome, "unmeasured")
})

rmSync(workspace, { recursive: true, force: true })