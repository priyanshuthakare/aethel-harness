/**
 * T3 pre-tool gate (Approach B′).
 * Sole adapter; DecidePreTool.ts was removed as a duplicate.
 * Call on a real pre-dispatch seam before large unranged Read tools.
 */
export { CONTEXT_BUDGET, decidePreTool, type PreToolDecision } from "@aethel/harness";
import { decidePreTool, type PreToolDecision } from "@aethel/harness";
import * as AethelHarnessSettings from "./AethelHarnessSettings.ts";

export type DecidePreToolIfEnabledInput = {
  name: string;
  inputBytes: number;
  ranged: boolean;
  aethelHarnessEnabled?: boolean;
};

/** Harness off: allow. Harness on: deny_rewrite for unranged Read over OUTPUT_CAP. */
export function decidePreToolIfEnabled(input: DecidePreToolIfEnabledInput): PreToolDecision {
  const enabled = input.aethelHarnessEnabled ?? AethelHarnessSettings.isEnabled();
  if (!enabled) {
    return { action: "allow", reason: "harness off" };
  }
  return decidePreTool(input.name, input.inputBytes, input.ranged);
}
