/**
 * Settle provider-turn.start when harness admission blocks before ProviderTurnStartService.start.
 */
import { HarnessBlocked } from "@aethel/harness";
import type { RunId, ThreadId } from "@t3tools/contracts";
import * as Effect from "effect/Effect";
import * as Option from "effect/Option";

import type * as ProjectionStore from "../orchestration-v2/ProjectionStore.ts";
import type * as ProviderTurnStartService from "../orchestration-v2/ProviderTurnStartService.ts";
import * as HarnessTurnHooks from "./HarnessTurnHooks.ts";

export function isHarnessBlockedCause(cause: unknown): cause is HarnessBlocked {
  return (
    cause instanceof HarnessBlocked ||
    (cause instanceof Error && cause.name === "HarnessBlocked")
  );
}

export function harnessBlockedUserMessage(cause: unknown): string {
  if (cause instanceof Error && cause.message.trim()) {
    return cause.message.trim();
  }
  return "Harness admission denied this turn.";
}

export function settleHarnessBlockedTurn(input: {
  readonly providerTurnStart: ProviderTurnStartService.ProviderTurnStartServiceV2["Service"];
  readonly projectionStore: ProjectionStore.ProjectionStoreV2["Service"];
  readonly threadId: ThreadId;
  readonly runId: RunId;
  readonly projectRoot: string;
  readonly message: string;
}): Effect.Effect<void> {
  return Effect.gen(function* () {
    yield* Effect.sync(() =>
      HarnessTurnHooks.onTurnGateFailed({
        projectRoot: input.projectRoot,
        threadId: input.threadId,
        runId: input.runId,
        message: input.message,
      }),
    );
    const run = yield* input.projectionStore
      .getRun(input.threadId, input.runId)
      .pipe(Effect.option);
    if (Option.isNone(run)) return;
    const value = run.value;
    if (
      value.status !== "starting" ||
      value.activeAttemptId == null ||
      value.rootNodeId == null
    ) {
      return;
    }
    yield* input.providerTurnStart
      .failStartingRun({
        threadId: input.threadId,
        runId: input.runId,
        attemptId: value.activeAttemptId,
        rootNodeId: value.rootNodeId,
        message: input.message.startsWith("Harness")
          ? input.message
          : `Harness: ${input.message}`,
      })
      .pipe(Effect.catchAll(() => Effect.void));
  });
}