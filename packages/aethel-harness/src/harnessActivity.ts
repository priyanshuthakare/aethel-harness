import type { ValidatorOutcome } from "./turnValidator.ts"
import type { HarnessAspects } from "./harnessAspects.ts"

export const HARNESS_ACTIVITY_PHASES = [
  "idle",
  "gate",
  "lessons",
  "work",
  "validate",
  "review",
] as const

export type HarnessActivityPhase = (typeof HARNESS_ACTIVITY_PHASES)[number]

export type HarnessThreadActivity = {
  readonly phase: HarnessActivityPhase
  readonly runId?: string | null
  readonly lessonCount?: number
  readonly validatorOutcome?: ValidatorOutcome | null
  readonly detailLines?: ReadonlyArray<string>
  readonly updatedAt: string
}

export function initialHarnessActivity(): HarnessThreadActivity {
  return { phase: "idle", updatedAt: new Date(0).toISOString() }
}

export function harnessActivityChipLabel(
  phase: HarnessActivityPhase,
  options?: { lessonCount?: number },
): string {
  switch (phase) {
    case "gate":
      return "Harness · gating"
    case "lessons":
      return options?.lessonCount
        ? `Harness · ${options.lessonCount} lessons`
        : "Harness · lessons"
    case "work":
      return "Harness · active"
    case "validate":
      return "Harness · checking"
    case "review":
      return "Harness · review"
    case "idle":
    default:
      return "Harness"
  }
}

export function harnessActivityTooltipLines(args: {
  masterEnabled: boolean
  envForced: boolean
  aspects: HarnessAspects
  activity: HarnessThreadActivity
}): string[] {
  const lines: string[] = []
  if (args.envForced) {
    lines.push("Harness forced on by AETHEL_HARNESS environment variable.")
  }
  lines.push(
    `Protect ${args.aspects.protect ? "on" : "off"} · Remember ${args.aspects.remember ? "on" : "off"} · Check ${args.aspects.check ? "on" : "off"}`,
  )
  if (!args.masterEnabled) {
    lines.push("Harness is off for this project.")
    return lines
  }
  switch (args.activity.phase) {
    case "gate":
      lines.push("Checking admission before the provider run starts.")
      break
    case "lessons":
      lines.push(
        args.activity.lessonCount
          ? `Loaded ${args.activity.lessonCount} verified lesson reference(s) for this task.`
          : "No lessons loaded (greeting or Remember off).",
      )
      break
    case "work":
      lines.push("Provider run in progress under harness policies.")
      break
    case "validate":
      lines.push("Running model-free project check after the turn.")
      break
    case "review":
      lines.push(
        args.activity.validatorOutcome
          ? `Check result: ${args.activity.validatorOutcome}. Mark whether the turn succeeded.`
          : "Waiting for your success mark.",
      )
      break
    case "idle":
      lines.push("Harness idle — next turn will run retrieve, work, and check when enabled.")
      break
  }
  for (const extra of args.activity.detailLines ?? []) {
    lines.push(extra)
  }
  return lines
}