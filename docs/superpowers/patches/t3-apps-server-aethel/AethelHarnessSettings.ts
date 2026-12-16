// oxlint-disable effecttsgo/node-builtin-import -- Effect-free overlay reader used before Effect layers.
/**
 * T3 aethelHarness.enabled reader (Approach B′).
 * Overlay JSON plus env AETHEL_HARNESS=1|true|yes.
 */
import * as NodeFS from "node:fs";
import * as NodePath from "node:path";
import { AETHEL_HARNESS_SETTING_KEY, resolveAethelHarnessEnabled } from "@aethel/harness";

export { AETHEL_HARNESS_SETTING_KEY, resolveAethelHarnessEnabled };

export type AethelHarnessOverlay = {
  enabled: boolean;
};

function overlayPath(baseDir?: string): string {
  const root =
    baseDir?.trim() ||
    process.env.AETHEL_HARNESS_SETTINGS_PATH?.trim() ||
    NodePath.join(process.cwd(), ".aethel", "t3-harness-settings.json");
  return root.endsWith(".json") ? root : NodePath.join(root, "t3-harness-settings.json");
}

export function readOverlay(baseDir?: string): AethelHarnessOverlay {
  const path = overlayPath(baseDir);
  try {
    if (!NodeFS.existsSync(path)) {
      return { enabled: false };
    }
    const raw = JSON.parse(NodeFS.readFileSync(path, "utf8")) as {
      enabled?: unknown;
    };
    return { enabled: raw.enabled === true };
  } catch {
    return { enabled: false };
  }
}

export function writeOverlay(overlay: AethelHarnessOverlay, baseDir?: string): void {
  const path = overlayPath(baseDir);
  NodeFS.mkdirSync(NodePath.dirname(path), { recursive: true });
  NodeFS.writeFileSync(
    path,
    `${JSON.stringify({ enabled: overlay.enabled === true }, null, 2)}\n`,
    "utf8",
  );
}

/** Resolved enabled flag for EffectWorker / ProviderSessionManager. */
export function isEnabled(options?: { env?: NodeJS.ProcessEnv; baseDir?: string }): boolean {
  const overlay = readOverlay(options?.baseDir);
  return resolveAethelHarnessEnabled({
    env: options?.env ?? process.env,
    settingEnabled: overlay.enabled,
  });
}
