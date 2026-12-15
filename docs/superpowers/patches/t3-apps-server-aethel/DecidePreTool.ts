/**
 * T3-side pre-tool gate (Approach B′).
 * Installed into `apps/server/src/aethel/DecidePreTool.ts` via setup_t3_harness.sh.
 *
 * Package primitive: `decidePreTool` in `@aethel/harness` (denies unranged Read
 * over OUTPUT_CAP). This adapter is flag-aware; wire into ProviderSessionManager
 * / tool admission before Read-like tools execute — see EXECUTION_STATUS.
 */
import {
  decidePreTool as packageDecidePreTool,
  type PreToolDecision,
} from "@aethel/harness"
import * as AethelHarnessSettings from "./AethelHarnessSettings.ts"

export type { PreToolDecision }

/**
 * When harness is off, allow. When on, apply CONTEXT_BUDGET OUTPUT_CAP rules.
 */
export function decidePreTool(
  name: string,
  inputBytes: number,
  ranged: boolean,
  options?: { aethelHarnessEnabled?: boolean },
): PreToolDecision {
  const enabled =
    options?.aethelHarnessEnabled ?? AethelHarnessSettings.isEnabled()
  if (!enabled) {
    return { action: "allow", reason: "harness_off" }
  }
  return packageDecidePreTool(name, inputBytes, ranged)
}
