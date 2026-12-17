import { CONTEXT_BUDGET } from "./constants.ts"

export type PreToolDecision = {
  action: "allow" | "deny_rewrite"
  reason: string
}

export function decidePreTool(
  name: string,
  inputBytes: number,
  ranged: boolean,
): PreToolDecision {
  if (
    String(name).toLowerCase() === "read" &&
    !ranged &&
    Number(inputBytes) > CONTEXT_BUDGET.OUTPUT_CAP
  ) {
    return {
      action: "deny_rewrite",
      reason: "unranged Read exceeds OUTPUT_CAP; use a ranged read or ctx search",
    }
  }
  return { action: "allow", reason: "ok" }
}

/**
 * Present tool output for the model path. Bodies larger than REPLACE_TRIGGER_BYTES
 * are replaced with a stub (preview + index hint). Full indexing is owned by the
 * host ContextBudget store; this primitive only shapes the presented string.
 */
export function presentToolResult(callId: string, text: string, indexed = false): string {
  const raw = typeof text === "string" ? text : String(text)
  const encoded = Buffer.from(raw, "utf8")
  if (encoded.length <= CONTEXT_BUDGET.REPLACE_TRIGGER_BYTES) {
    return raw
  }
  const preview = encoded
    .subarray(0, CONTEXT_BUDGET.REPLACE_RETURN_BYTES)
    .toString("utf8")
  return (
    `[aethel-context] call_id=${callId} bytes=${encoded.length}\n` +
    `${preview}\n` +
    (indexed
      ? `[aethel-context] full output indexed; search with call_id or keywords`
      : `[aethel-context] preview only. Request a smaller range for more detail.`)
  )
}
