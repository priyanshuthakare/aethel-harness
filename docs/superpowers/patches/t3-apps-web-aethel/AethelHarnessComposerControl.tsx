import { harnessActivityChipLabel, harnessActivityTooltipLines } from "@aethel/harness/harnessActivity";
import type { HarnessAspects, HarnessThreadActivity, ResolvedHarnessSettings } from "@aethel/harness";
import { useGT } from "gt-react";
import { ShieldCheckIcon } from "lucide-react";
import { type ReactNode } from "react";

import { cn } from "~/lib/utils";
import { ComposerControl, ComposerControlIcon } from "../chat/ComposerControl";
import { Menu, MenuPopup, MenuTrigger } from "../ui/menu";
import { Switch } from "../ui/switch";
import { Tooltip, TooltipPopup, TooltipTrigger } from "../ui/tooltip";
import { useComposerMenuProps } from "../chat/composerEventScope";

function AspectRow(props: {
  label: string;
  checked: boolean;
  disabled: boolean;
  onCheckedChange: (v: boolean) => void;
}) {
  return (
    <label className="flex cursor-pointer items-center justify-between gap-3 px-2 py-1.5 text-sm">
      <span>{props.label}</span>
      <Switch
        checked={props.checked}
        disabled={props.disabled}
        onCheckedChange={props.onCheckedChange}
      />
    </label>
  );
}

export function AethelHarnessComposerControl(props: {
  connected: boolean;
  size?: "sm" | "xs";
  resolved: ResolvedHarnessSettings;
  aspects: HarnessAspects;
  activity: HarnessThreadActivity;
  onSave: (next: { enabled: boolean; aspects: HarnessAspects }) => void;
}) {
  const gt = useGT();
  const size = props.size ?? "sm";
  const composerMenuProps = useComposerMenuProps();
  const label = harnessActivityChipLabel(props.activity.phase, {
    lessonCount: props.activity.lessonCount ?? 0,
  });
  const tooltipLines = harnessActivityTooltipLines({
    masterEnabled: props.resolved.masterEnabled,
    envForced: props.resolved.envForced,
    aspects: props.resolved.aspects,
    activity: props.activity,
  });
  const pulsing =
    props.resolved.masterEnabled &&
    (props.activity.phase === "validate" ||
      props.activity.phase === "gate" ||
      props.activity.phase === "lessons");

  const menuBody: ReactNode = (
    <div className="flex w-56 flex-col gap-1 p-1">
      <AspectRow
        label={gt`Harness`}
        checked={props.resolved.masterEnabled}
        disabled={!props.connected || props.resolved.envForced}
        onCheckedChange={(enabled) =>
          props.onSave({ enabled, aspects: props.aspects })
        }
      />
      <div className="my-0.5 border-t border-border/60" />
      <p className="px-2 pb-0.5 text-xs text-muted-foreground">{gt`Aspects`}</p>
      <AspectRow
        label={gt`Protect`}
        checked={props.aspects.protect}
        disabled={!props.connected || !props.resolved.masterEnabled || props.resolved.envForced}
        onCheckedChange={(protect) =>
          props.onSave({
            enabled: props.resolved.masterEnabled,
            aspects: { ...props.aspects, protect },
          })
        }
      />
      <AspectRow
        label={gt`Remember`}
        checked={props.aspects.remember}
        disabled={!props.connected || !props.resolved.masterEnabled || props.resolved.envForced}
        onCheckedChange={(remember) =>
          props.onSave({
            enabled: props.resolved.masterEnabled,
            aspects: { ...props.aspects, remember },
          })
        }
      />
      <AspectRow
        label={gt`Check`}
        checked={props.aspects.check}
        disabled={!props.connected || !props.resolved.masterEnabled || props.resolved.envForced}
        onCheckedChange={(check) =>
          props.onSave({
            enabled: props.resolved.masterEnabled,
            aspects: { ...props.aspects, check },
          })
        }
      />
    </div>
  );

  if (!props.resolved.masterEnabled && !props.resolved.envForced) {
    return (
      <Menu>
        <Tooltip>
          <TooltipTrigger
            render={
              <MenuTrigger
                render={
                  <ComposerControl
                    size={size}
                    className="text-muted-foreground"
                    aria-label={props.connected ? gt`Harness off` : gt`Harness unavailable`}
                  />
                }
              />
            }
          >
            <ComposerControlIcon icon={ShieldCheckIcon} size={size} />
            <span data-composer-control-label className="sr-only">
              {gt`Harness`}
            </span>
          </TooltipTrigger>
          <TooltipPopup side="top" className="max-w-xs text-xs">
            <ul className="list-disc space-y-1 ps-4">
              {tooltipLines.map((line) => (
                <li key={line}>{line}</li>
              ))}
            </ul>
          </TooltipPopup>
        </Tooltip>
        <MenuPopup align="start" {...composerMenuProps}>
          {menuBody}
        </MenuPopup>
      </Menu>
    );
  }

  return (
    <Menu>
      <Tooltip>
        <TooltipTrigger
          render={
            <MenuTrigger
              render={
                <ComposerControl
                  size={size}
                  className={cn(pulsing && "animate-pulse")}
                  aria-label={label}
                />
              }
            />
          }
        >
          <ComposerControlIcon icon={ShieldCheckIcon} size={size} />
          <span data-composer-control-label>{label}</span>
        </TooltipTrigger>
        <TooltipPopup side="top" className="max-w-xs text-xs">
          <ul className="list-disc space-y-1 ps-4">
            {tooltipLines.map((line) => (
              <li key={line}>{line}</li>
            ))}
          </ul>
        </TooltipPopup>
      </Tooltip>
      <MenuPopup align="start" {...composerMenuProps}>
        {menuBody}
      </MenuPopup>
    </Menu>
  );
}