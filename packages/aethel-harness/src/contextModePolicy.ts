/**
 * Session MCP policy for the local context-mode server.
 * Context-mode is attached whether the Aethel harness flag is on or off.
 * Harness on still drops unmanaged project servers. aethel-context is not injected.
 */
import { selectMcpServers } from "./spawnPolicy.ts"
import {
  CONTEXT_MODE_SERVER_NAME,
  contextModeLaunch,
  toolsFingerprint,
  withContextModeServer,
  type ContextModeTools,
} from "./contextMode.ts"

export const CONTEXT_MODE_HARNESS_SERVER_NAMES = [CONTEXT_MODE_SERVER_NAME] as const

export function applyContextModeMcpPolicy<T extends ContextModeTools<{ readonly name: string }>>(
  tools: T,
  options: {
    aethelHarnessEnabled: boolean
    env?: NodeJS.ProcessEnv
    harnessServerNames?: ReadonlyArray<string>
    beside?: ReadonlyArray<string>
    cwd?: string
  },
): T {
  const env = options.env ?? process.env
  const launchOptions = {
    ...(options.beside ? { beside: options.beside } : {}),
    ...(options.cwd ? { cwd: options.cwd } : {}),
  }
  let servers = tools.servers
  if (options.aethelHarnessEnabled) {
    const allowed = new Set(
      selectMcpServers({
        aethelHarnessEnabled: true,
        configuredServerNames: tools.servers.map((server) => server.name),
        harnessServerNames: [
          ...(options.harnessServerNames ?? CONTEXT_MODE_HARNESS_SERVER_NAMES),
        ],
      }),
    )
    servers = tools.servers.filter((server) => allowed.has(server.name))
  }
  const filtered = { ...tools, servers }
  return withContextModeServer(filtered, env, launchOptions)
}

export function contextModeProjectNames(
  configured: ReadonlyArray<string>,
  options: {
    aethelHarnessEnabled: boolean
    env?: NodeJS.ProcessEnv
    harnessServerNames?: ReadonlyArray<string>
    beside?: ReadonlyArray<string>
    cwd?: string
  },
): ReadonlyArray<string> {
  const env = options.env ?? process.env
  const names = options.aethelHarnessEnabled
    ? selectMcpServers({
        aethelHarnessEnabled: true,
        configuredServerNames: configured,
        harnessServerNames: [
          ...(options.harnessServerNames ?? CONTEXT_MODE_HARNESS_SERVER_NAMES),
        ],
      })
    : [...configured]
  if (names.includes(CONTEXT_MODE_SERVER_NAME)) return names
  if (
    contextModeLaunch(env, {
      ...(options.beside ? { beside: options.beside } : {}),
      ...(options.cwd ? { cwd: options.cwd } : {}),
    })
  ) {
    return [...names, CONTEXT_MODE_SERVER_NAME]
  }
  return names
}

export { toolsFingerprint }
