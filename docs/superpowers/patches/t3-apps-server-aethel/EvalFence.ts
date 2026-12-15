/**
 * T3-side eval fence wrapper (Approach B′).
 * Installed into `apps/server/src/aethel/EvalFence.ts` via setup_t3_harness.sh.
 *
 * Call before staging acting sandbox mounts when harness is enabled.
 */
export {
  FORBIDDEN_SUBSTRINGS,
  assertMountPathsAllowed,
  findForbiddenSubstrings,
  isForbiddenMountPath,
  type EvalFenceHit,
} from "@aethel/harness"
import { assertMountPathsAllowed } from "@aethel/harness"
import * as AethelHarnessSettings from "./AethelHarnessSettings.ts"

/** No-op when harness is off; otherwise fail closed on forbidden mount paths. */
export function assertMountPathsAllowedIfEnabled(
  paths: ReadonlyArray<string>,
  options?: { aethelHarnessEnabled?: boolean },
): void {
  const enabled =
    options?.aethelHarnessEnabled ?? AethelHarnessSettings.isEnabled()
  if (!enabled) {
    return
  }
  assertMountPathsAllowed(paths)
}
