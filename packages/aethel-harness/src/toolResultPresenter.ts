/**
 * Flag-aware presenter for T3 ProviderSessionManager tool-result seams.
 * When harness is off, returns raw text unchanged (Task 8 contract).
 */
import { presentToolResult } from "./contextBudget.ts"

export type PresentToolResultInput = {
  aethelHarnessEnabled: boolean
  callId: string
  text: string
}

export function present({
  aethelHarnessEnabled,
  callId,
  text,
}: PresentToolResultInput): string {
  if (!aethelHarnessEnabled) {
    return text
  }
  return presentToolResult(callId, text)
}
