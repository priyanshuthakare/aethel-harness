/**
 * T3 tool-result presenter (Approach B′).
 * Stubs large command_execution outputs before model-visible ingest.
 * Optional AETHEL_CONTEXT_DB indexes full bodies for aethel-context search.
 */
import {
  maybePresentTurnItemUpdated as packageMaybePresent,
  openContextBudgetStore,
  presentFlaggedToolResult,
  type ContextBudgetStore,
} from "@aethel/harness";
import * as AethelHarnessSettings from "./AethelHarnessSettings.ts";

export { presentFlaggedToolResult as present };

let store: ContextBudgetStore | null | undefined;

function getStore(): ContextBudgetStore | null {
  if (store !== undefined) {
    return store;
  }
  store = openContextBudgetStore();
  return store ?? null;
}

/** Env + overlay aware wrapper used by ProviderSessionManager ingest. */
export function maybePresentTurnItemUpdated<E extends { readonly type: string }>(
  event: E,
  options?: { aethelHarnessEnabled?: boolean },
): E {
  return packageMaybePresent(event, {
    aethelHarnessEnabled: options?.aethelHarnessEnabled ?? AethelHarnessSettings.isEnabled(),
    store: getStore(),
  });
}
