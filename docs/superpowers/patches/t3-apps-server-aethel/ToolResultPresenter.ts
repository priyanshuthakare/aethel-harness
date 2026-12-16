/**
 * T3 tool-result presenter.
 * Context-mode owns large tool output. Aethel leaves the provider text unchanged.
 */
import { maybePresentTurnItemUpdated as packageMaybePresent } from "@aethel/harness";

export function maybePresentTurnItemUpdated<E extends { readonly type: string }>(
  event: E,
  options?: { aethelHarnessEnabled?: boolean },
): E {
  return packageMaybePresent(event, {
    aethelHarnessEnabled: options?.aethelHarnessEnabled ?? false,
  });
}
