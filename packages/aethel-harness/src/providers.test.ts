import assert from "node:assert/strict"
import { test } from "node:test"
import {
  T3_BUILT_IN_DRIVERS,
  T3_RUNTIME_MODES,
  isT3BuiltInDriver,
  isT3RuntimeMode,
} from "./providers.ts"

test("T3 built-in drivers include codex and non-codex providers", () => {
  assert.ok(isT3BuiltInDriver("codex"))
  assert.ok(isT3BuiltInDriver("claudeAgent"))
  assert.ok(isT3BuiltInDriver("cursor"))
  assert.ok(isT3BuiltInDriver("opencode"))
  assert.ok(isT3BuiltInDriver("antigravity"))
  assert.ok(isT3BuiltInDriver("muse"))
  assert.equal(isT3BuiltInDriver("not-a-driver"), false)
  assert.equal(T3_BUILT_IN_DRIVERS.length, 10)
})

test("RuntimeMode values match T3 contracts set", () => {
  for (const mode of T3_RUNTIME_MODES) {
    assert.ok(isT3RuntimeMode(mode))
  }
  assert.ok(isT3RuntimeMode("full-access"))
  assert.equal(isT3RuntimeMode("danger-full-access"), false)
})
