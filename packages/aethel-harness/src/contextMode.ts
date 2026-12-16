/**
 * Local context-mode launch (mksglu/context-mode).
 * Aethel starts the pinned MCP server. It does not stub tool output itself.
 */
import * as NodeFS from "node:fs"
import * as NodePath from "node:path"

export const CONTEXT_MODE_SERVER_NAME = "context-mode"
export const CONTEXT_MODE_VERSION = "2.2.20"
export const CONTEXT_MODE_SHA256 =
  "27bfd1075c810ed5c6b10586bc84f0ed21f1f40e3f53ae6557550e9e5a7320d3"
export const CONTEXT_MODE_MIN_NODE = "24.15.0"

export type ContextModeServer = {
  readonly name: string
  readonly transport: {
    readonly type: "stdio"
    readonly command: string
    readonly args: ReadonlyArray<string>
    readonly env: ReadonlyArray<{
      readonly name: string
      readonly value: string
      readonly sensitive?: boolean
    }>
  }
}

export type ContextModeTools<TServer extends { readonly name: string } = ContextModeServer> = {
  readonly servers: ReadonlyArray<TServer>
  readonly disabledSkills: ReadonlyArray<string>
  readonly disabledAgentMcpServers?: ReadonlyArray<string>
  readonly fingerprint: string
}

function packageRoot(dir: string): string | undefined {
  const server = NodePath.join(dir, "server.mjs")
  if (!NodeFS.existsSync(server)) return undefined
  const manifest = NodePath.join(dir, "package.json")
  if (NodeFS.existsSync(manifest)) {
    try {
      const parsed = JSON.parse(NodeFS.readFileSync(manifest, "utf8")) as {
        name?: unknown
        version?: unknown
      }
      if (parsed.name === "context-mode" && parsed.version !== CONTEXT_MODE_VERSION) {
        return undefined
      }
    } catch {
      return undefined
    }
  }
  return dir
}

function walkForPackage(start: string): string | undefined {
  let dir = start
  for (let i = 0; i < 8; i++) {
    const direct = packageRoot(dir)
    if (direct) return direct
    const nested = packageRoot(NodePath.join(dir, "context-mode"))
    if (nested) return nested
    const staged = packageRoot(NodePath.join(dir, "third_party", "context-mode", "runtime"))
    if (staged) return staged
    const parent = NodePath.dirname(dir)
    if (parent === dir) break
    dir = parent
  }
  return undefined
}

export function resolveContextModeRoot(
  env: NodeJS.ProcessEnv = process.env,
  options?: { beside?: ReadonlyArray<string>; cwd?: string },
): string | undefined {
  const explicit = (env.CONTEXT_MODE_ROOT ?? "").trim()
  if (explicit) return packageRoot(explicit)

  for (const dir of options?.beside ?? []) {
    const hit = packageRoot(dir) ?? packageRoot(NodePath.join(dir, "context-mode"))
    if (hit) return hit
  }

  const aethelRoot = (env.AETHEL_ROOT ?? "").trim()
  if (aethelRoot) {
    const fromRoot = walkForPackage(aethelRoot)
    if (fromRoot) return fromRoot
  }

  const execDir = NodePath.dirname(process.execPath)
  const besideExec = packageRoot(NodePath.join(execDir, "context-mode"))
  if (besideExec) return besideExec

  const entry = process.argv[1]
  if (entry) {
    const fromEntry = walkForPackage(NodePath.dirname(NodePath.resolve(entry)))
    if (fromEntry) return fromEntry
  }

  const t3Dir = (env.AETHEL_T3_DIR ?? "").trim()
  if (t3Dir) {
    const fromT3 = walkForPackage(t3Dir)
    if (fromT3) return fromT3
  }

  return walkForPackage(options?.cwd ?? process.cwd())
}

function nodeAtLeast(version: string, minimum: string): boolean {
  const parse = (value: string) => value.split(".").map((part) => Number.parseInt(part, 10) || 0)
  const left = parse(version)
  const right = parse(minimum)
  for (let i = 0; i < 3; i++) {
    const a = left[i] ?? 0
    const b = right[i] ?? 0
    if (a > b) return true
    if (a < b) return false
  }
  return true
}

export function resolveContextModeNode(
  env: NodeJS.ProcessEnv = process.env,
  execPath: string = process.execPath,
  nodeVersion: string = process.versions.node,
): string | undefined {
  const explicit = (env.CONTEXT_MODE_NODE ?? "").trim()
  if (explicit) return NodeFS.existsSync(explicit) ? explicit : undefined
  const base = NodePath.basename(execPath).toLowerCase()
  if ((base === "node" || base === "node.exe") && nodeAtLeast(nodeVersion, CONTEXT_MODE_MIN_NODE)) {
    return execPath
  }
  if (nodeAtLeast(nodeVersion, CONTEXT_MODE_MIN_NODE)) return "node"
  return undefined
}

export function contextModeLaunch(
  env: NodeJS.ProcessEnv = process.env,
  options?: { beside?: ReadonlyArray<string>; cwd?: string },
): ContextModeServer | undefined {
  const root = resolveContextModeRoot(env, options)
  const node = resolveContextModeNode(env)
  if (!root || !node) return undefined
  return {
    name: CONTEXT_MODE_SERVER_NAME,
    transport: {
      type: "stdio",
      command: node,
      args: [NodePath.join(root, "server.mjs")],
      env: [],
    },
  }
}

export function toolsFingerprint(tools: {
  servers: ReadonlyArray<{ readonly name: string }>
  disabledSkills: ReadonlyArray<string>
  disabledAgentMcpServers?: ReadonlyArray<string>
}): string {
  const disabledSkills = [...new Set(tools.disabledSkills)].toSorted()
  const disabledAgentMcpServers = [...new Set(tools.disabledAgentMcpServers ?? [])].toSorted()
  if (
    tools.servers.length === 0 &&
    disabledSkills.length === 0 &&
    disabledAgentMcpServers.length === 0
  ) {
    return ""
  }
  return JSON.stringify({
    servers: tools.servers,
    disabledSkills,
    ...(disabledAgentMcpServers.length === 0 ? {} : { disabledAgentMcpServers }),
  })
}

export function withContextModeServer<T extends ContextModeTools<{ readonly name: string }>>(
  tools: T,
  env: NodeJS.ProcessEnv = process.env,
  options?: { beside?: ReadonlyArray<string>; cwd?: string },
): T {
  if (tools.servers.some((server) => server.name === CONTEXT_MODE_SERVER_NAME)) {
    return tools
  }
  const launch = contextModeLaunch(env, options)
  if (!launch) return tools
  const servers = [...tools.servers, launch as unknown as T["servers"][number]].toSorted((left, right) =>
    left.name.localeCompare(right.name),
  )
  return {
    ...tools,
    servers,
    fingerprint: toolsFingerprint({
      servers,
      disabledSkills: tools.disabledSkills,
      ...(tools.disabledAgentMcpServers === undefined
        ? {}
        : { disabledAgentMcpServers: tools.disabledAgentMcpServers }),
    }),
  }
}
