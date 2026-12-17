/**
 * Resolves harness paths and user task text from orchestration state (EffectWorker).
 */
import type { RunId, ThreadId } from "@t3tools/contracts";
import * as Effect from "effect/Effect";
import * as Option from "effect/Option";

import type * as ProjectionStore from "../orchestration-v2/ProjectionStore.ts";
import type * as ProjectStore from "../orchestration-v2/ProjectStore.ts";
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
  readonly projects: ProjectStore.ProjectStoreV2["Service"] | undefined;
  readonly projectionStore: ProjectionStore.ProjectionStoreV2["Service"];
  readonly threadId: ThreadId;
  readonly runId: RunId;
}) {
  return Effect.gen(function* () {
    // Use the same folder as ProviderTurnStartService, even before the first session exists.
    const thread = yield* input.projectionStore.getThread(input.threadId);
    let cwd = thread.worktreePath;
    if (!cwd && input.projects) {
      const project = yield* input.projects.get(thread.projectId, { includeDeleted: true });
      cwd = Option.getOrUndefined(project)?.workspaceRoot ?? null;
    }
    if (!cwd?.trim()) return yield* Effect.fail(new Error("Project folder unavailable"));
    const projectRoot = normalizeHarnessProjectRoot(cwd);
    const settings = AethelHarnessSettings.resolveForProject(projectRoot);
    const message = settings.masterEnabled && settings.aspects.remember
      ? yield* input.projectionStore.getRunMessage(input.threadId, input.runId).pipe(
          Effect.orElseSucceed(() => undefined),
        )
      : undefined;
    const taskText = message?.text?.trim() ?? "";

    return {
      settings,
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
      const settings = AethelHarnessSettings.resolveForProject(input.context.projectRoot);
      if (!settings.masterEnabled) return;
      const checking = aspectEnabled(settings.aspects, "check");
      if (checking) HarnessTurnHooks.onValidationStart({ ...input, projectRoot: input.context.projectRoot });
      const changedPaths = checking ? await listGitChangedPaths(input.context.workspaceRoot) : [];
      const check = checking ? await runDefaultProjectCheck(input.context.workspaceRoot) : null;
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
    catch: (cause) => cause,
  }).pipe(Effect.catch(() => Effect.logWarning("Harness validation unavailable", { runId: input.runId })));
}
