/**
 * T3 built-in provider drivers and RuntimeMode values.
 * Source of truth for kinds: apps/server/src/provider/builtInDrivers.ts
 * RuntimeMode: packages/contracts/src/providerPolicy.ts
 */

export const T3_BUILT_IN_DRIVERS = [
  "codex",
  "claudeAgent",
  "cursor",
  "fx",
  "opencode",
  "antigravity",
  "kiro",
  "pi",
  "muse",
  "acpRegistry",
] as const

export type T3BuiltInDriver = (typeof T3_BUILT_IN_DRIVERS)[number]

export const T3_RUNTIME_MODES = [
  "approval-required",
  "auto-accept-edits",
  "auto",
  "full-access",
] as const

export type T3RuntimeMode = (typeof T3_RUNTIME_MODES)[number]

const DRIVER_SET = new Set<string>(T3_BUILT_IN_DRIVERS)
const MODE_SET = new Set<string>(T3_RUNTIME_MODES)

export function isT3BuiltInDriver(driver: string): driver is T3BuiltInDriver {
  return DRIVER_SET.has(driver)
}

export function isT3RuntimeMode(mode: string): mode is T3RuntimeMode {
  return MODE_SET.has(mode)
}
