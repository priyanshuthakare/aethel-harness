/**
 * T3-side tool-result presenter (Approach B).
 * Installed into `apps/server/src/aethel/ToolResultPresenter.ts` via setup_t3_harness.sh.
 */
import {
  isAethelHarnessEnabled,
  maybePresentTurnItemUpdated as presentEvent,
  presentFlaggedToolResult,
} from "@aethel/harness"

export { presentFlaggedToolResult as present }

/**
 * Env-aware wrapper: reads AETHEL_HARNESS and stubs large command_execution outputs
 * before ProviderSessionManager ingests turn_item.updated into model-visible projection.
 */
export function maybePresentTurnItemUpdated<E extends { readonly type: string }>(
  event: E,
  options?: { aethelHarnessEnabled?: boolean },
): E {
  return presentEvent(
    event,
    options?.aethelHarnessEnabled ?? isAethelHarnessEnabled(),
  )
}
