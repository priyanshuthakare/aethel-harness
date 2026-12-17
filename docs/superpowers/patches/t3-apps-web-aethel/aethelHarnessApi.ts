import type { HarnessAspects, HarnessThreadActivity, ResolvedHarnessSettings } from "@aethel/harness";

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

function q(projectRoot: string | null, extra?: string): string {
  const root = projectRoot?.trim();
  const base = root ? `?projectRoot=${encodeURIComponent(root)}` : "";
  return extra ? `${base}${base ? "&" : "?"}${extra}` : base;
}

export type HarnessFetchResult<T> =
  | { readonly ok: true; readonly data: T }
  | { readonly ok: false; readonly status: number | null };

async function harnessFetch<T>(
  baseUrl: string,
  path: string,
  init?: RequestInit,
): Promise<HarnessFetchResult<T>> {
  try {
    const res = await fetch(`${baseUrl.replace(/\/$/, "")}${path}`, {
      credentials: "include",
      ...init,
      headers: { "content-type": "application/json", ...(init?.headers ?? {}) },
    });
    if (!res.ok) return { ok: false, status: res.status };
    return { ok: true, data: (await res.json()) as T };
  } catch {
    return { ok: false, status: null };
  }
}

export function fetchHarnessSettings(baseUrl: string, projectRoot: string | null) {
  return harnessFetch<HarnessSettingsResponse>(
    baseUrl,
    `/api/aethel/harness/settings${q(projectRoot)}`,
  );
}

export function putHarnessSettings(
  baseUrl: string,
  projectRoot: string | null,
  body: { enabled: boolean; aspects: HarnessAspects },
) {
  return harnessFetch<{ resolved: ResolvedHarnessSettings }>(
    baseUrl,
    `/api/aethel/harness/settings${q(projectRoot)}`,
    { method: "PUT", body: JSON.stringify(body) },
  );
}

export function fetchHarnessThread(
  baseUrl: string,
  projectRoot: string | null,
  threadId: string,
) {
  return harnessFetch<HarnessThreadResponse>(
    baseUrl,
    `/api/aethel/harness/threads/${encodeURIComponent(threadId)}${q(projectRoot)}`,
  );
}

export function postHarnessOwnerMark(
  baseUrl: string,
  projectRoot: string | null,
  threadId: string,
  mark: "successful" | "not_successful",
) {
  return harnessFetch<{ record: HarnessThreadResponse["record"] }>(
    baseUrl,
    `/api/aethel/harness/threads/${encodeURIComponent(threadId)}/owner-mark${q(projectRoot)}`,
    { method: "POST", body: JSON.stringify({ mark }) },
  );
}