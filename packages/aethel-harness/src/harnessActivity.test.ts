import test from "node:test"
import assert from "node:assert/strict"
import { harnessActivityChipLabel, harnessActivityTooltipLines } from "./harnessActivity.ts"
import { DEFAULT_HARNESS_ASPECTS } from "./harnessAspects.ts"

test("chip label for validate phase", () => {
  assert.equal(harnessActivityChipLabel("validate"), "Harness · checking")
})

test("tooltip includes aspect summary", () => {
  const lines = harnessActivityTooltipLines({
    masterEnabled: true,
    envForced: false,
    aspects: DEFAULT_HARNESS_ASPECTS,
    activity: { phase: "validate", updatedAt: new Date().toISOString() },
  })
  assert.ok(lines.some((l) => l.includes("Protect on")))
  assert.ok(lines.some((l) => l.includes("project check")))
})