// Run from vendor/t3code/apps/web via node --input-type=module < ... after pnpm install.
// Exercise the actual connected HTTP client and router without sockets, secrets or models.
import assert from "node:assert/strict";
import { existsSync, mkdirSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { AuthOrchestrationOperateScope, AuthOrchestrationReadScope, AuthSettingsWriteScope } from "@t3tools/contracts";
import { EnvironmentRegistry, EnvironmentSupervisor } from "@t3tools/client-runtime/connection";
import { layerRemoteHttpClient } from "@t3tools/client-runtime/rpc";
import { Effect, Layer, Option, SubscriptionRef } from "effect";
import { HttpRouter } from "effect/http";
import * as Auth from "../server/src/auth/EnvironmentAuth.ts";
import * as HarnessHttp from "../server/src/aethel/HarnessHttp.ts";
import * as api from "./src/components/aethel/aethelHarnessApi.ts";

import * as settings from "../server/src/aethel/AethelHarnessSettings.ts";
import { runDefaultProjectCheck } from "../server/src/aethel/HarnessProjectCheck.ts";
import { onTurnCompleted } from "../server/src/aethel/HarnessTurnHooks.ts";
import { maybePresentTurnItemUpdated } from "../server/src/aethel/ToolResultPresenter.ts";
import { assertMountPathsAllowedIfEnabled } from "../server/src/aethel/EvalFence.ts";
import { resolveHarnessProjectRoot, resolveHarnessOverlayProjectRoot } from "./src/components/aethel/harnessProjectRoot.ts";

for (const key of ["AETHEL_HARNESS", "AETHEL_ADMISSION_DB", "AETHEL_CONTEXT_DB", "AETHEL_HARNESS_SETTINGS_PATH"]) {
  delete process.env[key];
}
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

  const empty = await handler(new Request("http://127.0.0.1:4783/api/aethel/harness/settings", {
    method: "PUT", headers: { authorization: "Bearer fixture" }, body: '{"enabled":true}',
  }));
  assert.equal(empty.status, 400);
  assert.equal(resolveHarnessProjectRoot(id, {
    kind: "project", members: [{ environmentId: "another", workspaceRoot: root }],
  }), null);
  const checkout = join(root, "checkout.json");
  mkdirSync(checkout);
  assert.equal(resolveHarnessOverlayProjectRoot({
    projectWorkspaceRoot: root, threadWorktreePath: checkout,
  }), checkout);
  assert.throws(() => assertMountPathsAllowedIfEnabled([root, "C:\\repo\\.AETHEL\\SECURITY"]));
  process.env.AETHEL_CONTEXT_DB = join(root, "broken.db");
  mkdirSync(process.env.AETHEL_CONTEXT_DB); // Opening a directory as SQLite fails.
  const output = "x".repeat(60000);
  const event = { type: "turn_item.updated", turnItem: { id: "call", type: "command_execution", output } };
  assert.equal(maybePresentTurnItemUpdated(event, { projectRoot: checkout }), event);
  const capped = maybePresentTurnItemUpdated(event, { projectRoot: root }).turnItem.output;
  assert.ok(capped.length < output.length);
  assert.match(capped, /preview only/);

  // The real worker must reach a stub provider, release admission, and settle a denied turn.
  const worker = await import("../server/src/orchestration-v2/EffectWorker.ts");
  const service = async (name, tag = name + "V2", implementation = {}) =>
    Layer.succeed((await import(`../server/src/orchestration-v2/${name}.ts`))[tag], implementation);
  const { ServerSettingsService } = await import("../server/src/serverSettings.ts");
  let driver = "codex";
  let starts = 0;
  let failure;
  let worktreePath = checkout;
  let messageReads = 0;
  let configReads = 0;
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
      getThread: () => Effect.succeed({ projectId: "project", worktreePath }),
      getRun: () => Effect.succeed(runRecord),
      getRunMessage: () => Effect.sync(() => { messageReads++; return { text: "fixture" }; }),
    }),
    Layer.succeed(ServerSettingsService, {
      getSettings: Effect.sync(() => { configReads++; return { providerInstances: { instance: { driver } } }; }),
    }),
  );
  await Effect.runPromise(Effect.gen(function* () {
    const executor = yield* worker.OrchestrationEffectExecutorV2;
    const start = () => {
      runRecord.status = "starting";
      failure = undefined;
      return executor.execute({ threadId: "thread", request: { type: "provider-turn.start", runId: "run" } });
    };
    process.env.AETHEL_ADMISSION_DB = root;
    yield* start();
    assert.equal(starts, 1);
    assert.equal(existsSync(join(checkout, ".aethel")), false);
    settings.writeOverlay({ enabled: true, aspects: { protect: false, remember: false, check: false } }, checkout);
    yield* start();
    assert.equal(starts, 2);
    assert.equal(configReads, 0);
    assert.equal(settings.isProtectAdmissionEnabled(root), true);
    worktreePath = null;
    // Optional activity storage is broken as well. Real admission still fails closed.
    mkdirSync(join(root, ".aethel", "harness-thread-state.json"));
    yield* start();
    assert.equal(starts, 2);
    assert.equal(failure.attemptId, "attempt");
    delete process.env.AETHEL_ADMISSION_DB;
    for (driver of ["codex", "acpRegistry", "unsupported"]) yield* start();
  }).pipe(Effect.provide(worker.layerExecutor.pipe(Layer.provide(dependencies)))));
  assert.equal(starts, 4);
  assert.equal(messageReads, 0);
  assert.equal(failure.attemptId, "attempt");
  assert.match(failure.message, /provider driver/);

  // A slow project check must leave the event loop available to other threads.
  mkdirSync(join(root, "tests"));
  writeFileSync(join(root, "tests", "test_fixture.py"), `import time, unittest
class TestFixture(unittest.TestCase):
    def test_slow(self):
        time.sleep(0.1)
`);
  let ticked = false;
  setTimeout(() => { ticked = true; }, 10);
  const check = await runDefaultProjectCheck(root);
  assert.ok(ticked);
  assert.equal(check.exitCode, 0);
  assert.equal(check.testCount, 1);

  rmSync(join(root, ".aethel", "harness-thread-state.json"), { recursive: true });
  settings.writeOverlay({ enabled: true, aspects: { protect: true, remember: false, check: true } }, root);
  onTurnCompleted({ projectRoot: root, workspaceRoot: root, threadId: "thread", runId: "new",
    taskText: "fixture", changedPaths: ["test.py"], check });
  scopes.push(AuthOrchestrationOperateScope);
  const mark = (runId) => run(api.postHarnessOwnerMarkEffect(id, root, "thread", runId, "successful"));
  await assert.rejects(() => mark("old"), (error) => api.harnessHttpStatusFromCause(error) === 409);
  const thread = await run(api.fetchHarnessThreadEffect(id, root, "thread"));
  assert.equal(thread.record.pendingReview.runId, "new");
  assert.equal(thread.record.pendingReview.validator.outcome, "pass");
  assert.equal((await mark("new")).record.pendingReview, null);
  assert.equal(existsSync(join(root, ".aethel", "harness-lessons.json")), false);
} finally {
  await dispose();
  rmSync(root, { recursive: true, force: true });
}
