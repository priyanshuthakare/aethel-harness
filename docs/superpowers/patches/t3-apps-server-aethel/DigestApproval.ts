/**
 * T3-side digest apply wrapper (Approach B′).
 * Installed into `apps/server/src/aethel/DigestApproval.ts` via setup_t3_harness.sh.
 *
 * Call on RuntimeRequest / filesystem-mutating approval apply when harness is enabled.
 * Full 64-hex digest match only — no prefix match.
 */
export { approvalDigest, assertApplyAllowed } from "@aethel/harness"
import { assertApplyAllowed } from "@aethel/harness"
import * as AethelHarnessSettings from "./AethelHarnessSettings.ts"

/**
 * No-op when harness is off; otherwise refuse apply unless provided === expected
 * (byte-identical SHA-256 hex from approvalDigest).
 */
export function assertApplyAllowedIfEnabled(
  provided: string,
  expected: string,
  options?: { aethelHarnessEnabled?: boolean },
): void {
  const enabled =
    options?.aethelHarnessEnabled ?? AethelHarnessSettings.isEnabled()
  if (!enabled) {
    return
  }
  assertApplyAllowed(provided, expected)
}
