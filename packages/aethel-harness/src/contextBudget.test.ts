import assert from "node:assert/strict"
import { test } from "node:test"
import { decidePreTool, presentToolResult } from "./contextBudget.ts"
import { CONTEXT_BUDGET } from "./constants.ts"

test("presentToolResult returns raw text under REPLACE_TRIGGER_BYTES", () => {
  const text = "hello"
  assert.equal(presentToolResult("c1", text), text)
})

test("presentToolResult stubs outputs above REPLACE_TRIGGER_BYTES", () => {
  const text = "x".repeat(CONTEXT_BUDGET.REPLACE_TRIGGER_BYTES + 1)
  const presented = presentToolResult("call-9", text)
  assert.match(presented, /\[aethel-context\] call_id=call-9/)
  assert.match(presented, /full output indexed/)
  const presentedBytes = Buffer.byteLength(presented, "utf8")
  assert.ok(presentedBytes < text.length)
  assert.ok(presentedBytes <= CONTEXT_BUDGET.REPLACE_RETURN_BYTES + 200)
})

test("decidePreTool denies unranged Read over OUTPUT_CAP", () => {
  const denied = decidePreTool("Read", CONTEXT_BUDGET.OUTPUT_CAP + 1, false)
  assert.equal(denied.action, "deny_rewrite")
  assert.match(denied.reason, /OUTPUT_CAP|ranged/i)

  const allowedRanged = decidePreTool("Read", CONTEXT_BUDGET.OUTPUT_CAP + 1, true)
  assert.equal(allowedRanged.action, "allow")

  const allowedSmall = decidePreTool("Read", CONTEXT_BUDGET.OUTPUT_CAP, false)
  assert.equal(allowedSmall.action, "allow")
})
