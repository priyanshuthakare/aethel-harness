import test from "node:test"
import assert from "node:assert/strict"
import { resolveHarnessAspects } from "./harnessAspects.ts"

test("resolveHarnessAspects defaults all on", () => {
  const a = resolveHarnessAspects(null)
  assert.equal(a.protect, true)
  assert.equal(a.remember, true)
  assert.equal(a.check, true)
})

test("resolveHarnessAspects can turn check off", () => {
  const a = resolveHarnessAspects({ check: false })
  assert.equal(a.check, false)
  assert.equal(a.protect, true)
})