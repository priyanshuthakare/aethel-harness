/**
 * REST routes for harness settings and per-thread activity (desktop UI).
 */
import { AuthOrchestrationOperateScope, AuthOrchestrationReadScope } from "@t3tools/contracts";
import * as Effect from "effect/Effect";
import * as Layer from "effect/Layer";
import * as Option from "effect/Option";
import { HttpRouter, HttpServerRequest, HttpServerResponse } from "effect/http";

import * as EnvironmentAuth from "../auth/EnvironmentAuth.ts";
import {
  failEnvironmentAuthInvalid,
  failEnvironmentInternal,
  failEnvironmentScopeRequired,
} from "../auth/http.ts";
import { requestUrl } from "../requestUrl.ts";
import * as AethelHarnessSettings from "./AethelHarnessSettings.ts";
import * as HarnessThreadState from "./HarnessThreadState.ts";
import * as HarnessTurnHooks from "./HarnessTurnHooks.ts";

const PREFIX = "/api/aethel/harness";

const NO_STORE = { "cache-control": "no-store" };

const requireScope = (
  scope: typeof AuthOrchestrationReadScope | typeof AuthOrchestrationOperateScope,
) =>
  Effect.gen(function* () {
    const request = yield* HttpServerRequest.HttpServerRequest;
    const serverAuth = yield* EnvironmentAuth.EnvironmentAuth;
    const session = yield* serverAuth.authenticateHttpRequest(request).pipe(
      Effect.catchIf(EnvironmentAuth.isServerAuthCredentialError, (error) =>
        failEnvironmentAuthInvalid(
          EnvironmentAuth.serverAuthCredentialReason(error),
          EnvironmentAuth.serverAuthDpopFailureReason(error),
          EnvironmentAuth.serverAuthCredentialFailureReason(error),
        ),
      ),
      Effect.catchIf(EnvironmentAuth.isServerAuthInternalError, (error) =>
        failEnvironmentInternal("internal_error", error),
      ),
    );
    if (!session.scopes.includes(scope)) {
      return yield* failEnvironmentScopeRequired(scope);
    }
  });

function projectRootFromRequest(request: HttpServerRequest.HttpServerRequest.Service): string {
  const url = requestUrl(request);
  if (Option.isNone(url)) return process.cwd();
  const cwd = url.value.searchParams.get("projectRoot")?.trim();
  return cwd || process.cwd();
}

const settingsGetRoute = HttpRouter.add("GET", `${PREFIX}/settings`, () =>
  Effect.gen(function* () {
    yield* requireScope(AuthOrchestrationReadScope);
    const request = yield* HttpServerRequest.HttpServerRequest;
    const projectRoot = projectRootFromRequest(request);
    const overlay = AethelHarnessSettings.readOverlay(projectRoot);
    const resolved = AethelHarnessSettings.resolveForProject(projectRoot);
    return HttpServerResponse.json(
      {
        overlay,
        resolved: {
          masterEnabled: resolved.masterEnabled,
          envForced: resolved.envForced,
          aspects: resolved.aspects,
        },
      },
      { headers: NO_STORE },
    );
  }),
);

const settingsPutRoute = HttpRouter.add("PUT", `${PREFIX}/settings`, () =>
  Effect.gen(function* () {
    yield* requireScope(AuthOrchestrationOperateScope);
    const request = yield* HttpServerRequest.HttpServerRequest;
    const projectRoot = projectRootFromRequest(request);
    const body = yield* request.json.pipe(
      Effect.catchAll(() => Effect.succeed({} as Record<string, unknown>)),
    );
    AethelHarnessSettings.writeOverlay(
      {
        enabled: body.enabled === true,
        aspects:
          body.aspects && typeof body.aspects === "object"
            ? (body.aspects as NonNullable<AethelHarnessSettings.HarnessSettingsOverlay["aspects"]>)
            : undefined,
      },
      projectRoot,
    );
    const resolved = AethelHarnessSettings.resolveForProject(projectRoot);
    return HttpServerResponse.json({ resolved }, { headers: NO_STORE });
  }),
);

const threadGetRoute = HttpRouter.add("GET", `${PREFIX}/threads/*`, () =>
  Effect.gen(function* () {
    yield* requireScope(AuthOrchestrationReadScope);
    const request = yield* HttpServerRequest.HttpServerRequest;
    const url = requestUrl(request);
    if (Option.isNone(url)) {
      return HttpServerResponse.empty({ status: 400, headers: NO_STORE });
    }
    const segments = url.value.pathname.split("/").filter(Boolean);
    const threadId = segments[segments.length - 1] ?? "";
    const projectRoot = projectRootFromRequest(request);
    const record = HarnessThreadState.getThreadRecord(projectRoot, threadId);
    const resolved = AethelHarnessSettings.resolveForProject(projectRoot);
    return HttpServerResponse.json({ threadId, record, resolved }, { headers: NO_STORE });
  }),
);

const ownerMarkRoute = HttpRouter.add("POST", `${PREFIX}/threads/*/owner-mark`, () =>
  Effect.gen(function* () {
    yield* requireScope(AuthOrchestrationOperateScope);
    const request = yield* HttpServerRequest.HttpServerRequest;
    const url = requestUrl(request);
    if (Option.isNone(url)) {
      return HttpServerResponse.empty({ status: 400, headers: NO_STORE });
    }
    const segments = url.value.pathname.split("/").filter(Boolean);
    const threadId = segments[segments.length - 2] ?? "";
    const projectRoot = projectRootFromRequest(request);
    const body = yield* request.json.pipe(
      Effect.catchAll(() => Effect.succeed({ mark: "not_successful" } as Record<string, unknown>)),
    );
    const mark = body.mark === "successful" ? ("successful" as const) : ("not_successful" as const);
    const record = HarnessTurnHooks.submitOwnerMark({
      projectRoot,
      threadId,
      mark,
      lessonBody: typeof body.lessonBody === "string" ? body.lessonBody : undefined,
    });
    return HttpServerResponse.json({ record }, { headers: NO_STORE });
  }),
);

export const layer = Layer.mergeAll(
  settingsGetRoute,
  settingsPutRoute,
  threadGetRoute,
  ownerMarkRoute,
);