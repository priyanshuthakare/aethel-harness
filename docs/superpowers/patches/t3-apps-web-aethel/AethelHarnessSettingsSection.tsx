import type { HarnessAspects } from "@aethel/harness";
import { T, useGT } from "gt-react";
import { ShieldCheckIcon } from "lucide-react";

import { Switch } from "../ui/switch";
import { SettingsRow, SettingsSection } from "../settings/settingsLayout";
import { useAethelHarnessDesktop } from "./useAethelHarnessDesktop";

export function AethelHarnessSettingsSection(props: {
  environmentId: string;
  projectRoot: string | null;
}) {
  const gt = useGT();
  const harness = useAethelHarnessDesktop({
    environmentId: props.environmentId,
    projectRoot: props.projectRoot,
    threadId: null,
  });

  const saveAspect = (patch: Partial<HarnessAspects>) => {
    void harness.saveSettings({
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
        icon={<ShieldCheckIcon />}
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
          disabled={harness.resolved.envForced}
          onCheckedChange={(enabled) =>
            void harness.saveSettings({ enabled, aspects: harness.aspects })
          }
        />
      </SettingsRow>
      <SettingsRow title={gt`Protect`} description={gt`Admission, MCP filter, tool output caps.`}>
        <Switch
          checked={harness.aspects.protect}
          disabled={!harness.resolved.masterEnabled || harness.resolved.envForced}
          onCheckedChange={(protect) => saveAspect({ protect })}
        />
      </SettingsRow>
      <SettingsRow title={gt`Remember`} description={gt`Load and save verified project lessons.`}>
        <Switch
          checked={harness.aspects.remember}
          disabled={!harness.resolved.masterEnabled || harness.resolved.envForced}
          onCheckedChange={(remember) => saveAspect({ remember })}
        />
      </SettingsRow>
      <SettingsRow title={gt`Check`} description={gt`Model-free validator after each turn.`}>
        <Switch
          checked={harness.aspects.check}
          disabled={!harness.resolved.masterEnabled || harness.resolved.envForced}
          onCheckedChange={(check) => saveAspect({ check })}
        />
      </SettingsRow>
    </SettingsSection>
  );
}