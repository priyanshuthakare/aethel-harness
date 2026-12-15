#!/usr/bin/env node
/**
 * Model-free demo: DigestApproval refuse wrong digest / allow matching digest.
 * No live model sessions. Uses @aethel/harness + T3 adapter gate semantics.
 */
import assert from "node:assert/strict"
import { readFileSync } from "node:fs"
import { dirname, join } from "node:path"
import { fileURLToPath } from "node:url"
import {
  approvalDigest,
  assertApplyAllowed,
} from "../packages/aethel-harness/src/index.ts"

const root = join(dirname(fileURLToPath(import.meta.url)), "..")
const fixture = JSON.parse(
  readFileSync(
    join(root, "tests/fixtures/aethel_on_t3/digest_vectors.json"),
    "utf8",
  ),
)

const expected = approvalDigest(fixture.batch)
assert.equal(expected, fixture.digest)
assert.equal(expected.length, 64)
console.log("golden digest:", expected)

assert.throws(
  () => assertApplyAllowed("0".repeat(64), expected),
  (err) => {
    assert.match(String(err?.message ?? err), /digest/i)
    console.log("wrong digest refused:", err.message)
    return true
  },
)

assert.doesNotThrow(() => assertApplyAllowed(expected, expected))
console.log("matching digest allowed")

// Mirror DigestApproval.assertApplyAllowedIfEnabled gate (no T3 overlay I/O)
function assertApplyAllowedIfEnabled(
  provided,
  expectedDigest,
  { aethelHarnessEnabled },
) {
  if (!aethelHarnessEnabled) {
    return
  }
  assertApplyAllowed(provided, expectedDigest)
}

assert.doesNotThrow(() =>
  assertApplyAllowedIfEnabled("0".repeat(64), expected, {
    aethelHarnessEnabled: false,
  }),
)
console.log("harness off → wrong digest no-op")

assert.throws(
  () =>
    assertApplyAllowedIfEnabled("0".repeat(64), expected, {
      aethelHarnessEnabled: true,
    }),
  /digest/i,
)
console.log("harness on → wrong digest refused")

assert.doesNotThrow(() =>
  assertApplyAllowedIfEnabled(expected, expected, {
    aethelHarnessEnabled: true,
  }),
)
console.log("harness on → matching digest allowed")

console.log("demo_digest_apply: ok")
