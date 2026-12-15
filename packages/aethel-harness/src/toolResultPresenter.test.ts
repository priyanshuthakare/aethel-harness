import assert from "node:assert/strict"
import { test } from "node:test"
import { CONTEXT_BUDGET } from "./constants.ts"
import { present } from "./toolResultPresenter.ts"

test("present returns raw when harness disabled", () => {
  const text = "x".repeat(CONTEXT_BUDGET.REPLACE_TRIGGER_BYTES + 5000)
  assert.equal(
    present({ aethelHarnessEnabled: false, callId: "c1", text }),
    text,
  )
})

test("present stubs large outputs when harness enabled (20KB → ≤2KB)", () => {
  const text = "boom\n".repeat(4000) // ~20KB
  assert.ok(Buffer.byteLength(text, "utf8") >= 20_000)
  const presented = present({
    aethelHarnessEnabled: true,
    callId: "demo",
    text,
  })
  const bytes = Buffer.byteLength(presented, "utf8")
  assert.ok(bytes <= 2048, `presented ${bytes} bytes, want ≤2048`)
  assert.match(presented, /\[aethel-context\] call_id=demo/)
  assert.match(presented, /boom/)
})
