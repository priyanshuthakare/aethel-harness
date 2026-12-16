#!/usr/bin/env node
/**
 * Model-free proof: harness MCP policy filters tools.servers (the provider
 * launch list) and injects aethel-context when the stdio script resolves.
 */
import assert from "node:assert/strict"
import { dirname, join } from "node:path"
import { fileURLToPath, pathToFileURL } from "node:url"

const root = join(dirname(fileURLToPath(import.meta.url)), "..")
const policyUrl = pathToFileURL(
  join(root, "vendor/t3code/apps/server/src/aethel/McpPolicy.ts"),
).href

const policy = await import(policyUrl)

const unmanaged = {
  name: "filesystem",
  transport: { type: "stdio", command: "fs-mcp", args: [], env: [] },
}
const context = {
  name: "aethel-context",
  transport: {
    type: "stdio",
    command: "node",
    args: ["custom-context.mjs"],
    env: [],
  },
}
const baseTools = {
  servers: [unmanaged, context],
  disabledSkills: [],
  fingerprint: "before",
}

const off = policy.applyHarnessMcpPolicy(baseTools, { aethelHarnessEnabled: false })
assert.equal(off, baseTools)
assert.deepEqual(
  off.servers.map((server) => server.name),
  ["filesystem", "aethel-context"],
)

const onKeep = policy.applyHarnessMcpPolicy(baseTools, {
  aethelHarnessEnabled: true,
  env: { ...process.env, AETHEL_ROOT: root },
})
assert.deepEqual(
  onKeep.servers.map((server) => server.name),
  ["aethel-context"],
)
assert.equal(onKeep.servers[0].transport.args[0], "custom-context.mjs")
assert.notEqual(onKeep.fingerprint, "before")

const onInject = policy.applyHarnessMcpPolicy(
  { servers: [unmanaged], disabledSkills: [], fingerprint: "before" },
  { aethelHarnessEnabled: true, env: { ...process.env, AETHEL_ROOT: root } },
)
assert.deepEqual(
  onInject.servers.map((server) => server.name),
  ["aethel-context"],
)
assert.equal(onInject.servers[0].transport.type, "stdio")
assert.ok(
  onInject.servers[0].transport.args.some((arg) =>
    String(arg).endsWith("aethel_context_mcp_server.mjs"),
  ),
)

const names = policy.projectMcpServerNamesForSession(["filesystem", "docs"], {
  aethelHarnessEnabled: true,
  env: { ...process.env, AETHEL_ROOT: root },
})
assert.deepEqual(names, ["aethel-context"])

const namesOff = policy.projectMcpServerNamesForSession(["filesystem", "docs"], {
  aethelHarnessEnabled: false,
})
assert.deepEqual(namesOff, ["filesystem", "docs"])

const script = policy.resolveAethelContextMcpScript({
  ...process.env,
  AETHEL_ROOT: root,
})
assert.ok(script && script.endsWith("aethel_context_mcp_server.mjs"))

console.log("demo_mcp_launch_policy: ok")
console.log("  harness off keeps configured servers")
console.log("  harness on drops unmanaged launch servers")
console.log("  harness on injects aethel-context when missing")
console.log("  existing aethel-context config is preserved")
