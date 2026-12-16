#!/usr/bin/env node
/**
 * Model-free proof: session MCP policy injects context-mode by default
 * and does not inject aethel-context.
 */
import assert from "node:assert/strict"
import { spawnSync } from "node:child_process"
import { mkdirSync, symlinkSync, existsSync } from "node:fs"
import { dirname, join } from "node:path"
import { fileURLToPath, pathToFileURL } from "node:url"

const root = join(dirname(fileURLToPath(import.meta.url)), "..")
const ensured = spawnSync(process.execPath, [join(root, "scripts/ensure_context_mode.mjs")], {
  encoding: "utf8",
})
assert.equal(ensured.status, 0, ensured.stderr)

const harnessLink = join(root, "node_modules", "@aethel", "harness")
if (!existsSync(harnessLink)) {
  mkdirSync(join(root, "node_modules", "@aethel"), { recursive: true })
  symlinkSync(join(root, "packages", "aethel-harness"), harnessLink)
}

const policyUrl = pathToFileURL(
  join(root, "docs/superpowers/patches/t3-apps-server-aethel/McpPolicy.ts"),
).href
const policy = await import(policyUrl)

const unmanaged = {
  name: "filesystem",
  transport: { type: "stdio", command: "fs-mcp", args: [], env: [] },
}
const env = {
  ...process.env,
  CONTEXT_MODE_ROOT: join(root, "third_party/context-mode/runtime"),
  CONTEXT_MODE_NODE: process.execPath,
  CONTEXT_MODE_SETUP: "0",
  AETHEL_ROOT: root,
}
const baseTools = {
  servers: [unmanaged],
  disabledSkills: [],
  fingerprint: "before",
}

const off = policy.applyHarnessMcpPolicy(baseTools, {
  aethelHarnessEnabled: false,
  env,
})
assert.deepEqual(
  off.servers.map((server) => server.name),
  ["context-mode", "filesystem"],
)
assert.equal(off.servers[0].transport.args[0].endsWith("server.mjs"), true)

const on = policy.applyHarnessMcpPolicy(baseTools, {
  aethelHarnessEnabled: true,
  env,
})
assert.deepEqual(
  on.servers.map((server) => server.name),
  ["context-mode"],
)

const namesOff = policy.projectMcpServerNamesForSession(["filesystem", "docs"], {
  aethelHarnessEnabled: false,
  env,
})
assert.deepEqual(namesOff, ["filesystem", "docs", "context-mode"])

const namesOn = policy.projectMcpServerNamesForSession(["filesystem", "aethel-context"], {
  aethelHarnessEnabled: true,
  env,
})
assert.deepEqual(namesOn, ["context-mode"])

console.log("demo_mcp_launch_policy: ok")
console.log("  harness off keeps configured servers and injects context-mode")
console.log("  harness on keeps context-mode and drops unmanaged servers")
console.log("  aethel-context is not injected")
