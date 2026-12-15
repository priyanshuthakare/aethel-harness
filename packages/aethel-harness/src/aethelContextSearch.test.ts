import assert from "node:assert/strict"
import { mkdtempSync, rmSync } from "node:fs"
import { tmpdir } from "node:os"
import { join } from "node:path"
import { test } from "node:test"
import {
  AETHEL_CONTEXT_SEARCH_TOOL_NAME,
  handleAethelContextToolCall,
  openContextBudgetStore,
  resolveContextDbPath,
  searchContext,
} from "./aethelContextSearch.ts"

test("resolveContextDbPath reads file and directory forms", () => {
  assert.equal(resolveContextDbPath({}), null)
  assert.equal(
    resolveContextDbPath({ AETHEL_CONTEXT_DB: "/tmp/ctx.db" }),
    "/tmp/ctx.db",
  )
  assert.equal(
    resolveContextDbPath({ AETHEL_CONTEXT_DB: "/tmp/aethel-ctx" }),
    join("/tmp/aethel-ctx", "context.db"),
  )
})

test("searchContext over in-memory store finds indexed boom", () => {
  const store = openContextBudgetStore({ inMemory: true })
  assert.ok(store)
  try {
    const text = "error: boom\n".repeat(4000)
    store.presentToolResult("call-1", text)
    const hits = searchContext({ query: "boom", store })
    assert.equal(hits[0]?.callId, "call-1")
    assert.match(hits[0]?.snippet ?? "", /boom/i)
  } finally {
    store.close()
  }
})

test("searchContext opens AETHEL_CONTEXT_DB and closes transient store", () => {
  const dir = mkdtempSync(join(tmpdir(), "aethel-search-"))
  const db = join(dir, "context.db")
  try {
    const writer = openContextBudgetStore({ dbPath: db })
    assert.ok(writer)
    writer.presentToolResult("demo", "error: boom\n".repeat(4000))
    writer.close()

    const hits = searchContext({
      query: "boom",
      env: { AETHEL_CONTEXT_DB: db },
    })
    assert.equal(hits[0]?.callId, "demo")
  } finally {
    rmSync(dir, { recursive: true, force: true })
  }
})

test("handleAethelContextToolCall returns JSON hits", () => {
  const store = openContextBudgetStore({ inMemory: true })
  assert.ok(store)
  try {
    store.presentToolResult("s1", "needle uniquetoken\n".repeat(3000))
    const result = handleAethelContextToolCall(
      {
        name: AETHEL_CONTEXT_SEARCH_TOOL_NAME,
        arguments: { query: "uniquetoken", limit: 3 },
      },
      { store },
    )
    assert.equal(result.isError, undefined)
    const parsed = JSON.parse(result.content[0]!.text) as {
      hits: Array<{ callId: string }>
    }
    assert.equal(parsed.hits[0]?.callId, "s1")
  } finally {
    store.close()
  }
})

test("handleAethelContextToolCall rejects unknown tool names", () => {
  const result = handleAethelContextToolCall({ name: "other" })
  assert.equal(result.isError, true)
})
