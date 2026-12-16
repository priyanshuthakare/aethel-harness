import assert from "node:assert/strict"
import { readFileSync } from "node:fs"
import { dirname, join } from "node:path"
import { fileURLToPath } from "node:url"
import { test } from "node:test"
import { ADMISSION_LIMITS, CONTEXT_BUDGET } from "./constants.ts"

const fixtures = join(
  dirname(fileURLToPath(import.meta.url)),
  "../../../tests/fixtures/aethel_on_t3",
)

test("CONTEXT_BUDGET matches fixture", () => {
  const expected = JSON.parse(
    readFileSync(join(fixtures, "context_budget_constants.json"), "utf8"),
  )
  assert.deepEqual(CONTEXT_BUDGET, expected)
})

test("ADMISSION_LIMITS matches fixture", () => {
  const expected = JSON.parse(
    readFileSync(join(fixtures, "admission_limits.json"), "utf8"),
  )
  assert.deepEqual(ADMISSION_LIMITS, expected)
})
