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

/** Match server HarnessEffectWorkerBridge: worktree cwd wins over project workspace root. */
export function resolveHarnessOverlayProjectRoot(input: {
  readonly projectWorkspaceRoot: string | null | undefined;
  readonly threadWorktreePath: string | null | undefined;
}): string | null {
  const worktree = input.threadWorktreePath?.trim();
  if (worktree) return worktree;
  const project = input.projectWorkspaceRoot?.trim();
  return project ? project : null;
}