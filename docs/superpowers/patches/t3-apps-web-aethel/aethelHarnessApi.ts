import type { HarnessAspects, HarnessThreadActivity, ResolvedHarnessSettings } from "@aethel/harness";
import type { PreparedConnection } from "@t3tools/client-runtime/connection";
import { RemoteEnvironmentAuthUndeclaredStatusError } from "@t3tools/client-runtime/authorization";
import { RemoteEnvironmentAuthorization } from "../../../../../packages/client-runtime/src/authorization/service.ts";
import * as ManagedRelay from "@t3tools/client-runtime/relay";
import {
  executeAuthenticatedEnvironmentHttpRequest,
  withOrchestrationProtocolHeader,
} from "@t3tools/client-runtime/state/environmentHttpAuth";
import * as Cause from "effect/Cause";
import * as Effect from "effect/Effect";
import * as Option from "effect/Option";
import * as Schema from "effect/Schema";
import { HttpClient, HttpClientRequest } from "effect/http";

export type HarnessSettingsResponse = {
  overlay: { enabled: boolean; aspects?: HarnessAspects };
  resolved: ResolvedHarnessSettings;
};

export type HarnessThreadResponse = {
  threadId: string;
  record: {
    activity: HarnessThreadActivity;
    pendingReview: {
      runId: string;
      validator: { outcome: string; testCount: number | null; checkCommand: string[] };
      ownerMark: string | null;
    } | null;
  };
  resolved: ResolvedHarnessSettings;
};

export type HarnessFetchResult<T> =
  | { readonly ok: true; readonly data: T }
  | { readonly ok: false; readonly status: number | null };

const HARNESS_TIMEOUT_MS = 15_000;
const isUndeclaredStatus = Schema.is(RemoteEnvironmentAuthUndeclaredStatusError);

function harnessUrl(sessionUrl: string, pathname: string, projectRoot: string | null): string {
  const u = new URL(sessionUrl);
  u.pathname = pathname;
  u.search = "";
  const root = projectRoot?.trim();
  if (root) {
    u.searchParams.set("projectRoot", root);
  }
  return u.toString();
}

function harnessJsonEffect<T>(input: {
  readonly prepared: PreparedConnection;
  readonly method: "GET" | "PUT" | "POST";
  readonly pathname: string;
  readonly projectRoot: string | null;
  readonly body?: unknown;
}): Effect.Effect<T, unknown, HttpClient.HttpClient> {
  return Effect.gen(function* () {
    const signer = yield* Effect.serviceOption(ManagedRelay.ManagedRelayDpopSigner);
    const remoteAuthorization = yield* Effect.serviceOption(RemoteEnvironmentAuthorization);
    let requestUrl = "";
    return yield* executeAuthenticatedEnvironmentHttpRequest({
      prepared: input.prepared,
      signer,
      remoteAuthorization,
      group: "auth",
      method: input.method,
      timeoutMs: HARNESS_TIMEOUT_MS,
      url: (urls) => {
        requestUrl = harnessUrl(urls.session(), input.pathname, input.projectRoot);
        return requestUrl;
      },
      request: ({ headers }) =>
        Effect.gen(function* () {
          const client = yield* HttpClient.HttpClient;
          const authHeaders = withOrchestrationProtocolHeader(headers);
          let req = HttpClientRequest.make(input.method)(requestUrl).pipe(
            HttpClientRequest.setHeaders({
              accept: "application/json",
              ...authHeaders,
            }),
          );
          if (input.body !== undefined) {
            req = HttpClientRequest.bodyJson(req, input.body);
          }
          const response = yield* client.execute(req);
          if (response.status >= 200 && response.status < 300) {
            return (yield* response.json) as T;
          }
          return yield* Effect.fail(
            new RemoteEnvironmentAuthUndeclaredStatusError({ status: response.status }),
          );
        }),
    });
  });
}

/** Map environment HTTP failures to status for UI toasts. */
export function harnessHttpStatusFromCause(cause: unknown): number | null {
  if (isUndeclaredStatus(cause)) {
    return cause.status;
  }
  if (Cause.isCause(cause)) {
    return Option.match(Cause.findErrorOption(cause, isUndeclaredStatus), {
      onSome: (error) => error.status,
      onNone: () => null,
    });
  }
  return null;
}

export function fetchHarnessSettingsEffect(
  prepared: PreparedConnection,
  projectRoot: string | null,
) {
  return harnessJsonEffect<HarnessSettingsResponse>({
    prepared,
    method: "GET",
    pathname: "/api/aethel/harness/settings",
    projectRoot,
  });
}

export function putHarnessSettingsEffect(
  prepared: PreparedConnection,
  projectRoot: string | null,
  body: { enabled: boolean; aspects: HarnessAspects },
) {
  return harnessJsonEffect<{ resolved: ResolvedHarnessSettings }>({
    prepared,
    method: "PUT",
    pathname: "/api/aethel/harness/settings",
    projectRoot,
    body,
  });
}

export function fetchHarnessThreadEffect(
  prepared: PreparedConnection,
  projectRoot: string | null,
  threadId: string,
) {
  return harnessJsonEffect<HarnessThreadResponse>({
    prepared,
    method: "GET",
    pathname: `/api/aethel/harness/threads/${encodeURIComponent(threadId)}`,
    projectRoot,
  });
}

export function postHarnessOwnerMarkEffect(
  prepared: PreparedConnection,
  projectRoot: string | null,
  threadId: string,
  mark: "successful" | "not_successful",
) {
  return harnessJsonEffect<{ record: HarnessThreadResponse["record"] }>({
    prepared,
    method: "POST",
    pathname: `/api/aethel/harness/threads/${encodeURIComponent(threadId)}/owner-mark`,
    projectRoot,
    body: { mark },
  });
}