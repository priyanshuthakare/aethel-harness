import { DEFAULT_HARNESS_ASPECTS, resolveHarnessAspects, type HarnessAspects, type HarnessAspectsInput } from "./harnessAspects.ts"
import { resolveAethelHarnessEnabled, type ResolveAethelHarnessEnabledInput } from "./aethelHarnessSettings.ts"

export type HarnessSettingsOverlay = {
  enabled: boolean
  aspects?: HarnessAspectsInput
}

export type ResolvedHarnessSettings = {
  readonly masterEnabled: boolean
  readonly envForced: boolean
  readonly aspects: HarnessAspects
}

export function parseHarnessSettingsOverlay(raw: unknown): HarnessSettingsOverlay {
  if (!raw || typeof raw !== "object") {
    return { enabled: false, aspects: { ...DEFAULT_HARNESS_ASPECTS } }
  }
  const o = raw as { enabled?: unknown; aspects?: unknown }
  return {
    enabled: o.enabled === true,
    aspects: resolveHarnessAspects(
      o.aspects && typeof o.aspects === "object"
        ? (o.aspects as HarnessAspectsInput)
        : null,
    ),
  }
}

export function resolveHarnessSettings(
  input: ResolveAethelHarnessEnabledInput & {
    aspects?: HarnessAspectsInput | null
  } = {},
): ResolvedHarnessSettings {
  const envForced =
    (input.env ?? process.env).AETHEL_HARNESS?.trim().toLowerCase() === "1" ||
    (input.env ?? process.env).AETHEL_HARNESS?.trim().toLowerCase() === "true" ||
    (input.env ?? process.env).AETHEL_HARNESS?.trim().toLowerCase() === "yes"
  const masterEnabled = resolveAethelHarnessEnabled(input)
  return {
    masterEnabled,
    envForced,
    aspects: resolveHarnessAspects(input.aspects),
  }
}

export function effectiveHarnessActive(resolved: ResolvedHarnessSettings): boolean {
  return resolved.masterEnabled
}