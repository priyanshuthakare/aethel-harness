#!/usr/bin/env node
/**
 * Minimal stdio MCP server for `aethel-context` (Approach B′).
 * Speaks JSON-RPC 2.0 over stdin/stdout for initialize / tools/list / tools/call.
 * Backed by @aethel/harness handleAethelContextToolCall (AETHEL_CONTEXT_DB).
 *
 * T3 registration example (project MCP / settings):
 *   "aethel-context": {
 *     "command": "node",
 *     "args": ["--experimental-strip-types", "--experimental-sqlite",
 *              "/path/to/aethel-harness/scripts/aethel_context_mcp_server.mjs"],
 *     "env": { "AETHEL_CONTEXT_DB": "/path/to/context.db" }
 *   }
 */
import { createInterface } from "node:readline"
import {
  AETHEL_CONTEXT_SEARCH_TOOL,
  AETHEL_CONTEXT_SERVER_NAME,
  handleAethelContextToolCall,
  openContextBudgetStore,
} from "../packages/aethel-harness/src/aethelContextSearch.ts"

const store =
  openContextBudgetStore({ inMemory: false }) ??
  openContextBudgetStore({ inMemory: true })

function write(msg) {
  process.stdout.write(`${JSON.stringify(msg)}\n`)
}

function ok(id, result) {
  write({ jsonrpc: "2.0", id, result })
}

function fail(id, code, message) {
  write({ jsonrpc: "2.0", id, error: { code, message } })
}

function handle(msg) {
  const { id, method, params } = msg
  if (method === "initialize") {
    ok(id, {
      protocolVersion: "2024-11-05",
      capabilities: { tools: {} },
      serverInfo: { name: AETHEL_CONTEXT_SERVER_NAME, version: "0.0.0" },
    })
    return
  }
  if (method === "notifications/initialized" || method === "initialized") {
    return
  }
  if (method === "tools/list") {
    ok(id, { tools: [AETHEL_CONTEXT_SEARCH_TOOL] })
    return
  }
  if (method === "tools/call") {
    const name = params?.name
    const args = params?.arguments ?? {}
    const result = handleAethelContextToolCall(
      { name: String(name ?? ""), arguments: args },
      { store },
    )
    ok(id, result)
    return
  }
  if (method === "ping") {
    ok(id, {})
    return
  }
  if (id !== undefined && id !== null) {
    fail(id, -32601, `Method not found: ${method}`)
  }
}

const rl = createInterface({ input: process.stdin, crlfDelay: Infinity })
rl.on("line", (line) => {
  const trimmed = line.trim()
  if (!trimmed) return
  let msg
  try {
    msg = JSON.parse(trimmed)
  } catch {
    return
  }
  try {
    handle(msg)
  } catch (err) {
    if (msg?.id !== undefined && msg?.id !== null) {
      fail(msg.id, -32603, String(err?.message ?? err))
    }
  }
})
