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
  options?: { aethelHarnessEnabled?: boolean; projectRoot?: string },
): E {
  if (event.type !== "turn_item.updated") return event;
  const enabled = options?.aethelHarnessEnabled ??
    AethelHarnessSettings.isProtectAdmissionEnabled(options?.projectRoot);
  if (!enabled) return event;
  try {
    return packageMaybePresent(event, { aethelHarnessEnabled: true, store: getStore() });
  } catch {
    // Keep the output cap even when the optional SQLite index is unavailable.
    return packageMaybePresent(event, { aethelHarnessEnabled: true });
  }
}
