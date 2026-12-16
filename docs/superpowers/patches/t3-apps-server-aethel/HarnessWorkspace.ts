// oxlint-disable effecttsgo/node-builtin-import -- Effect-free path helpers for harness hooks.
import { expandHomePath } from "@t3tools/provider-core/server/pathExpansion";

export function normalizeHarnessProjectRoot(candidate: string | null | undefined): string {
  const trimmed = candidate?.trim();
  if (trimmed) {
    return expandHomePath(trimmed);
  }
  return process.cwd();
}