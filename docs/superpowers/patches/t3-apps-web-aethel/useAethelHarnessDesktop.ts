import type { HarnessAspects, HarnessThreadActivity, ResolvedHarnessSettings } from "@aethel/harness";
import { AuthOrchestrationReadScope, type EnvironmentId } from "@t3tools/contracts";
import * as Option from "effect/Option";
import { useEffect, useRef, useState } from "react";
import { useGT } from "gt-react";

import { toastManager } from "../ui/toast";
import { useEnvironmentScope, usePreparedConnection } from "~/state/session";
import {
  type HarnessThreadResponse,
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

const IDLE: HarnessThreadActivity = { phase: "idle", updatedAt: new Date(0).toISOString() };
type Settings = { key: string; resolved: ResolvedHarnessSettings };
// Chat and Tools can both be mounted for the same checkout.
const listeners = new Set<(settings: Settings) => void>();
const saving = new Set<string>();

const SETTINGS_LOAD_RETRY_MS = [0, 500, 1_500, 3_000] as const;

function delay(ms: number): Promise<void> {
  return new Promise((resolve) => window.setTimeout(resolve, ms));
}

async function runHarnessResult<T>(
  effect: Parameters<typeof runEnvironmentHarness<T, unknown>>[0],
  signal?: AbortSignal,
): Promise<{ ok: true; data: T } | { ok: false; status: number | null }> {
  try {
    const data = await runEnvironmentHarness(effect, signal ? { signal } : undefined);
    return { ok: true, data };
  } catch (cause) {
    return { ok: false, status: harnessHttpStatusFromCause(cause) };
  }
}

export function useAethelHarnessDesktop(input: {
  environmentId: EnvironmentId | null;
  projectRoot: string | null;
  threadId: string | null;
}) {
  const gt = useGT();
  const prepared = usePreparedConnection(input.environmentId);
  const canReadHarness = useEnvironmentScope(input.environmentId, AuthOrchestrationReadScope);
  const { environmentId, projectRoot, threadId } = input;
  const ready = canReadHarness && Option.isSome(prepared) && !!projectRoot?.trim();
  const key = JSON.stringify([environmentId, projectRoot]);
  const threadKey = JSON.stringify([key, threadId]);
  const [settings, setSettings] = useState<Settings | null>(null);
  const [thread, setThread] = useState<{
    key: string;
    record: HarnessThreadResponse["record"];
  } | null>(null);
  const connected = ready && settings?.key === key;
  const resolved = connected ? settings.resolved : DEFAULT_RESOLVED;
  const record = resolved.masterEnabled && thread?.key === threadKey ? thread.record : null;
  const pendingReview = record?.activity.phase === "review" ? record.pendingReview : null;
  const [refreshKey, setRefreshKey] = useState(0);
  const settingsLoadErrorShown = useRef<string | null>(null);

  useEffect(() => {
    if (environmentId === null || !ready) {
      setSettings(null);
      return;
    }
    const controller = new AbortController();
    const { signal } = controller;
    const onSave = (next: Settings) => {
      if (next.key !== key) return;
      controller.abort();
      setSettings(next);
    };
    listeners.add(onSave);
    void (async () => {
      let lastStatus: number | null = null;
      for (const waitMs of SETTINGS_LOAD_RETRY_MS) {
        if (signal.aborted) return;
        if (waitMs > 0) await delay(waitMs);
        if (signal.aborted) return;
        const result = await runHarnessResult(
          fetchHarnessSettingsEffect(environmentId, projectRoot), signal,
        );
        if (signal.aborted) return;
        if (result.ok) {
          settingsLoadErrorShown.current = null;
          setSettings({ key, resolved: result.data.resolved });
          return;
        }
        lastStatus = result.status;
        const retryable = result.status === null || result.status === 401;
        if (!retryable) break;
      }
      if (settingsLoadErrorShown.current !== key) {
        settingsLoadErrorShown.current = key;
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
      listeners.delete(onSave);
      controller.abort();
    };
  }, [prepared, ready, environmentId, projectRoot, key, refreshKey, gt]);

  useEffect(() => {
    if (environmentId === null || !threadId || !resolved.masterEnabled) {
      setThread(null);
      return;
    }
    const controller = new AbortController();
    let timer: number | undefined;
    const tick = async () => {
      const result = await runHarnessResult(
        fetchHarnessThreadEffect(environmentId, projectRoot, threadId), controller.signal,
      );
      if (controller.signal.aborted) return;
      // A slow activity read must never undo a settings save.
      if (result.ok) setThread({ key: threadKey, record: result.data.record });
      timer = window.setTimeout(tick, 1500);
    };
    void tick();
    return () => {
      controller.abort();
      window.clearTimeout(timer);
    };
  }, [prepared, environmentId, projectRoot, threadId, threadKey, resolved.masterEnabled, refreshKey]);

  const saveSettings = async (next: {
    enabled: boolean;
    aspects: HarnessAspects;
  }): Promise<{ ok: true } | { ok: false; reason: "offline" | "denied" | "error" }> => {
    if (environmentId === null || !connected) return { ok: false, reason: "offline" };
    if (saving.has(key)) return { ok: false, reason: "error" };
    saving.add(key);
    try {
      const result = await runHarnessResult(putHarnessSettingsEffect(environmentId, projectRoot, next));
      if (result.ok) {
        for (const notify of listeners) notify({ key, resolved: result.data.resolved });
        return { ok: true };
      }
      return { ok: false, reason: result.status === 401 || result.status === 403 ? "denied" : "error" };
    } finally {
      saving.delete(key);
    }
  };

  const submitOwnerMark = async (mark: "successful" | "not_successful") => {
    if (environmentId === null || !threadId || !pendingReview) return;
    const result = await runHarnessResult(
      postHarnessOwnerMarkEffect(environmentId, projectRoot, threadId, pendingReview.runId, mark),
    );
    if (!result.ok) {
      toastManager.add({
        type: "error",
        title: result.status === 409 ? gt`This review has changed` : gt`Could not save harness review`,
      });
    }
    setRefreshKey((k) => k + 1);
  };

  return {
    connected,
    resolved,
    aspects: resolved.aspects,
    activity: record?.activity ?? IDLE,
    pendingReview,
    saveSettings,
    submitOwnerMark,
    refresh: () => setRefreshKey((k) => k + 1),
  };
}
