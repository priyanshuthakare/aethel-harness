/**
 * Per-aspect harness toggles (Protect / Remember / Check). Master switch must be on.
 */
export const HARNESS_ASPECT_KEYS = ["protect", "remember", "check"] as const
export type HarnessAspectKey = (typeof HARNESS_ASPECT_KEYS)[number]

export type HarnessAspects = Readonly<Record<HarnessAspectKey, boolean>>

export const DEFAULT_HARNESS_ASPECTS: HarnessAspects = {
  protect: true,
  remember: true,
  check: true,
}

export type HarnessAspectsInput = Partial<Record<HarnessAspectKey, boolean>>

export function resolveHarnessAspects(
  input?: HarnessAspectsInput | null,
): HarnessAspects {
  const base = input ?? {}
  return {
    protect: base.protect !== false,
    remember: base.remember !== false,
    check: base.check !== false,
  }
}

export function aspectEnabled(
  aspects: HarnessAspects,
  key: HarnessAspectKey,
): boolean {
  return aspects[key] === true
}