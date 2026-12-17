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
} finally {
  await dispose();
  rmSync(root, { recursive: true, force: true });
}
