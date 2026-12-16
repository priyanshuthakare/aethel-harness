import type { HarnessThreadActivity } from "@aethel/harness";
import { msg } from "gt-react";
import { ShieldCheckIcon } from "lucide-react";

import type { MessageResolver } from "~/i18n/messages";
import { Button } from "../ui/button";
import type { ComposerBannerStackItem } from "../chat/ComposerBannerStack";

export function harnessReviewBannerItem(input: {
  activity: HarnessThreadActivity;
  validatorOutcome: string | undefined;
  onSuccessful: () => void;
  onNotSuccessful: () => void;
  resolve?: MessageResolver;
}): ComposerBannerStackItem | null {
  if (input.activity.phase !== "review") return null;
  const outcome = input.validatorOutcome ?? input.activity.validatorOutcome ?? "unmeasured";
  const title =
    outcome === "pass"
      ? msg`Harness checked this turn — tests passed. Was it successful?`
      : outcome === "fail"
        ? msg`Harness check failed. Mark the turn anyway?`
        : msg`Harness could not measure this turn. Mark success for your records?`;
  const variant = outcome === "pass" ? "success" : outcome === "fail" ? "warning" : "info";
  return {
    id: "aethel-harness-review",
    variant,
    group: "attention",
    icon: <ShieldCheckIcon />,
    title: input.resolve ? input.resolve(title) : title,
    actions: (
      <>
        <Button size="xs" variant="secondary" onClick={input.onSuccessful}>
          {input.resolve ? input.resolve(msg`Successful`) : "Successful"}
        </Button>
        <Button size="xs" variant="ghost" onClick={input.onNotSuccessful}>
          {input.resolve ? input.resolve(msg`Not successful`) : "Not successful"}
        </Button>
      </>
    ),
  };
}

export function harnessValidateNowLine(activity: HarnessThreadActivity): string | null {
  if (activity.phase === "validate") return "Harness · running project check…";
  if (activity.phase === "gate") return "Harness · gating turn…";
  return null;
}