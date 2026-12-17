/**
 * REST routes for harness settings and per-thread activity (desktop UI).
 */
import { parseHarnessSettingsOverlay } from "@aethel/harness";
import {
  AuthFilesystemWriteScope,
  AuthOrchestrationOperateScope,
  AuthOrchestrationReadScope,
  AuthSettingsWriteScope,
} from "@t3tools/contracts";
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
import { normalizeHarnessProjectRoot } from "./HarnessWorkspace.ts";

const PREFIX = "/api/aethel/harness";

const NO_STORE = { "cache-control": "no-store" };

const authenticateSession = Effect.gen(function* () {
  const request = yield* HttpServerRequest.HttpServerRequest;
  const serverAuth = yield* EnvironmentAuth.EnvironmentAuth;
  return yield* serverAuth.authenticateHttpRequest(request).pipe(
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
});

const requireScope = (
  scope: typeof AuthOrchestrationReadScope | typeof AuthOrchestrationOperateScope,
) =>
  Effect.gen(function* () {
    const session = yield* authenticateSession;
    if (!session.scopes.includes(scope)) {
      return yield* failEnvironmentScopeRequired(scope);
    }
  });

/** Persist harness overlay (settings file), not agent orchestration. */
const requireHarnessSettingsWrite = () =>
  Effect.gen(function* () {
    const session = yield* authenticateSession;
    const canWrite =
      session.scopes.includes(AuthSettingsWriteScope) ||
      session.scopes.includes(AuthOrchestrationOperateScope) ||
      session.scopes.includes(AuthFilesystemWriteScope);
    if (!canWrite) {
      return yield* failEnvironmentScopeRequired(AuthSettingsWriteScope);
    }
  });

function projectRootFromRequest(request: HttpServerRequest.HttpServerRequest): string | null {
  const url = requestUrl(request);
  if (Option.isNone(url)) return null;
  const cwd = url.value.searchParams.get("projectRoot")?.trim();
  return cwd ? normalizeHarnessProjectRoot(cwd) : null;
}

const settingsGetRoute = HttpRouter.add("GET", `${PREFIX}/settings`, () =>
  Effect.gen(function* () {
    yield* requireScope(AuthOrchestrationReadScope);
    const request = yield* HttpServerRequest.HttpServerRequest;
    const projectRoot = projectRootFromRequest(request) ?? process.cwd();
    const overlay = AethelHarnessSettings.readOverlay(projectRoot);
    const resolved = AethelHarnessSettings.resolveForProject(projectRoot);
    return yield* HttpServerResponse.json(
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
    yield* requireHarnessSettingsWrite();
    const request = yield* HttpServerRequest.HttpServerRequest;
    const projectRoot = projectRootFromRequest(request);
    if (!projectRoot) return HttpServerResponse.empty({ status: 400 });
    const body = yield* request.json.pipe(Effect.catch(() => Effect.succeed(null)));
    if (
      typeof body !== "object" || body === null || !("enabled" in body) ||
      typeof body.enabled !== "boolean"
    ) {
      return HttpServerResponse.empty({ status: 400 });
    }
    AethelHarnessSettings.writeOverlay(parseHarnessSettingsOverlay(body), projectRoot);
    const resolved = AethelHarnessSettings.resolveForProject(projectRoot);
    return yield* HttpServerResponse.json({ resolved }, { headers: NO_STORE });
  }),
);

const threadGetRoute = HttpRouter.add("GET", `${PREFIX}/threads/:threadId`, () =>
  Effect.gen(function* () {
    yield* requireScope(AuthOrchestrationReadScope);
    const request = yield* HttpServerRequest.HttpServerRequest;
    const { threadId } = yield* HttpRouter.params;
    if (!threadId) return HttpServerResponse.empty({ status: 400 });
    const projectRoot = projectRootFromRequest(request);
    if (!projectRoot) return HttpServerResponse.empty({ status: 400 });
    const record = HarnessThreadState.getThreadRecord(projectRoot, threadId);
    const resolved = AethelHarnessSettings.resolveForProject(projectRoot);
    return yield* HttpServerResponse.json({ threadId, record, resolved }, { headers: NO_STORE });
  }),
);

const ownerMarkRoute = HttpRouter.add("POST", `${PREFIX}/threads/:threadId/owner-mark`, () =>
  Effect.gen(function* () {
    yield* requireScope(AuthOrchestrationOperateScope);
    const request = yield* HttpServerRequest.HttpServerRequest;
    const { threadId } = yield* HttpRouter.params;
    if (!threadId) return HttpServerResponse.empty({ status: 400 });
    const projectRoot = projectRootFromRequest(request);
    if (!projectRoot) return HttpServerResponse.empty({ status: 400 });
    const body = yield* request.json.pipe(Effect.catch(() => Effect.succeed(null)));
    if (
      typeof body !== "object" || body === null || !("mark" in body) ||
      (body.mark !== "successful" && body.mark !== "not_successful")
    ) {
      return HttpServerResponse.empty({ status: 400 });
    }
    const current = HarnessThreadState.getThreadRecord(projectRoot, threadId);
    if (!("runId" in body) || typeof body.runId !== "string" ||
        current.activity.phase !== "review" || current.activity.runId !== body.runId ||
        current.pendingReview?.runId !== body.runId) {
      return HttpServerResponse.empty({ status: 409 });
    }
    const record = HarnessTurnHooks.submitOwnerMark({
      projectRoot,
      threadId,
      mark: body.mark,
      ...("lessonBody" in body && typeof body.lessonBody === "string"
        ? { lessonBody: body.lessonBody }
        : {}),
    });
    return yield* HttpServerResponse.json({ record }, { headers: NO_STORE });
  }),
);

export const layer = Layer.mergeAll(
  settingsGetRoute,
  settingsPutRoute,
  threadGetRoute,
  ownerMarkRoute,
);