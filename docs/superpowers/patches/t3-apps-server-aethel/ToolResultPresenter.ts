/**
 * T3-side tool-result presenter (Approach B′).
 * Installed into `apps/server/src/aethel/ToolResultPresenter.ts` via setup_t3_harness.sh.
 *
 * Thin adapter: package `maybePresentTurnItemUpdated` accepts optional store.
 * Optional AETHEL_CONTEXT_DB enables SQLite FTS indexing via ContextBudgetStore.
 */
import {
  maybePresentTurnItemUpdated as packageMaybePresent,
  openContextBudgetStore,
  presentFlaggedToolResult,
  type ContextBudgetStore,
} from "@aethel/harness"
import * as AethelHarnessSettings from "./AethelHarnessSettings.ts"

export { presentFlaggedToolResult as present }

let store: ContextBudgetStore | null | undefined

function getStore(): ContextBudgetStore | null {
  if (store !== undefined) {
    return store
  }
  store = openContextBudgetStore()
  return store
}

/**
 * Env + overlay aware wrapper: stubs large command_execution outputs before
 * ProviderSessionManager ingests turn_item.updated into model-visible projection.
 * When AETHEL_CONTEXT_DB is set, indexes full bodies for later search.
 */
export function maybePresentTurnItemUpdated<E extends { readonly type: string }>(
  event: E,
  options?: { aethelHarnessEnabled?: boolean },
): E {
  return packageMaybePresent(event, {
    aethelHarnessEnabled:
      options?.aethelHarnessEnabled ?? AethelHarnessSettings.isEnabled(),
    store: getStore(),
  })
}
