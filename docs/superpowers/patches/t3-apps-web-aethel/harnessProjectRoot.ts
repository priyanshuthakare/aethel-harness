import type { useSettingsScope } from "../settings/SettingsScopeContext";

type SettingsScope = ReturnType<typeof useSettingsScope>["scope"];

/** Pick the workspace path harness settings should read/write for this Tools scope. */
export function resolveHarnessProjectRoot(
  environmentId: string,
  scope: SettingsScope,
): string | null {
  const forEnvironment =
    scope.members.find((member) => member.environmentId === environmentId) ?? scope.members[0];
  const root = forEnvironment?.workspaceRoot?.trim();
  return root ? root : null;
}