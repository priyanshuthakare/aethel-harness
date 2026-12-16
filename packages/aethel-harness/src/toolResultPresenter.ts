/**
 * Tool-result seam for T3 ProviderSessionManager.
 * Context-mode owns large tool output. This presenter returns the raw text.
 */
import type { ContextBudgetStore } from "./contextBudgetStore.ts"

export type PresentToolResultInput = {
  aethelHarnessEnabled: boolean
  callId: string
  text: string
  store?: ContextBudgetStore | null
}

export type MaybePresentTurnItemUpdatedOptions = {
  aethelHarnessEnabled: boolean
  store?: ContextBudgetStore | null
}

export function present({
  aethelHarnessEnabled,
  callId,
  text,
  store,
}: PresentToolResultInput): string {
  void aethelHarnessEnabled
  void callId
  void store
  return text
}

/**
 * Leave provider tool output unchanged. Context-mode hooks and ctx_* tools
 * keep large results out of the model context.
 */
export function maybePresentTurnItemUpdated<E extends { readonly type: string }>(
  event: E,
  enabledOrOptions: boolean | MaybePresentTurnItemUpdatedOptions,
): E {
  void enabledOrOptions
  return event
}
