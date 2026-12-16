/**
 * Logical setting key: aethelHarness.enabled
 *
 * Resolution order (first win):
 * 1. Env AETHEL_HARNESS=1|true|yes → enabled
 * 2. Explicit settingEnabled === true (from T3 settings / Aethel overlay file)
 * 3. Otherwise disabled (default)
 *
 * v1 does not fork T3 contracts Schema; T3 adapters may persist the flag in an
 * Aethel-owned overlay until a contracts field lands.
 */

export const AETHEL_HARNESS_SETTING_KEY = "aethelHarness.enabled" as const

/** True when AETHEL_HARNESS is 1/true/yes (case-insensitive local opt-in). */
export function isAethelHarnessEnabled(
  env: NodeJS.ProcessEnv = process.env,
): boolean {
  const raw = (env.AETHEL_HARNESS ?? "").trim().toLowerCase()
  return raw === "1" || raw === "true" || raw === "yes"
}

export type ResolveAethelHarnessEnabledInput = {
  env?: NodeJS.ProcessEnv
  /** Value of aethelHarness.enabled when present (true/false/undefined). */
  settingEnabled?: boolean | null
}

export function resolveAethelHarnessEnabled(
  input: ResolveAethelHarnessEnabledInput = {},
): boolean {
  if (isAethelHarnessEnabled(input.env ?? process.env)) {
    return true
  }
  return input.settingEnabled === true
}
