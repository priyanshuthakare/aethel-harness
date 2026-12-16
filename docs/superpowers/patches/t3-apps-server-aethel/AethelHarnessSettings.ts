/**
 * T3-side aethelHarness.enabled reader (Approach B).
 * Installed into `apps/server/src/aethel/AethelHarnessSettings.ts` via setup.
 *
 * Persistence: Aethel-owned overlay JSON (not T3 contracts Schema yet).
 * Env AETHEL_HARNESS=1|true|yes always forces enabled.
 */
import { readFileSync, mkdirSync, writeFileSync, existsSync } from "node:fs"
import { dirname, join } from "node:path"
import {
  AETHEL_HARNESS_SETTING_KEY,
  resolveAethelHarnessEnabled,
} from "@aethel/harness"

export { AETHEL_HARNESS_SETTING_KEY, resolveAethelHarnessEnabled }

export type AethelHarnessOverlay = {
  enabled: boolean
}

function overlayPath(baseDir?: string): string {
  const root =
    baseDir?.trim() ||
    process.env.AETHEL_HARNESS_SETTINGS_PATH?.trim() ||
    join(process.cwd(), ".aethel", "t3-harness-settings.json")
  return root.endsWith(".json") ? root : join(root, "t3-harness-settings.json")
}

export function readOverlay(baseDir?: string): AethelHarnessOverlay {
  const path = overlayPath(baseDir)
  try {
    if (!existsSync(path)) {
      return { enabled: false }
    }
    const raw = JSON.parse(readFileSync(path, "utf8")) as {
      enabled?: unknown
    }
    return { enabled: raw.enabled === true }
  } catch {
    return { enabled: false }
  }
}

export function writeOverlay(
  overlay: AethelHarnessOverlay,
  baseDir?: string,
): void {
  const path = overlayPath(baseDir)
  mkdirSync(dirname(path), { recursive: true })
  writeFileSync(
    path,
    `${JSON.stringify({ enabled: overlay.enabled === true }, null, 2)}\n`,
    "utf8",
  )
}

/** Resolved enabled flag for EffectWorker / ProviderSessionManager. */
export function isEnabled(options?: {
  env?: NodeJS.ProcessEnv
  baseDir?: string
}): boolean {
  const overlay = readOverlay(options?.baseDir)
  return resolveAethelHarnessEnabled({
    env: options?.env ?? process.env,
    settingEnabled: overlay.enabled,
  })
}
