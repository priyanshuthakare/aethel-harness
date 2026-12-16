#!/usr/bin/env node
/**
 * Model-free demo (Approach B′):
 * - WSL isolation is NOT required
 * - All T3 built-in providers can start (admission reserved)
 * - Unknown drivers blocked
 * - RuntimeMode full-access allowed (user-owned)
 * No live model sessions.
 */
import assert from "node:assert/strict"
import {
  AdmissionService,
  HarnessBlocked,
  assertCanStartTurn,
  T3_BUILT_IN_DRIVERS,
} from "../packages/aethel-harness/src/index.ts"

const admission = AdmissionService.daily()

const lease = await assertCanStartTurn({
  aethelHarnessEnabled: true,
  providerDriver: "cursor",
  runtimeMode: "full-access",
  threadId: "demo-thread",
  runId: "demo-run",
  admission,
})
assert.ok(lease)
console.log("cursor + full-access → lease", lease.id)

await assert.rejects(
  () =>
    assertCanStartTurn({
      aethelHarnessEnabled: true,
      providerDriver: "not-a-driver",
      threadId: "demo-thread",
      runId: "demo-run-2",
      admission: AdmissionService.daily(),
    }),
  (err) => {
    assert.ok(err instanceof HarnessBlocked)
    console.log("unknown driver blocked:", err.reason)
    return true
  },
)

console.log("built-ins:", T3_BUILT_IN_DRIVERS.join(", "))
console.log("demo_harness_gate_block: ok (Approach B′)")
