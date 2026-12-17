/**
 * T3 eval fence wrapper (Approach B′).
 * Fail closed on forbidden mount/cwd paths when harness is enabled.
 */
export {
  FORBIDDEN_SUBSTRINGS,
  assertMountPathsAllowed,
  findForbiddenSubstrings,
  isForbiddenMountPath,
  type EvalFenceHit,
} from "@aethel/harness";
import { assertMountPathsAllowed } from "@aethel/harness";
import * as AethelHarnessSettings from "./AethelHarnessSettings.ts";

/** No-op when harness is off; otherwise fail closed on forbidden mount paths. */
export function assertMountPathsAllowedIfEnabled(
  paths: ReadonlyArray<string>,
  options?: { aethelHarnessEnabled?: boolean },
): void {
  const enabled = options?.aethelHarnessEnabled ?? paths.some((projectRoot) =>
    AethelHarnessSettings.isEnabled({ projectRoot }),
  );
  if (!enabled) {
    return;
  }
  assertMountPathsAllowed(paths.map((path) =>
    path.replaceAll("\\", "/").toLowerCase(),
  ));
}
