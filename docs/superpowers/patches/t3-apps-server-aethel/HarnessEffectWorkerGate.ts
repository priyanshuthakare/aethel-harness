/**
 * Settle provider-turn.start when harness admission blocks before ProviderTurnStartService.start.
 */
import { HarnessBlocked } from "@aethel/harness";
import type { OrchestrationV2Run } from "@t3tools/contracts";
import * as Effect from "effect/Effect";

import type * as ProviderTurnStartService from "../orchestration-v2/ProviderTurnStartService.ts";
import * as HarnessTurnHooks from "./HarnessTurnHooks.ts";

export function settleHarnessBlockedTurn(input: {
  readonly providerTurnStart: ProviderTurnStartService.ProviderTurnStartServiceV2["Service"];
  readonly run: OrchestrationV2Run;
  readonly projectRoot?: string;
  readonly cause: unknown;
}) {
  return Effect.gen(function* () {
    // T3 checks these original IDs before writing. Never fail a replacement attempt.
    const { threadId, id: runId, activeAttemptId, rootNodeId } = input.run;
    if (activeAttemptId == null || rootNodeId == null) return;
    const message = input.cause instanceof HarnessBlocked
      ? `Harness: ${input.cause.message}`
      : "Harness could not prepare this turn. Check the project folder and .aethel permissions.";
    yield* Effect.logWarning("Harness turn start blocked", { threadId, runId, message });
    yield* input.providerTurnStart.failStartingRun({
      threadId, runId, attemptId: activeAttemptId, rootNodeId, message,
    });
    const projectRoot = input.projectRoot;
    if (projectRoot) {
      // A read-only workspace must not prevent settlement.
      yield* Effect.try(() =>
        HarnessTurnHooks.onTurnGateFailed({ projectRoot, threadId, runId, message }),
      ).pipe(Effect.ignore);
    }
  });
}
