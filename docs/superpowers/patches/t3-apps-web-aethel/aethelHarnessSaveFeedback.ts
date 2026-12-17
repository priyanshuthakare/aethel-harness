import type { HarnessAspects } from "@aethel/harness";

import { toastManager } from "../ui/toast";

export type HarnessSaveSettingsResult =
  | { ok: true }
  | { ok: false; reason: "offline" | "denied" | "error" };

type GtFn = (template: TemplateStringsArray, ...values: unknown[]) => string;

export async function saveHarnessSettingsWithFeedback(input: {
  readonly saveSettings: (next: {
    enabled: boolean;
    aspects: HarnessAspects;
  }) => Promise<HarnessSaveSettingsResult>;
  readonly next: { enabled: boolean; aspects: HarnessAspects };
  readonly projectRoot: string | null;
  readonly gt: GtFn;
}): Promise<void> {
  const result = await input.saveSettings(input.next);
  if (result.ok) return;
  if (result.reason === "denied") {
    toastManager.add({
      type: "error",
      title: input.gt`Harness settings were not saved`,
      description: input.gt`This session cannot change harness settings (permission denied). Try reconnecting to the environment, or restart Aethel.`,
    });
    return;
  }
  if (!input.projectRoot?.trim()) {
    toastManager.add({
      type: "error",
      title: input.gt`Harness settings were not saved`,
      description: input.gt`Open a project or checkout first so the harness overlay has a workspace path.`,
    });
    return;
  }
  toastManager.add({
    type: "error",
    title: input.gt`Harness settings were not saved`,
    description: input.gt`The environment did not accept the change. Install the latest Aethel desktop build and try again.`,
  });
}