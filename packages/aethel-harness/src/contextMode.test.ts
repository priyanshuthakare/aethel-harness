import assert from "node:assert/strict"
import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from "node:fs"
import { tmpdir } from "node:os"
import { join } from "node:path"
import { test } from "node:test"
import {
  CONTEXT_MODE_SERVER_NAME,
  CONTEXT_MODE_VERSION,
  contextModeLaunch,
  resolveContextModeRoot,
  withContextModeServer,
} from "./contextMode.ts"

function fakePackage(): string {
  const root = mkdtempSync(join(tmpdir(), "aethel-context-mode-"))
  writeFileSync(join(root, "server.mjs"), "export {}\n")
  writeFileSync(join(root, "cli.mjs"), "export {}\n")
  writeFileSync(join(root, "hook.mjs"), "export {}\n")
  writeFileSync(
    join(root, "package.json"),
    JSON.stringify({ name: "context-mode", version: CONTEXT_MODE_VERSION }),
  )
  return root
}

test("resolveContextModeRoot prefers CONTEXT_MODE_ROOT when server.mjs is present", () => {
  const root = fakePackage()
  try {
    assert.equal(resolveContextModeRoot({ CONTEXT_MODE_ROOT: root }), root)
  } finally {
    rmSync(root, { recursive: true, force: true })
  }
})

test("resolveContextModeRoot ignores a root that has no server.mjs", () => {
  const root = mkdtempSync(join(tmpdir(), "aethel-context-mode-empty-"))
  try {
    assert.equal(resolveContextModeRoot({ CONTEXT_MODE_ROOT: root }), undefined)
  } finally {
    rmSync(root, { recursive: true, force: true })
  }
})

test("contextModeLaunch points node at the pinned server.mjs", () => {
  const root = fakePackage()
  try {
    const launch = contextModeLaunch({
      CONTEXT_MODE_ROOT: root,
      CONTEXT_MODE_NODE: process.execPath,
    })
    assert.ok(launch)
    assert.equal(launch.name, CONTEXT_MODE_SERVER_NAME)
    assert.equal(launch.transport.type, "stdio")
    assert.equal(launch.transport.command, process.execPath)
    assert.deepEqual(launch.transport.args, [join(root, "server.mjs")])
  } finally {
    rmSync(root, { recursive: true, force: true })
  }
})

test("withContextModeServer injects context-mode and leaves other servers", () => {
  const root = fakePackage()
  try {
    const tools = {
      servers: [
        {
          name: "filesystem",
          transport: { type: "stdio", command: "fs-mcp", args: [], env: [] },
        },
      ],
      disabledSkills: [],
      fingerprint: "before",
    }
    const next = withContextModeServer(tools, {
      CONTEXT_MODE_ROOT: root,
      CONTEXT_MODE_NODE: process.execPath,
    })
    assert.deepEqual(
      next.servers.map((server) => server.name),
      ["context-mode", "filesystem"],
    )
    assert.notEqual(next.fingerprint, "before")
  } finally {
    rmSync(root, { recursive: true, force: true })
  }
})

test("withContextModeServer keeps an existing context-mode server", () => {
  const root = fakePackage()
  try {
    const existing = {
      name: "context-mode",
      transport: { type: "stdio", command: "node", args: ["custom.mjs"], env: [] },
    }
    const next = withContextModeServer(
      { servers: [existing], disabledSkills: [], fingerprint: "before" },
      { CONTEXT_MODE_ROOT: root, CONTEXT_MODE_NODE: process.execPath },
    )
    assert.equal(next.servers.length, 1)
    assert.equal(next.servers[0]?.transport.args[0], "custom.mjs")
  } finally {
    rmSync(root, { recursive: true, force: true })
  }
})

test("resolveContextModeRoot finds a package staged beside the running server", () => {
  const root = mkdtempSync(join(tmpdir(), "aethel-context-mode-beside-"))
  const staged = join(root, "context-mode")
  mkdirSync(staged)
  writeFileSync(join(staged, "server.mjs"), "export {}\n")
  try {
    assert.equal(
      resolveContextModeRoot({}, { beside: [root] }),
      staged,
    )
  } finally {
    rmSync(root, { recursive: true, force: true })
  }
})
