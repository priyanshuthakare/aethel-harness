/**
 * Paths / substrings that must never appear in acting sandbox mounts.
 * Fixture source of truth: tests/fixtures/aethel_on_t3/eval_fence_paths.json
 */
export const FORBIDDEN_SUBSTRINGS = [
  "benchmarks/personal/private",
  "admissions.sqlite",
  ".aethel/security",
  "host-auth",
] as const

export type EvalFenceHit = {
  path: string
  substring: string
}

/** Return every forbidden substring that appears in `path` (case-sensitive). */
export function findForbiddenSubstrings(path: string): EvalFenceHit[] {
  const hits: EvalFenceHit[] = []
  for (const substring of FORBIDDEN_SUBSTRINGS) {
    if (path.includes(substring)) {
      hits.push({ path, substring })
    }
  }
  return hits
}

/** True when `path` contains any forbidden eval-fence substring. */
export function isForbiddenMountPath(path: string): boolean {
  return findForbiddenSubstrings(path).length > 0
}

/**
 * Throw if any candidate mount path crosses the eval fence.
 * Call before staging worker mounts when AETHEL_HARNESS is on.
 */
export function assertMountPathsAllowed(paths: ReadonlyArray<string>): void {
  const hits: EvalFenceHit[] = []
  for (const path of paths) {
    hits.push(...findForbiddenSubstrings(path))
  }
  if (hits.length > 0) {
    const detail = hits
      .map((h) => `${h.path} (matched ${h.substring})`)
      .join("; ")
    throw new Error(`eval fence blocked mount path(s): ${detail}`)
  }
}
