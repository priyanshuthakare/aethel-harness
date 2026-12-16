/**
 * Flag-aware presenter for T3 ProviderSessionManager tool-result seams.
 * When harness is off, returns raw text unchanged (Task 8 contract).
 * When a ContextBudgetStore is supplied, large bodies are indexed for search.
 */
import { presentToolResult } from "./contextBudget.ts"
import type { ContextBudgetStore } from "./contextBudgetStore.ts"

export type PresentToolResultInput = {
  aethelHarnessEnabled: boolean
  callId: string
  text: string
  store?: ContextBudgetStore | null
}

export type MaybePresentTurnItemUpdatedOptions = {
  aethelHarnessEnabled: boolean
  /** When set, large bodies are indexed for aethel-context search. */
  store?: ContextBudgetStore | null
}

export function present({
  aethelHarnessEnabled,
  callId,
  text,
  store,
}: PresentToolResultInput): string {
  if (!aethelHarnessEnabled) {
    return text
  }
  if (store) {
    return store.presentToolResult(callId, text)
  }
  return presentToolResult(callId, text)
}

type TurnItemLike = {
  readonly id: string
  readonly type: string
  readonly output?: unknown
}

type TurnItemUpdatedLike = {
  readonly type: "turn_item.updated"
  readonly turnItem: TurnItemLike
  readonly [key: string]: unknown
}

function resolvePresentOptions(
  enabledOrOptions: boolean | MaybePresentTurnItemUpdatedOptions,
): MaybePresentTurnItemUpdatedOptions {
  if (typeof enabledOrOptions === "boolean") {
    return { aethelHarnessEnabled: enabledOrOptions }
  }
  return enabledOrOptions
}

/**
 * When harness is on, stub large command_execution outputs on turn_item.updated.
 * Other events / item kinds pass through unchanged (pure; no env reads).
 *
 * Accepts a boolean (legacy) or `{ aethelHarnessEnabled, store? }` so the T3
 * adapter can stay thin and pass ContextBudgetStore for search indexing.
 */
export function maybePresentTurnItemUpdated<E extends { readonly type: string }>(
  event: E,
  enabledOrOptions: boolean | MaybePresentTurnItemUpdatedOptions,
): E {
  const options = resolvePresentOptions(enabledOrOptions)
  if (!options.aethelHarnessEnabled || event.type !== "turn_item.updated") {
    return event
  }
  const updated = event as unknown as TurnItemUpdatedLike
  const item = updated.turnItem
  if (item?.type !== "command_execution" || typeof item.output !== "string") {
    return event
  }
  const output = present({
    aethelHarnessEnabled: true,
    callId: String(item.id),
    text: item.output,
    store: options.store,
  })
  if (output === item.output) {
    return event
  }
  return {
    ...updated,
    turnItem: {
      ...item,
      output,
    },
  } as unknown as E
}
