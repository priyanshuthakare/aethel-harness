import assert from "node:assert/strict"
import { test } from "node:test"
import { selectMcpServers } from "./spawnPolicy.ts"

test("harness on keeps only harness server names", () => {
  const selected = selectMcpServers({
    aethelHarnessEnabled: true,
    configuredServerNames: ["filesystem", "aethel-context", "extra"],
    harnessServerNames: ["aethel-context"],
  })
  assert.deepEqual(selected, ["aethel-context"])
})

test("harness on fails closed to empty when none overlap", () => {
  const selected = selectMcpServers({
    aethelHarnessEnabled: true,
    configuredServerNames: ["filesystem", "extra"],
    harnessServerNames: ["aethel-context"],
  })
  assert.deepEqual(selected, [])
})

test("harness off returns configured servers unchanged", () => {
  const configured = ["filesystem", "aethel-context", "extra"]
  const selected = selectMcpServers({
    aethelHarnessEnabled: false,
    configuredServerNames: configured,
    harnessServerNames: ["aethel-context"],
  })
  assert.deepEqual(selected, configured)
})
