export type McpPolicyInput = {
  aethelHarnessEnabled: boolean
  configuredServerNames: ReadonlyArray<string>
  harnessServerNames: ReadonlyArray<string>
}

/**
 * When harness is enabled, only servers in harnessServerNames may be attached
 * (intersection; fail closed to []). When disabled, return configured names.
 */
export function selectMcpServers(input: McpPolicyInput): ReadonlyArray<string> {
  if (!input.aethelHarnessEnabled) {
    return [...input.configuredServerNames]
  }
  const allow = new Set(input.harnessServerNames)
  return input.configuredServerNames.filter((name) => allow.has(name))
}
