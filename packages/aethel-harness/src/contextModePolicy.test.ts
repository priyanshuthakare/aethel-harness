import assert from "node:assert/strict"
import { mkdtempSync, rmSync, writeFileSync } from "node:fs"
import { tmpdir } from "node:os"
import { join } from "node:path"
import { test } from "node:test"
import { CONTEXT_MODE_VERSION } from "./contextMode.ts"
import { applyContextModeMcpPolicy, contextModeProjectNames } from "./contextModePolicy.ts"

function fakePackage(): string {
  const root = mkdtempSync(join(tmpdir(), "aethel-context-policy-"))
  writeFileSync(join(root, "server.mjs"), "export {}\n")
  writeFileSync(join(root, "cli.mjs"), "export {}\n")
  writeFileSync(join(root, "hook.mjs"), "export {}\n")
  writeFileSync(
    join(root, "package.json"),
    JSON.stringify({ name: "context-mode", version: CONTEXT_MODE_VERSION }),
  )
  return root
}

const unmanaged = {
  name: "filesystem",
  transport: { type: "stdio" as const, command: "fs-mcp", args: [] as string[], env: [] },
}

test("harness off keeps configured servers and injects context-mode", () => {
  const root = fakePackage()
  try {
    const next = applyContextModeMcpPolicy(
      { servers: [unmanaged], disabledSkills: [], fingerprint: "before" },
      {
        aethelHarnessEnabled: false,
        env: { CONTEXT_MODE_ROOT: root, CONTEXT_MODE_NODE: process.execPath },
      },
    )
    assert.deepEqual(
      next.servers.map((server) => server.name),
      ["context-mode", "filesystem"],
    )
  } finally {
    rmSync(root, { recursive: true, force: true })
  }
})

test("harness on keeps context-mode and drops unmanaged servers", () => {
  const root = fakePackage()
  try {
    const next = applyContextModeMcpPolicy(
      { servers: [unmanaged], disabledSkills: [], fingerprint: "before" },
      {
        aethelHarnessEnabled: true,
        env: { CONTEXT_MODE_ROOT: root, CONTEXT_MODE_NODE: process.execPath },
      },
    )
    assert.deepEqual(
      next.servers.map((server) => server.name),
      ["context-mode"],
    )
  } finally {
    rmSync(root, { recursive: true, force: true })
  }
})

test("harness on does not inject aethel-context", () => {
  const root = fakePackage()
  try {
    const next = applyContextModeMcpPolicy(
      {
        servers: [
          unmanaged,
          {
            name: "aethel-context",
            transport: { type: "stdio", command: "node", args: ["old.mjs"], env: [] },
          },
        ],
        disabledSkills: [],
        fingerprint: "before",
      },
      {
        aethelHarnessEnabled: true,
        env: { CONTEXT_MODE_ROOT: root, CONTEXT_MODE_NODE: process.execPath },
      },
    )
    assert.deepEqual(
      next.servers.map((server) => server.name),
      ["context-mode"],
    )
  } finally {
    rmSync(root, { recursive: true, force: true })
  }
})

test("project names include context-mode when the package resolves", () => {
  const root = fakePackage()
  try {
    assert.deepEqual(
      contextModeProjectNames(["filesystem"], {
        aethelHarnessEnabled: false,
        env: { CONTEXT_MODE_ROOT: root, CONTEXT_MODE_NODE: process.execPath },
      }),
      ["filesystem", "context-mode"],
    )
    assert.deepEqual(
      contextModeProjectNames(["filesystem", "aethel-context"], {
        aethelHarnessEnabled: true,
        env: { CONTEXT_MODE_ROOT: root, CONTEXT_MODE_NODE: process.execPath },
      }),
      ["context-mode"],
    )
  } finally {
    rmSync(root, { recursive: true, force: true })
  }
})
