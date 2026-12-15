import assert from "node:assert/strict"
import { readFileSync } from "node:fs"
import { dirname, join } from "node:path"
import { fileURLToPath } from "node:url"
import { test } from "node:test"
import {
  FORBIDDEN_SUBSTRINGS,
  assertMountPathsAllowed,
  findForbiddenSubstrings,
  isForbiddenMountPath,
} from "./evalFence.ts"

const here = dirname(fileURLToPath(import.meta.url))
const fixturePath = join(
  here,
  "../../../tests/fixtures/aethel_on_t3/eval_fence_paths.json",
)

test("FORBIDDEN_SUBSTRINGS matches eval_fence_paths.json fixture", () => {
  const data = JSON.parse(readFileSync(fixturePath, "utf8")) as {
    forbidden_substrings: string[]
  }
  assert.deepEqual([...FORBIDDEN_SUBSTRINGS], data.forbidden_substrings)
})

test("isForbiddenMountPath detects admissions.sqlite and private benchmarks", () => {
  assert.equal(isForbiddenMountPath("/tmp/safe/workspace"), false)
  assert.equal(
    isForbiddenMountPath("/var/tmp/admissions.sqlite"),
    true,
  )
  assert.equal(
    isForbiddenMountPath("/home/u/benchmarks/personal/private/x"),
    true,
  )
  assert.ok(
    findForbiddenSubstrings("/x/.aethel/security/keys").some(
      (h) => h.substring === ".aethel/security",
    ),
  )
})

test("assertMountPathsAllowed throws on forbidden paths", () => {
  assert.doesNotThrow(() =>
    assertMountPathsAllowed(["/tmp/ok", "/workspace/src"]),
  )
  assert.throws(
    () => assertMountPathsAllowed(["/tmp/ok", "/data/host-auth/token"]),
    /eval fence|host-auth/i,
  )
})
