#!/usr/bin/env node
/**
 * Model-free proof that Aethel launches the pinned context-mode package.
 * Checks MCP tools/list, a large-Read hook deny, and session injection.
 */
import assert from "node:assert/strict"
import { spawn, spawnSync } from "node:child_process"
import { mkdtempSync, rmSync } from "node:fs"
import { tmpdir } from "node:os"
import { dirname, join } from "node:path"
import { createInterface } from "node:readline"
import { fileURLToPath } from "node:url"
import { resolveContextModeRoot, contextModeLaunch } from "../packages/aethel-harness/src/contextMode.ts"
import { applyContextModeMcpPolicy } from "../packages/aethel-harness/src/contextModePolicy.ts"

const root = join(dirname(fileURLToPath(import.meta.url)), "..")
const ensured = spawnSync(process.execPath, [join(root, "scripts/ensure_context_mode.mjs")], {
  encoding: "utf8",
})
assert.equal(ensured.status, 0, ensured.stderr)

const home = mkdtempSync(join(tmpdir(), "aethel-context-mode-home-"))
const project = mkdtempSync(join(tmpdir(), "aethel-context-mode-project-"))
const env = {
  ...process.env,
  HOME: home,
  CONTEXT_MODE_ROOT: join(root, "third_party/context-mode/runtime"),
  CONTEXT_MODE_NODE: process.execPath,
  CONTEXT_MODE_SETUP: "0",
  AETHEL_ROOT: root,
}

try {
  assert.equal(resolveContextModeRoot(env), env.CONTEXT_MODE_ROOT)
  const launch = contextModeLaunch(env)
  assert.ok(launch)
  assert.equal(launch.transport.command, process.execPath)

  const injected = applyContextModeMcpPolicy(
    { servers: [], disabledSkills: [], fingerprint: "" },
    { aethelHarnessEnabled: false, env },
  )
  assert.deepEqual(
    injected.servers.map((server) => server.name),
    ["context-mode"],
  )

  const child = spawn(launch.transport.command, [...launch.transport.args], {
    cwd: project,
    env,
    stdio: ["pipe", "pipe", "pipe"],
  })
  const lines = createInterface({ input: child.stdout, crlfDelay: Infinity })
  const pending = new Map()
  let nextId = 1
  lines.on("line", (line) => {
    const msg = JSON.parse(line)
    if (msg.id != null && pending.has(msg.id)) {
      pending.get(msg.id)(msg)
      pending.delete(msg.id)
    }
  })
  const rpc = (method, params) =>
    new Promise((resolve, reject) => {
      const id = nextId++
      const timer = setTimeout(() => {
        pending.delete(id)
        reject(new Error(`timeout waiting for ${method}`))
      }, 8000)
      pending.set(id, (msg) => {
        clearTimeout(timer)
        resolve(msg)
      })
      child.stdin.write(`${JSON.stringify({ jsonrpc: "2.0", id, method, params })}\n`)
    })

  const init = await rpc("initialize", {
    protocolVersion: "2024-11-05",
    capabilities: {},
    clientInfo: { name: "aethel", version: "0" },
  })
  assert.equal(init.result.serverInfo.name, "context-mode")
  child.stdin.write(`${JSON.stringify({ jsonrpc: "2.0", method: "notifications/initialized" })}\n`)
  const listed = await rpc("tools/list", {})
  const names = listed.result.tools.map((tool) => tool.name)
  for (const name of ["ctx_execute", "ctx_search", "ctx_index", "ctx_resume", "ctx_batch"]) {
    assert.ok(names.includes(name), `missing ${name}`)
  }
  child.kill()

  const hook = spawnSync(
    process.execPath,
    [join(env.CONTEXT_MODE_ROOT, "hook.mjs"), "--agent", "codex"],
    {
      cwd: project,
      env,
      encoding: "utf8",
      input: JSON.stringify({
        cwd: project,
        hook_event_name: "PreToolUse",
        tool_name: "Read",
        tool_input: { file_path: join(env.CONTEXT_MODE_ROOT, "server.mjs") },
      }),
    },
  )
  assert.equal(hook.status, 0, hook.stderr)
  const decision = JSON.parse(hook.stdout)
  assert.equal(decision.hookSpecificOutput.permissionDecision, "deny")
  assert.match(decision.hookSpecificOutput.permissionDecisionReason, /one-read limit/)

  console.log("demo_context_mode: ok")
  console.log(`  tools: ${names.join(", ")}`)
  console.log("  large Read is denied by the context-mode hook")
} finally {
  rmSync(home, { recursive: true, force: true })
  rmSync(project, { recursive: true, force: true })
}
