import assert from "node:assert/strict"
import { test } from "node:test"
import {
  AETHEL_HARNESS_SETTING_KEY,
  resolveAethelHarnessEnabled,
} from "./aethelHarnessSettings.ts"

test("setting key is stable", () => {
  assert.equal(AETHEL_HARNESS_SETTING_KEY, "aethelHarness.enabled")
})

test("resolveAethelHarnessEnabled: env forces on", () => {
  assert.equal(
    resolveAethelHarnessEnabled({
      env: { AETHEL_HARNESS: "1" },
      settingEnabled: false,
    }),
    true,
  )
})

test("resolveAethelHarnessEnabled: setting true without env", () => {
  assert.equal(
    resolveAethelHarnessEnabled({ env: {}, settingEnabled: true }),
    true,
  )
})

test("resolveAethelHarnessEnabled: default false", () => {
  assert.equal(resolveAethelHarnessEnabled({}), false)
  assert.equal(
    resolveAethelHarnessEnabled({ env: {}, settingEnabled: false }),
    false,
  )
  assert.equal(
    resolveAethelHarnessEnabled({ env: {}, settingEnabled: null }),
    false,
  )
})
