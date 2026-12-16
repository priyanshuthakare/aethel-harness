#!/usr/bin/env node
/**
 * Model-free demo: spawn aethel_context_mcp_server.mjs, index a body, tools/list + tools/call.
 */
import assert from "node:assert/strict"
import { spawn } from "node:child_process"
import { mkdtempSync, rmSync } from "node:fs"
import { tmpdir } from "node:os"
import { dirname, join } from "node:path"
import { createInterface } from "node:readline"
import { fileURLToPath } from "node:url"
import { ContextBudgetStore } from "../packages/aethel-harness/src/contextBudgetStore.ts"

const root = join(dirname(fileURLToPath(import.meta.url)), "..")
const dir = mkdtempSync(join(tmpdir(), "aethel-mcp-"))
const db = join(dir, "context.db")
const store = new ContextBudgetStore(db)
const big = `${"error: boom\n".repeat(4000)}unique-needle-xyz\n`
store.presentToolResult("c-mcp", big)
store.close()

const child = spawn(
  process.execPath,
  [
    "--experimental-strip-types",
    "--experimental-sqlite",
    join(root, "scripts/aethel_context_mcp_server.mjs"),
  ],
  {
    cwd: root,
    env: { ...process.env, AETHEL_CONTEXT_DB: db },
    stdio: ["pipe", "pipe", "pipe"],
  },
)

const rl = createInterface({ input: child.stdout, crlfDelay: Infinity })
const pending = new Map()
let nextId = 1

rl.on("line", (line) => {
  const msg = JSON.parse(line)
  if (msg.id != null && pending.has(msg.id)) {
    pending.get(msg.id)(msg)
    pending.delete(msg.id)
  }
})

function rpc(method, params) {
  const id = nextId++
  return new Promise((resolve, reject) => {
    const t = setTimeout(() => {
      pending.delete(id)
      reject(new Error(`timeout waiting for ${method}`))
    }, 5000)
    pending.set(id, (msg) => {
      clearTimeout(t)
      resolve(msg)
    })
    child.stdin.write(
      `${JSON.stringify({ jsonrpc: "2.0", id, method, params })}\n`,
    )
  })
}

try {
  const init = await rpc("initialize", {
    protocolVersion: "2024-11-05",
    capabilities: {},
    clientInfo: { name: "demo", version: "0" },
  })
  assert.equal(init.result.serverInfo.name, "aethel-context")

  const listed = await rpc("tools/list", {})
  assert.ok(
    listed.result.tools.some((t) => t.name === "aethel_context_search"),
  )

  const called = await rpc("tools/call", {
    name: "aethel_context_search",
    arguments: { query: "unique-needle-xyz" },
  })
  assert.ok(!called.result.isError)
  const text = called.result.content[0].text
  assert.match(text, /unique-needle-xyz|c-mcp/)

  console.log(
    JSON.stringify({
      ok: true,
      server: init.result.serverInfo.name,
      tools: listed.result.tools.map((t) => t.name),
      hit_preview: text.slice(0, 120),
    }),
  )
} finally {
  child.kill("SIGTERM")
  rmSync(dir, { recursive: true, force: true })
}
