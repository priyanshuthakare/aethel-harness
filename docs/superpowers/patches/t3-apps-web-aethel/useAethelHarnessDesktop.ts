import type { HarnessAspects, HarnessThreadActivity, ResolvedHarnessSettings } from "@aethel/harness";
import * as Option from "effect/Option";
import { useEffect, useRef, useState } from "react";
import { useGT } from "gt-react";

import { toastManager } from "../ui/toast";
import { useEnvironmentSessionState, usePreparedConnection } from "~/state/session";
import {
  fetchHarnessSettingsEffect,
  fetchHarnessThreadEffect,
  harnessHttpStatusFromCause,
  postHarnessOwnerMarkEffect,
  putHarnessSettingsEffect,
} from "./aethelHarnessApi";
import { runEnvironmentHarness } from "./runEnvironmentHarness";

const DEFAULT_RESOLVED: ResolvedHarnessSettings = {
  masterEnabled: false,
  envForced: false,
  aspects: { protect: true, remember: true, check: true },
};

/** Desktop loopback HTTP needs Bearer (or a credentialed cookie session) before harness routes accept the call. */
function harnessEnvironmentHttpReady(
  prepared: Option.Option<import("@t3tools/client-runtime/connection").PreparedConnection>,
  sessionAuthenticated: boolean,
): boolean {
  if (Option.isNone(prepared)) return false;
  if (sessionAuthenticated) return true;
  return prepared.value.httpAuthorization !== null;
}

const SETTINGS_LOAD_RETRY_MS = [0, 500, 1_500, 3_000] as const;

function delay(ms: number): Promise<void> {
  return new Promise((resolve) => window.setTimeout(resolve, ms));
}

async function runHarnessResult<T>(
  effect: Parameters<typeof runEnvironmentHarness<T, unknown>>[0],
): Promise<{ ok: true; data: T } | { ok: false; status: number | null }> {
  try {
    const data = await runEnvironmentHarness(effect);
    return { ok: true, data };
  } catch (cause) {
    return { ok: false, status: harnessHttpStatusFromCause(cause) };
  }
}

export function useAethelHarnessDesktop(input: {
  environmentId: string | null;
  projectRoot: string | null;
  threadId: string | null;
}) {
  const gt = useGT();
  const prepared = usePreparedConnection(input.environmentId);
  const sessionState = useEnvironmentSessionState(input.environmentId);
  const sessionAuthenticated = sessionState.data?.authenticated === true;
  const settingsLoadErrorShown = useRef(false);
  const [resolved, setResolved] = useState<ResolvedHarnessSettings>(DEFAULT_RESOLVED);
  const [aspects, setAspects] = useState<HarnessAspects>(DEFAULT_RESOLVED.aspects);
  const [activity, setActivity] = useState<HarnessThreadActivity>({
    phase: "idle",
    updatedAt: new Date(0).toISOString(),
  });
  const [pendingReview, setPendingReview] =
    useState<import("./aethelHarnessApi").HarnessThreadResponse["record"]["pendingReview"]>(null);
  const [refreshKey, setRefreshKey] = useState(0);

  useEffect(() => {
    if (!harnessEnvironmentHttpReady(prepared, sessionAuthenticated)) return;
    let cancelled = false;
    void (async () => {
      let lastStatus: number | null = null;
      for (const waitMs of SETTINGS_LOAD_RETRY_MS) {
        if (cancelled) return;
        if (waitMs > 0) await delay(waitMs);
        const result = await runHarnessResult(
          fetchHarnessSettingsEffect(prepared.value, input.projectRoot),
        );
        if (cancelled) return;
        if (result.ok) {
          settingsLoadErrorShown.current = false;
          setResolved(result.data.resolved);
          setAspects(result.data.resolved.aspects);
          return;
        }
        lastStatus = result.status;
        const retryable = result.status === null || result.status === 401;
        if (!retryable) break;
      }
      if (!settingsLoadErrorShown.current) {
        settingsLoadErrorShown.current = true;
        const statusHint =
          lastStatus === 401
            ? gt`The environment rejected the request (not signed in yet). Try reconnecting.`
            : lastStatus != null
              ? gt`The environment returned HTTP ${{ status: String(lastStatus) }}.`
              : gt`The environment did not return harness state. Reconnect or update Aethel if this persists.`;
        toastManager.add({
          type: "error",
          title: gt`Could not load harness settings`,
          description: statusHint,
        });
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [prepared, sessionAuthenticated, input.projectRoot, refreshKey, gt]);

  useEffect(() => {
    if (
      !harnessEnvironmentHttpReady(prepared, sessionAuthenticated) ||
      !input.threadId
    ) {
      return;
    }
    const pollMs = resolved.masterEnabled ? 1500 : 8000;
    let cancelled = false;
    const tick = () => {
      void runHarnessResult(
        fetchHarnessThreadEffect(prepared.value, input.projectRoot, input.threadId!),
      ).then((result) => {
        if (cancelled || !result.ok) return;
        setResolved(result.data.resolved);
        setActivity(result.data.record.activity);
        setPendingReview(result.data.record.pendingReview);
      });
    };
    tick();
    const id = window.setInterval(tick, pollMs);
    return () => {
      cancelled = true;
      window.clearInterval(id);
    };
  }, [
    prepared,
    sessionAuthenticated,
    input.projectRoot,
    input.threadId,
    resolved.masterEnabled,
    refreshKey,
  ]);

  const saveSettings = async (next: {
    enabled: boolean;
    aspects: HarnessAspects;
  }): Promise<{ ok: true } | { ok: false; reason: "offline" | "denied" | "error" }> => {
    if (Option.isNone(prepared)) return { ok: false, reason: "offline" };
    const result = await runHarnessResult(
      putHarnessSettingsEffect(prepared.value, input.projectRoot, next),
    );
    if (result.ok) {
      setResolved(result.data.resolved);
      setAspects(result.data.resolved.aspects);
      setRefreshKey((k) => k + 1);
      return { ok: true };
    }
    if (result.status === 401 || result.status === 403) {
      return { ok: false, reason: "denied" };
    }
    return { ok: false, reason: "error" };
  };

  const submitOwnerMark = async (mark: "successful" | "not_successful") => {
    if (Option.isNone(prepared) || !input.threadId) return;
    await runHarnessResult(
      postHarnessOwnerMarkEffect(prepared.value, input.projectRoot, input.threadId, mark),
    );
    setRefreshKey((k) => k + 1);
  };

  return {
    connected: Option.isSome(prepared),
    resolved,
    aspects,
    activity,
    pendingReview,
    saveSettings,
    submitOwnerMark,
    refresh: () => setRefreshKey((k) => k + 1),
  };
}