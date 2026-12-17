import assert from "node:assert/strict"
import { mkdtempSync, rmSync } from "node:fs"
import { tmpdir } from "node:os"
import { join } from "node:path"
import { test } from "node:test"
import { CONTEXT_BUDGET } from "./constants.ts"
import { ContextBudgetStore } from "./contextBudgetStore.ts"

test("ContextBudgetStore stubs large output and search finds boom", () => {
  const dir = mkdtempSync(join(tmpdir(), "aethel-ctx-"))
  const db = join(dir, "context.db")
  try {
    const store = new ContextBudgetStore(db)
    const text = "error: boom\n".repeat(4000)
    assert.ok(Buffer.byteLength(text, "utf8") >= 20_000)
    const presented = store.presentToolResult("demo1", text)
    assert.match(presented, /full output indexed/)
    const bytes = Buffer.byteLength(presented, "utf8")
    assert.ok(bytes <= 2048, `presented ${bytes} bytes`)
    assert.match(presented, /\[aethel-context\] call_id=demo1/)
    const hits = store.search("boom")
    assert.ok(hits.length >= 1)
    assert.equal(hits[0]?.callId, "demo1")
    assert.match(hits[0]?.snippet ?? "", /boom/i)
    store.close()
  } finally {
    rmSync(dir, { recursive: true, force: true })
  }
})

test("ContextBudgetStore passes through small bodies without indexing need", () => {
  const dir = mkdtempSync(join(tmpdir(), "aethel-ctx-"))
  const db = join(dir, "context.db")
  try {
    const store = new ContextBudgetStore(db)
    const text = "hello"
    assert.equal(store.presentToolResult("c1", text), text)
    assert.equal(store.search("hello").length, 0)
    store.close()
  } finally {
    rmSync(dir, { recursive: true, force: true })
  }
})

test("ContextBudgetStore decidePreTool mirrors constants OUTPUT_CAP", () => {
  const dir = mkdtempSync(join(tmpdir(), "aethel-ctx-"))
  const db = join(dir, "context.db")
  try {
    const store = new ContextBudgetStore(db)
    const denied = store.decidePreTool(
      "Read",
      CONTEXT_BUDGET.OUTPUT_CAP + 1,
      false,
    )
    assert.equal(denied.action, "deny_rewrite")
    store.close()
  } finally {
    rmSync(dir, { recursive: true, force: true })
  }
})
