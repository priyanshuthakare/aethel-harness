#!/usr/bin/env node
/**
 * Model-free demo: with harness on, missing isolation proof blocks a turn start.
 * Uses the real `python3 -m aethel --json isolate-status --proof <missing>` CLI.
 * No live model sessions.
 */
import assert from "node:assert/strict"
import { fileURLToPath } from "node:url"
import { dirname, join } from "node:path"
import {
  AdmissionService,
  HarnessBlocked,
  assertCanStartTurn,
  createCliIsolationPort,
} from "../packages/aethel-harness/src/index.ts"

const root = join(dirname(fileURLToPath(import.meta.url)), "..")
const missingProof = join(root, ".aethel", "missing-proof-for-demo.json")
const env = {
  ...process.env,
  PYTHONPATH: [root, process.env.PYTHONPATH].filter(Boolean).join(":"),
}

const isolation = createCliIsolationPort({
  command: "python3",
  argsPrefix: ["-m", "aethel"],
  cwd: root,
  env,
  proofPath: missingProof,
})

const status = await isolation.status("codex")
console.log("isolate-status:", JSON.stringify(status))
assert.equal(status.ok, false, "expected missing proof to report ok=false")

await assert.rejects(
  () =>
    assertCanStartTurn({
      aethelHarnessEnabled: true,
      backend: "codex",
      threadId: "demo-thread",
      runId: "demo-run",
      isolation,
      admission: AdmissionService.daily(),
    }),
  (err) => {
    assert.ok(err instanceof HarnessBlocked, `expected HarnessBlocked, got ${err}`)
    console.log("blocked reason:", err.reason)
    return true
  },
)

const skipped = await assertCanStartTurn({
  aethelHarnessEnabled: false,
  backend: "codex",
  threadId: "demo-thread",
  runId: "demo-run",
  isolation,
  admission: AdmissionService.daily(),
})
assert.equal(skipped, null)
console.log("flag off → no-op (lease null)")
console.log("demo_harness_gate_block: ok")
