/**
 * Resolves harness paths and user task text from orchestration state (EffectWorker).
 */
import type { RunId, ThreadId } from "@t3tools/contracts";
import * as Effect from "effect/Effect";
import * as Option from "effect/Option";

import * as ProjectionStore from "../orchestration-v2/ProjectionStore.ts";
import * as ThreadManagementService from "../orchestration-v2/ThreadManagementService.ts";
import {
  listGitChangedPaths,
  runDefaultProjectCheck,
} from "./HarnessProjectCheck.ts";
import * as AethelHarnessSettings from "./AethelHarnessSettings.ts";
import * as HarnessTurnHooks from "./HarnessTurnHooks.ts";
import { normalizeHarnessProjectRoot } from "./HarnessWorkspace.ts";
import { aspectEnabled } from "@aethel/harness";

export type HarnessTurnContext = {
  readonly projectRoot: string;
  readonly workspaceRoot: string;
  readonly taskText: string;
};

export function resolveTurnContext(input: {
  readonly threads: ThreadManagementService.ThreadManagementService["Service"];
  readonly projectionStore: ProjectionStore.ProjectionStoreV2["Service"];
  readonly threadId: ThreadId;
  readonly runId: RunId;
}): Effect.Effect<HarnessTurnContext, never> {
  return Effect.gen(function* () {
    const shell = yield* input.threads.getThreadShell(input.threadId).pipe(
      Effect.catchAll(() => Effect.succeed(null)),
    );
    let projectRoot = normalizeHarnessProjectRoot(shell?.worktreePath ?? null);
    if (projectRoot === process.cwd()) {
      const cwds = yield* input.projectionStore.getLiveSessionCwds().pipe(
        Effect.catchAll(() => Effect.succeed(new Map<ThreadId, ReadonlyArray<{ readonly cwd: string }>>())),
      );
      const live = cwds.get(input.threadId)?.[0]?.cwd;
      if (live) {
        projectRoot = normalizeHarnessProjectRoot(live);
      }
    }

    const records = yield* input.projectionStore
      .getThreadRecords(input.threadId, ["messages", "runs"], { runIds: [input.runId] })
      .pipe(Effect.catchAll(() => Effect.succeed({ messages: [], runs: [] })));
    const run = records.runs.find((row) => row.id === input.runId);
    const message =
      run === undefined
        ? undefined
        : records.messages.find((row) => row.id === run.userMessageId);
    const taskText = message?.text?.trim() ?? "";

    return {
      projectRoot,
      workspaceRoot: projectRoot,
      taskText,
    };
  });
}

export function finishTurnWithHarnessValidation(input: {
  readonly threadId: ThreadId;
  readonly runId: RunId;
  readonly context: HarnessTurnContext;
}): Effect.Effect<void, never> {
  return Effect.tryPromise({
    try: async () => {
      const changedPaths = listGitChangedPaths(input.context.workspaceRoot);
      const settings = AethelHarnessSettings.resolveForProject(input.context.projectRoot);
      const check = aspectEnabled(settings.aspects, "check")
        ? runDefaultProjectCheck(input.context.workspaceRoot)
        : null;
      await HarnessTurnHooks.onTurnCompletedAsync({
        projectRoot: input.context.projectRoot,
        threadId: input.threadId,
        runId: input.runId,
        taskText: input.context.taskText,
        workspaceRoot: input.context.workspaceRoot,
        changedPaths,
        check,
      });
    },
    catch: () => undefined,
  }).pipe(Effect.asVoid, Effect.catchAll(() => Effect.void));
}