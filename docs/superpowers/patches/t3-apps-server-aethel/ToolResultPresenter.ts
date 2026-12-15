/**
 * T3-side tool-result presenter (Approach B).
 * Installed into `apps/server/src/aethel/ToolResultPresenter.ts` via setup_t3_harness.sh.
 *
 * Optional AETHEL_CONTEXT_DB enables SQLite FTS indexing via ContextBudgetStore.
 */
import { join } from "node:path"
import {
  ContextBudgetStore,
  presentFlaggedToolResult,
} from "@aethel/harness"
import * as AethelHarnessSettings from "./AethelHarnessSettings.ts"

export { presentFlaggedToolResult as present }

let store: ContextBudgetStore | null | undefined

function getStore(): ContextBudgetStore | null {
  if (store !== undefined) {
    return store
  }
  const path = (process.env.AETHEL_CONTEXT_DB ?? "").trim()
  if (!path) {
    store = null
    return store
  }
  const dbPath = path.endsWith(".db") ? path : join(path, "context.db")
  store = new ContextBudgetStore(dbPath)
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
  const enabled =
    options?.aethelHarnessEnabled ?? AethelHarnessSettings.isEnabled()
  if (!enabled || event.type !== "turn_item.updated") {
    return event
  }
  const updated = event as unknown as {
    type: "turn_item.updated"
    turnItem: { id: string; type: string; output?: unknown }
    [key: string]: unknown
  }
  const item = updated.turnItem
  if (item?.type !== "command_execution" || typeof item.output !== "string") {
    return event
  }
  const output = presentFlaggedToolResult({
    aethelHarnessEnabled: true,
    callId: String(item.id),
    text: item.output,
    store: getStore(),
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
