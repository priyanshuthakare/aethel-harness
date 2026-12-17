// oxlint-disable effecttsgo/node-builtin-import -- Effect-free overlay reader used before Effect layers.
/**
 * T3 aethelHarness.enabled reader (Approach B′).
 * Overlay JSON plus env AETHEL_HARNESS=1|true|yes. Supports aspect toggles.
 */
import * as NodeFS from "node:fs";
import * as NodePath from "node:path";
import {
  AETHEL_HARNESS_SETTING_KEY,
  aspectEnabled,
  parseHarnessSettingsOverlay,
  resolveHarnessSettings,
  type HarnessSettingsOverlay,
  type ResolvedHarnessSettings,
} from "@aethel/harness";

export {
  AETHEL_HARNESS_SETTING_KEY,
  resolveHarnessSettings,
  type HarnessSettingsOverlay,
  type ResolvedHarnessSettings,
};

const SETTINGS_FILE = "t3-harness-settings.json";

function overlayPath(projectRoot?: string): string {
  // A project is always a directory, even if its name ends in ".json".
  const root = projectRoot?.trim();
  if (root) return NodePath.join(root, ".aethel", SETTINGS_FILE);
  return process.env.AETHEL_HARNESS_SETTINGS_PATH?.trim() ||
    NodePath.join(process.cwd(), ".aethel", SETTINGS_FILE);
}

export function readOverlay(projectRoot?: string): HarnessSettingsOverlay {
  const path = overlayPath(projectRoot);
  try {
    if (!NodeFS.existsSync(path)) {
      return { enabled: false };
    }
    const raw = JSON.parse(NodeFS.readFileSync(path, "utf8")) as unknown;
    return parseHarnessSettingsOverlay(raw);
  } catch {
    return { enabled: false };
  }
}

export function writeOverlay(overlay: HarnessSettingsOverlay, projectRoot?: string): void {
  const path = overlayPath(projectRoot);
  const parsed = parseHarnessSettingsOverlay(overlay);
  NodeFS.mkdirSync(NodePath.dirname(path), { recursive: true });
  NodeFS.writeFileSync(
    path,
    `${JSON.stringify({ enabled: parsed.enabled === true, aspects: parsed.aspects }, null, 2)}\n`,
    "utf8",
  );
}

export function isEnabled(options?: { env?: NodeJS.ProcessEnv; projectRoot?: string }): boolean {
  const overlay = readOverlay(options?.projectRoot);
  return resolveHarnessSettings({
    env: options?.env ?? process.env,
    settingEnabled: overlay.enabled,
    aspects: overlay.aspects ?? null,
  }).masterEnabled;
}

export function resolveForProject(projectRoot?: string): ResolvedHarnessSettings {
  const overlay = readOverlay(projectRoot);
  return resolveHarnessSettings({
    env: process.env,
    settingEnabled: overlay.enabled,
    aspects: overlay.aspects ?? null,
  });
}

/** Admission / MCP protect floor runs only when master and Protect aspect are on. */
export function isProtectAdmissionEnabled(projectRoot?: string): boolean {
  const resolved = resolveForProject(projectRoot);
  return resolved.masterEnabled && aspectEnabled(resolved.aspects, "protect");
}