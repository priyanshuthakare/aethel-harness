/**
 * T3-side MCP allowlist wrapper (Approach B).
 * Installed into `apps/server/src/aethel/McpPolicy.ts` via setup_t3_harness.sh.
 */
import { selectMcpServers, type McpPolicyInput } from "@aethel/harness"
import * as AethelHarnessSettings from "./AethelHarnessSettings.ts"

export { selectMcpServers, type McpPolicyInput }

/** Default harness-owned MCP server names allowed when AETHEL_HARNESS is on. */
export const HARNESS_MCP_SERVER_NAMES = ["aethel-context"] as const

/**
 * Filter configured project MCP server names through the harness policy.
 * When harness is off, returns `configured` unchanged.
 */
export function filterProjectMcpServers(
  configured: ReadonlyArray<string>,
  options?: {
    aethelHarnessEnabled?: boolean
    harnessServerNames?: ReadonlyArray<string>
  },
): ReadonlyArray<string> {
  return selectMcpServers({
    aethelHarnessEnabled:
      options?.aethelHarnessEnabled ?? AethelHarnessSettings.isEnabled(),
    configuredServerNames: configured,
    harnessServerNames: options?.harnessServerNames ?? [...HARNESS_MCP_SERVER_NAMES],
  })
}
