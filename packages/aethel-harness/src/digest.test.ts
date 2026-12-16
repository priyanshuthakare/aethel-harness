import assert from "node:assert/strict"
import { readFileSync } from "node:fs"
import { dirname, join } from "node:path"
import { fileURLToPath } from "node:url"
import { test } from "node:test"
import { approvalDigest, assertApplyAllowed } from "./digest.ts"

const fixturePath = join(
  dirname(fileURLToPath(import.meta.url)),
  "../../../tests/fixtures/aethel_on_t3/digest_vectors.json",
)

test("approvalDigest is stable and matches golden vector", () => {
  const fixture = JSON.parse(readFileSync(fixturePath, "utf8")) as {
    batch: unknown
    digest: string
  }
  const d1 = approvalDigest(fixture.batch)
  const d2 = approvalDigest(JSON.parse(JSON.stringify(fixture.batch)))
  assert.equal(d1, d2)
  assert.equal(d1.length, 64)
  assert.equal(d1, fixture.digest)
})

test("approvalDigest sorts nested object keys like Python json.dumps", () => {
  const a = approvalDigest({ z: 1, a: { c: 3, b: 2 } })
  const b = approvalDigest({ a: { b: 2, c: 3 }, z: 1 })
  assert.equal(a, b)
})

test("assertApplyAllowed rejects mismatched digests", () => {
  const expected = approvalDigest({ ok: true })
  assert.doesNotThrow(() => assertApplyAllowed(expected, expected))
  assert.throws(() => assertApplyAllowed("0".repeat(64), expected), /digest/i)
})
