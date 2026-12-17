import type { HarnessAspects, HarnessThreadActivity, ResolvedHarnessSettings } from "@aethel/harness";
import type { EnvironmentId } from "@t3tools/contracts";
import { RemoteEnvironmentAuthUndeclaredStatusError } from "@t3tools/client-runtime/authorization";
import * as EnvironmentRegistry from "@t3tools/client-runtime/connection/registry";
import {
  executeConnectedEnvironmentHttpRequest,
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

/** Same pattern as auth access atoms and cloud link: live supervisor credentials, not a stale PreparedConnection snapshot. */
function harnessConnectedJsonEffect<T>(input: {
  readonly environmentId: EnvironmentId;
  readonly method: "GET" | "PUT" | "POST";
  readonly pathname: string;
  readonly projectRoot: string | null;
  readonly body?: unknown;
}): Effect.Effect<T, unknown, EnvironmentRegistry.EnvironmentRegistry | HttpClient.HttpClient> {
  return Effect.gen(function* () {
    const registry = yield* EnvironmentRegistry.EnvironmentRegistry;
    let requestUrl = "";
    return yield* registry.run(
      input.environmentId,
      executeConnectedEnvironmentHttpRequest({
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
      }),
    );
  });
}

function extractUndeclaredStatus(cause: unknown): RemoteEnvironmentAuthUndeclaredStatusError | null {
  if (isUndeclaredStatus(cause)) return cause;
  if (Cause.isCause(cause)) {
    return Option.getOrNull(Cause.findErrorOption(cause, isUndeclaredStatus));
  }
  if (typeof cause === "object" && cause !== null && "cause" in cause) {
    const nested = (cause as { cause: unknown }).cause;
    if (nested !== cause) return extractUndeclaredStatus(nested);
  }
  return null;
}

/** Map environment HTTP failures to status for UI toasts. */
export function harnessHttpStatusFromCause(cause: unknown): number | null {
  const error = extractUndeclaredStatus(cause);
  return error === null ? null : error.status;
}

export function fetchHarnessSettingsEffect(environmentId: EnvironmentId, projectRoot: string | null) {
  return harnessConnectedJsonEffect<HarnessSettingsResponse>({
    environmentId,
    method: "GET",
    pathname: "/api/aethel/harness/settings",
    projectRoot,
  });
}

export function putHarnessSettingsEffect(
  environmentId: EnvironmentId,
  projectRoot: string | null,
  body: { enabled: boolean; aspects: HarnessAspects },
) {
  return harnessConnectedJsonEffect<{ resolved: ResolvedHarnessSettings }>({
    environmentId,
    method: "PUT",
    pathname: "/api/aethel/harness/settings",
    projectRoot,
    body,
  });
}

export function fetchHarnessThreadEffect(
  environmentId: EnvironmentId,
  projectRoot: string | null,
  threadId: string,
) {
  return harnessConnectedJsonEffect<HarnessThreadResponse>({
    environmentId,
    method: "GET",
    pathname: `/api/aethel/harness/threads/${encodeURIComponent(threadId)}`,
    projectRoot,
  });
}

export function postHarnessOwnerMarkEffect(
  environmentId: EnvironmentId,
  projectRoot: string | null,
  threadId: string,
  mark: "successful" | "not_successful",
) {
  return harnessConnectedJsonEffect<{ record: HarnessThreadResponse["record"] }>({
    environmentId,
    method: "POST",
    pathname: `/api/aethel/harness/threads/${encodeURIComponent(threadId)}/owner-mark`,
    projectRoot,
    body: { mark },
  });
}