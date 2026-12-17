import type { HarnessAspects, HarnessThreadActivity, ResolvedHarnessSettings } from "@aethel/harness";
import { useEffect, useState } from "react";

import { useEnvironmentHttpBaseUrl } from "~/state/environments";
import {
  fetchHarnessSettings,
  fetchHarnessThread,
  postHarnessOwnerMark,
  putHarnessSettings,
} from "./aethelHarnessApi";

const DEFAULT_RESOLVED: ResolvedHarnessSettings = {
  masterEnabled: false,
  envForced: false,
  aspects: { protect: true, remember: true, check: true },
};

export function useAethelHarnessDesktop(input: {
  environmentId: string | null;
  projectRoot: string | null;
  threadId: string | null;
}) {
  const baseUrl = useEnvironmentHttpBaseUrl(input.environmentId);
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
    if (!baseUrl) return;
    let cancelled = false;
    void fetchHarnessSettings(baseUrl, input.projectRoot).then((result) => {
      if (cancelled || !result.ok) return;
      setResolved(result.data.resolved);
      setAspects(result.data.resolved.aspects);
    });
    return () => {
      cancelled = true;
    };
  }, [baseUrl, input.projectRoot, refreshKey]);

  useEffect(() => {
    if (!baseUrl || !input.threadId) return;
  const pollMs = resolved.masterEnabled ? 1500 : 8000;
    let cancelled = false;
    const tick = () => {
      void fetchHarnessThread(baseUrl, input.projectRoot, input.threadId!).then((result) => {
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
  }, [baseUrl, input.projectRoot, input.threadId, resolved.masterEnabled, refreshKey]);

  const saveSettings = async (next: {
    enabled: boolean;
    aspects: HarnessAspects;
  }): Promise<{ ok: true } | { ok: false; reason: "offline" | "denied" | "error" }> => {
    if (!baseUrl) return { ok: false, reason: "offline" };
    const result = await putHarnessSettings(baseUrl, input.projectRoot, next);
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
    if (!baseUrl || !input.threadId) return;
    await postHarnessOwnerMark(baseUrl, input.projectRoot, input.threadId, mark);
    setRefreshKey((k) => k + 1);
  };

  return {
    baseUrl,
    resolved,
    aspects,
    activity,
    pendingReview,
    saveSettings,
    submitOwnerMark,
    refresh: () => setRefreshKey((k) => k + 1),
  };
}