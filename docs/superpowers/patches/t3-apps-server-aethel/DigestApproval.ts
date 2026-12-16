/**
 * T3 digest apply wrapper (Approach B′).
 * Full 64-hex digest match only; no prefix match.
 * RuntimeRequest respond still lacks a digest pair, so apply stays fail-closed.
 */
export { approvalDigest, assertApplyAllowed } from "@aethel/harness";
import { assertApplyAllowed } from "@aethel/harness";
import * as AethelHarnessSettings from "./AethelHarnessSettings.ts";

/** No-op when harness is off; otherwise refuse apply unless provided === expected. */
export function assertApplyAllowedIfEnabled(
  provided: string,
  expected: string,
  options?: { aethelHarnessEnabled?: boolean },
): void {
  const enabled = options?.aethelHarnessEnabled ?? AethelHarnessSettings.isEnabled();
  if (!enabled) {
    return;
  }
  assertApplyAllowed(provided, expected);
}
