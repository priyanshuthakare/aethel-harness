/**
 * T3-side pre-tool gate (Approach B′).
 * Installed into `apps/server/src/aethel/PreToolGate.ts` via setup_t3_harness.sh.
 *
 * Sole pre-tool adapter (DecidePreTool.ts removed as a duplicate).
 * Call on a real pre-dispatch seam before large unranged Read tools run when harness is on.
 * See docs/superpowers/patches/t3-pretool-gate.md.
 */
export {
  CONTEXT_BUDGET,
  decidePreTool,
  type PreToolDecision,
} from "@aethel/harness"
import { decidePreTool, type PreToolDecision } from "@aethel/harness"
import * as AethelHarnessSettings from "./AethelHarnessSettings.ts"

export type DecidePreToolIfEnabledInput = {
  name: string
  inputBytes: number
  ranged: boolean
  aethelHarnessEnabled?: boolean
}

/**
 * When harness is off → always allow.
 * When on → deny_rewrite for unranged Read over OUTPUT_CAP.
 */
export function decidePreToolIfEnabled(
  input: DecidePreToolIfEnabledInput,
): PreToolDecision {
  const enabled =
    input.aethelHarnessEnabled ?? AethelHarnessSettings.isEnabled()
  if (!enabled) {
    return { action: "allow", reason: "harness off" }
  }
  return decidePreTool(input.name, input.inputBytes, input.ranged)
}
