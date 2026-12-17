import type { EnvironmentId } from "@t3tools/contracts";
import type { HarnessAspects } from "@aethel/harness";
import { T, useGT } from "gt-react";

import { Switch } from "../ui/switch";
import { SettingsRow, SettingsSection } from "../settings/settingsLayout";
import { useSettingsScope } from "../settings/SettingsScopeContext";
import { saveHarnessSettingsWithFeedback } from "./aethelHarnessSaveFeedback";
import { useAethelHarnessDesktop } from "./useAethelHarnessDesktop";
import { resolveHarnessProjectRoot } from "./harnessProjectRoot";

export function AethelHarnessSettingsSection(props: {
  environmentId: EnvironmentId;
  projectRoot?: string | null;
}) {
  const gt = useGT();
  const { scope } = useSettingsScope();
  const projectRoot =
    props.projectRoot ??
    resolveHarnessProjectRoot(props.environmentId, scope);
  const harness = useAethelHarnessDesktop({
    environmentId: props.environmentId,
    projectRoot,
    threadId: null,
  });

  if (!projectRoot) {
    return <p className="text-sm text-muted-foreground">
      <T>Choose a project or checkout to manage its harness.</T>
    </p>;
  }

  const saveWithFeedback = async (next: { enabled: boolean; aspects: HarnessAspects }) => {
    await saveHarnessSettingsWithFeedback({
      saveSettings: harness.saveSettings,
      next,
      projectRoot,
      gt,
    });
  };

  const saveAspect = (patch: Partial<HarnessAspects>) => {
    void saveWithFeedback({
      enabled: harness.resolved.masterEnabled,
      aspects: { ...harness.aspects, ...patch },
    });
  };

  return (
    <SettingsSection
      id="aethel-harness"
      title={gt`Harness`}
      description={gt`Turn on admission, lesson memory, and post-turn checks for this project.`}
    >
      <SettingsRow
        title={gt`Harness enabled`}
        description={
          harness.resolved.envForced ? (
            <T>Forced on by AETHEL_HARNESS on the server.</T>
          ) : (
            <T>Uses Protect, Remember, and Check for each agent turn.</T>
          )
        }
      >
        <Switch
          checked={harness.resolved.masterEnabled}
          disabled={!harness.connected || harness.resolved.envForced}
          onCheckedChange={(enabled) =>
            void saveWithFeedback({ enabled, aspects: harness.aspects })
          }
        />
      </SettingsRow>
      <SettingsRow title={gt`Protect`} description={gt`Admission, MCP filter, tool output caps.`}>
        <Switch
          checked={harness.aspects.protect}
          disabled={!harness.connected || !harness.resolved.masterEnabled || harness.resolved.envForced}
          onCheckedChange={(protect) => saveAspect({ protect })}
        />
      </SettingsRow>
      <SettingsRow title={gt`Remember`} description={gt`Load and save verified project lessons.`}>
        <Switch
          checked={harness.aspects.remember}
          disabled={!harness.connected || !harness.resolved.masterEnabled || harness.resolved.envForced}
          onCheckedChange={(remember) => saveAspect({ remember })}
        />
      </SettingsRow>
      <SettingsRow title={gt`Check`} description={gt`Model-free validator after each turn.`}>
        <Switch
          checked={harness.aspects.check}
          disabled={!harness.connected || !harness.resolved.masterEnabled || harness.resolved.envForced}
          onCheckedChange={(check) => saveAspect({ check })}
        />
      </SettingsRow>
    </SettingsSection>
  );
}