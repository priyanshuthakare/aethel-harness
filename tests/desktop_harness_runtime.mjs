// Run from vendor/t3code/apps/web via node --input-type=module < ... after pnpm install.
// Exercise the actual connected HTTP client and router without sockets, secrets or models.
import assert from "node:assert/strict";
import { mkdtempSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { AuthOrchestrationReadScope, AuthSettingsWriteScope } from "@t3tools/contracts";
import { EnvironmentRegistry, EnvironmentSupervisor } from "@t3tools/client-runtime/connection";
import { layerRemoteHttpClient } from "@t3tools/client-runtime/rpc";
import { Effect, Layer, Option, SubscriptionRef } from "effect";
import { HttpRouter } from "effect/http";
import * as Auth from "../server/src/auth/EnvironmentAuth.ts";
import * as HarnessHttp from "../server/src/aethel/HarnessHttp.ts";
import * as api from "./src/components/aethel/aethelHarnessApi.ts";

const root = mkdtempSync(join(tmpdir(), "harness #+& "));
const id = "desktop";
const scopes = [AuthOrchestrationReadScope];
const { handler, dispose } = HttpRouter.toWebHandler(
  HarnessHttp.layer.pipe(Layer.provideMerge(Layer.succeed(Auth.EnvironmentAuth, {
    authenticateHttpRequest: (request) => request.headers.authorization === "Bearer fixture"
      ? Effect.succeed({ scopes })
      : Effect.fail(new Auth.ServerAuthMissingCredentialError({})),
  }))),
  { disableLogger: true },
);
const prepared = await Effect.runPromise(SubscriptionRef.make(Option.some({
  environmentId: id, httpBaseUrl: "http://127.0.0.1:4783",
  target: { _tag: "PrimaryConnectionTarget" }, httpAuthorization: null,
})));
const run = (effect) => Effect.runPromise(effect.pipe(
  Effect.provideService(EnvironmentRegistry.EnvironmentRegistry, {
    run: (environment, request) => {
      assert.equal(environment, id);
      return Effect.provideService(request, EnvironmentSupervisor.EnvironmentSupervisor, { prepared });
    },
  }),
  Effect.provide(layerRemoteHttpClient(async (url, init) => {
    const request = new Request(url, init);
    assert.equal(new URL(request.url).searchParams.get("projectRoot"), root);
    return handler(request);
  })),
));
try {
  const get = () => run(api.fetchHarnessSettingsEffect(id, root));
  await assert.rejects(get, (error) => api.harnessHttpStatusFromCause(error) === 401);
  await Effect.runPromise(SubscriptionRef.update(prepared, Option.map((value) => ({
    ...value, httpAuthorization: { _tag: "Bearer", token: "fixture" },
  }))));
  assert.equal((await get()).overlay.enabled, false);
  const put = () => run(api.putHarnessSettingsEffect(id, root, {
    enabled: true, aspects: { protect: true, remember: false, check: false },
  }));
  await assert.rejects(put, (error) => api.harnessHttpStatusFromCause(error) === 403);
  scopes.push(AuthSettingsWriteScope);
  await put();
  assert.equal((await get()).overlay.enabled, true);
  assert.equal((await run(api.fetchHarnessThreadEffect(id, root, "thread:1"))).record.activity.phase, "idle");

  // The real worker must reach a stub provider, release admission, and settle a denied turn.
  const worker = await import("../server/src/orchestration-v2/EffectWorker.ts");
  const service = async (name, tag = name + "V2", implementation = {}) =>
    Layer.succeed((await import(`../server/src/orchestration-v2/${name}.ts`))[tag], implementation);
  const { ServerSettingsService } = await import("../server/src/serverSettings.ts");
  let driver = "codex";
  let starts = 0;
  let failure;
  const runRecord = {
    id: "run", threadId: "thread", activeAttemptId: "attempt", rootNodeId: "node",
    providerInstanceId: "instance", status: "starting",
  };
  const dependencies = Layer.mergeAll(
    await service("RunFinalizationService", "RunFinalizationService"),
    await service("ResourceCleanupService", "ResourceCleanupService"),
    await service("CheckpointRollbackService"),
    await service("ProviderSessionManager"),
    await service("ProviderTurnControlService"),
    await service("RuntimeRequestService"),
    await service("ThreadTitleRegenerationService", "ThreadTitleRegenerationService"),
    await service("ThreadManagementService", "ThreadManagementService"),
    await service("ProjectionMaintenance"),
    await service("ProviderTurnStartService", undefined, {
      start: () => Effect.sync(() => { starts++; runRecord.status = "failed"; }),
      failStartingRun: (args) => Effect.sync(() => { failure = args; }),
    }),
    await service("ProjectStore", undefined, { get: () => Effect.succeed(Option.some({ workspaceRoot: root })) }),
    await service("ProjectionStore", undefined, {
      getThread: () => Effect.succeed({ projectId: "project", worktreePath: null }),
      getRun: () => Effect.succeed(runRecord),
      getRunMessage: () => Effect.succeed({ text: "fixture" }),
    }),
    Layer.succeed(ServerSettingsService, {
      getSettings: Effect.sync(() => ({ providerInstances: { instance: { driver } } })),
    }),
  );
  await Effect.runPromise(Effect.gen(function* () {
    const executor = yield* worker.OrchestrationEffectExecutorV2;
    for (driver of ["codex", "acpRegistry", "unsupported"]) {
      runRecord.status = "starting";
      yield* executor.execute({ threadId: "thread", request: { type: "provider-turn.start", runId: "run" } });
    }
  }).pipe(Effect.provide(worker.layerExecutor.pipe(Layer.provide(dependencies)))));
  assert.equal(starts, 2);
  assert.equal(failure.attemptId, "attempt");
  assert.match(failure.message, /provider driver/);
} finally {
  await dispose();
  rmSync(root, { recursive: true, force: true });
}
