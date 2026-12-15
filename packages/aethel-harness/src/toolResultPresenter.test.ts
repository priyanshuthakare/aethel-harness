import assert from "node:assert/strict"
import { mkdtempSync, rmSync } from "node:fs"
import { tmpdir } from "node:os"
import { join } from "node:path"
import { test } from "node:test"
import { CONTEXT_BUDGET } from "./constants.ts"
import { ContextBudgetStore } from "./contextBudgetStore.ts"
import { maybePresentTurnItemUpdated, present } from "./toolResultPresenter.ts"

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

test("maybePresentTurnItemUpdated stubs command_execution when harness on", () => {
  const text = "boom\n".repeat(4000)
  const event = {
    type: "turn_item.updated" as const,
    sessionScoped: false,
    turnItem: {
      id: "item-1",
      type: "command_execution",
      output: text,
    },
  }
  const off = maybePresentTurnItemUpdated(event, false)
  assert.equal(off.turnItem.output, text)

  const on = maybePresentTurnItemUpdated(event, true)
  assert.notEqual(on.turnItem.output, text)
  assert.match(String(on.turnItem.output), /\[aethel-context\] call_id=item-1/)
})

test("maybePresentTurnItemUpdated ignores non-command items", () => {
  const event = {
    type: "turn_item.updated" as const,
    turnItem: { id: "x", type: "file_change", output: "x".repeat(20_000) },
  }
  assert.equal(maybePresentTurnItemUpdated(event, true), event)
})

test("maybePresentTurnItemUpdated options.store indexes for search", () => {
  const dir = mkdtempSync(join(tmpdir(), "aethel-pres-opts-"))
  const store = new ContextBudgetStore(join(dir, "c.db"))
  try {
    const text = "error: boom\n".repeat(4000)
    const event = {
      type: "turn_item.updated" as const,
      turnItem: {
        id: "item-store",
        type: "command_execution",
        output: text,
      },
    }
    const on = maybePresentTurnItemUpdated(event, {
      aethelHarnessEnabled: true,
      store,
    })
    assert.match(String(on.turnItem.output), /\[aethel-context\] call_id=item-store/)
    assert.ok(store.search("boom").some((h) => h.callId === "item-store"))
  } finally {
    store.close()
    rmSync(dir, { recursive: true, force: true })
  }
})

test("present with ContextBudgetStore indexes for search", () => {
  const dir = mkdtempSync(join(tmpdir(), "aethel-pres-"))
  const store = new ContextBudgetStore(join(dir, "c.db"))
  try {
    const text = "error: boom\n".repeat(4000)
    const presented = present({
      aethelHarnessEnabled: true,
      callId: "s1",
      text,
      store,
    })
    assert.match(presented, /\[aethel-context\]/)
    assert.ok(store.search("boom").some((h) => h.callId === "s1"))
  } finally {
    store.close()
    rmSync(dir, { recursive: true, force: true })
  }
})
