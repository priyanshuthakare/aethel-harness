#!/usr/bin/env node
/**
 * Model-free demo: aethel-context search via package helpers + AETHEL_CONTEXT_DB.
 * No live model sessions. MCP process registration is follow-up; search works now.
 */
import assert from "node:assert/strict"
import { mkdtempSync, rmSync } from "node:fs"
import { tmpdir } from "node:os"
import { join } from "node:path"
import {
  AETHEL_CONTEXT_SEARCH_TOOL_NAME,
  handleAethelContextToolCall,
  openContextBudgetStore,
  searchContext,
} from "../packages/aethel-harness/src/aethelContextSearch.ts"

const dir = mkdtempSync(join(tmpdir(), "aethel-ctx-search-"))
const db = join(dir, "context.db")
const prev = process.env.AETHEL_CONTEXT_DB
process.env.AETHEL_CONTEXT_DB = db

try {
  const store = openContextBudgetStore({ dbPath: db })
  assert.ok(store)
  const text = "error: boom uniqueneedle\n".repeat(4000)
  assert.ok(Buffer.byteLength(text, "utf8") >= 20_000)
  const presented = store.presentToolResult("demo-search", text)
  assert.match(presented, /\[aethel-context\]/)
  store.close()

  const hits = searchContext({
    query: "uniqueneedle",
    env: { AETHEL_CONTEXT_DB: db },
  })
  console.log("searchContext hits:", hits.length, "callId:", hits[0]?.callId)
  assert.equal(hits[0]?.callId, "demo-search")

  const tool = handleAethelContextToolCall(
    {
      name: AETHEL_CONTEXT_SEARCH_TOOL_NAME,
      arguments: { query: "boom", limit: 2 },
    },
    { env: { AETHEL_CONTEXT_DB: db } },
  )
  assert.equal(tool.isError, undefined)
  const parsed = JSON.parse(tool.content[0].text)
  console.log("tool hits:", parsed.hits?.length)
  assert.equal(parsed.hits[0]?.callId, "demo-search")

  console.log("demo_aethel_context_search: ok")
} finally {
  if (prev === undefined) {
    delete process.env.AETHEL_CONTEXT_DB
  } else {
    process.env.AETHEL_CONTEXT_DB = prev
  }
  rmSync(dir, { recursive: true, force: true })
}
