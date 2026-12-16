#!/usr/bin/env node
/**
 * Model-free demo: ContextBudgetStore indexes a ~20KB tool body and search hits.
 * No live model sessions.
 */
import assert from "node:assert/strict"
import { mkdtempSync, rmSync } from "node:fs"
import { tmpdir } from "node:os"
import { join } from "node:path"
import { ContextBudgetStore } from "../packages/aethel-harness/src/contextBudgetStore.ts"

const dir = mkdtempSync(join(tmpdir(), "aethel-ctx-demo-"))
const db = join(dir, "context.db")
try {
  const store = new ContextBudgetStore(db)
  const text = "error: boom\n".repeat(4000)
  assert.ok(Buffer.byteLength(text, "utf8") >= 20_000)
  const presented = store.presentToolResult("demo1", text)
  const presentedBytes = Buffer.byteLength(presented, "utf8")
  console.log("presented_bytes:", presentedBytes)
  assert.ok(presentedBytes <= 2048)
  const hits = store.search("boom")
  console.log("hits:", hits.length, "callId:", hits[0]?.callId)
  assert.equal(hits[0]?.callId, "demo1")
  store.close()
  console.log("demo_context_store: ok")
} finally {
  rmSync(dir, { recursive: true, force: true })
}
