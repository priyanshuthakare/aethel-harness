// oxlint-disable effecttsgo/node-builtin-import -- Effect-free path helpers for harness hooks.
import * as NodeFS from "node:fs";
import * as NodeOS from "node:os";
import * as NodePath from "node:path";

import { expandHomePath } from "@t3tools/provider-core/server/pathExpansion";

/** Map `C:\repo` → `/mnt/c/repo` when the T3 server runs in WSL/Linux. */
export function windowsPathToWslIfNeeded(value: string): string {
  const normalized = value.trim().replace(/\\/g, "/");
  const match = /^([A-Za-z]):\/(.*)$/.exec(normalized);
  if (match?.[1] && process.platform === "linux") {
    return `/mnt/${match[1].toLowerCase()}/${match[2]}`;
  }
  return value.trim();
}

export function normalizeHarnessProjectRoot(candidate: string | null | undefined): string {
  const trimmed = candidate?.trim();
  if (!trimmed) {
    return process.cwd();
  }
  const home = NodeOS.homedir();
  let path = expandHomePath(windowsPathToWslIfNeeded(trimmed), home);
  path = NodePath.normalize(path);
  try {
    if (NodeFS.existsSync(path)) {
      path = NodeFS.realpathSync.native(path);
    }
  } catch {
    // best-effort canonicalization
  }
  return path;
}