// oxlint-disable effecttsgo/node-builtin-import -- Effect-free MCP launch policy resolved at session prepare.
/**
 * T3 MCP allowlist and launch policy (Approach B′).
 * Providers start mcpSession.tools.servers; filter that list and inject aethel-context.
 */
import * as NodeFS from "node:fs";
import * as NodePath from "node:path";
import * as NodeURL from "node:url";
import { selectMcpServers, type McpPolicyInput } from "@aethel/harness";
import * as AethelHarnessSettings from "./AethelHarnessSettings.ts";

export { selectMcpServers, type McpPolicyInput };

/** Default harness-owned MCP server names allowed when AETHEL_HARNESS is on. */
export const HARNESS_MCP_SERVER_NAMES = ["aethel-context"] as const;

export const AETHEL_CONTEXT_MCP_SCRIPT = "aethel_context_mcp_server.mjs";

type McpVariable = {
  readonly name: string;
  readonly value: string;
  readonly sensitive?: boolean;
};

export type HarnessMcpServer = {
  readonly name: string;
  readonly transport:
    | {
        readonly type: "stdio";
        readonly command: string;
        readonly args: ReadonlyArray<string>;
        readonly env: ReadonlyArray<McpVariable>;
      }
    | {
        readonly type: "http";
        readonly url: string;
        readonly headers?: ReadonlyArray<McpVariable>;
      }
    | { readonly type: string };
};

export type HarnessMcpTools = {
  readonly servers: ReadonlyArray<HarnessMcpServer>;
  readonly disabledSkills: ReadonlyArray<string>;
  readonly disabledAgentMcpServers?: ReadonlyArray<string>;
  readonly fingerprint: string;
};

/**
 * Filter configured project MCP server names through the harness policy.
 * When harness is off, returns `configured` unchanged.
 */
export function filterProjectMcpServers(
  configured: ReadonlyArray<string>,
  options?: {
    aethelHarnessEnabled?: boolean;
    harnessServerNames?: ReadonlyArray<string>;
  },
): ReadonlyArray<string> {
  return selectMcpServers({
    aethelHarnessEnabled: options?.aethelHarnessEnabled ?? AethelHarnessSettings.isEnabled(),
    configuredServerNames: configured,
    harnessServerNames: options?.harnessServerNames ?? [...HARNESS_MCP_SERVER_NAMES],
  });
}

function harnessOn(options?: { aethelHarnessEnabled?: boolean }): boolean {
  return options?.aethelHarnessEnabled ?? AethelHarnessSettings.isEnabled();
}

function scriptAt(root: string): string | undefined {
  const path = NodePath.join(root, "scripts", AETHEL_CONTEXT_MCP_SCRIPT);
  return NodeFS.existsSync(path) ? path : undefined;
}

function walkForScript(start: string): string | undefined {
  let dir = start;
  for (let i = 0; i < 10; i++) {
    const hit = scriptAt(dir);
    if (hit) return hit;
    const parent = NodePath.dirname(dir);
    if (parent === dir) break;
    dir = parent;
  }
  return undefined;
}

/** Resolve the stdio MCP script. Fail closed when none of the roots contain it. */
export function resolveAethelContextMcpScript(
  env: NodeJS.ProcessEnv = process.env,
): string | undefined {
  const explicit = (env.AETHEL_CONTEXT_MCP_SERVER ?? "").trim();
  if (explicit) return NodeFS.existsSync(explicit) ? explicit : undefined;

  const aethelRoot = (env.AETHEL_ROOT ?? "").trim();
  if (aethelRoot) {
    const fromRoot = scriptAt(aethelRoot);
    if (fromRoot) return fromRoot;
  }

  const fromCwd = walkForScript(process.cwd());
  if (fromCwd) return fromCwd;

  try {
    const adapterDir = NodePath.dirname(NodeURL.fileURLToPath(import.meta.url));
    const t3Root = NodePath.join(adapterDir, "../../../..");
    const harnessLink = NodePath.join(t3Root, "packages", "aethel-harness");
    if (NodeFS.existsSync(harnessLink)) {
      const harnessReal = NodeFS.realpathSync(harnessLink);
      const fromPackage = walkForScript(NodePath.dirname(NodePath.dirname(harnessReal)));
      if (fromPackage) return fromPackage;
    }
    const fromAdapter = walkForScript(adapterDir);
    if (fromAdapter) return fromAdapter;
  } catch {
    // Missing adapter URL or unreadable link: treat as unresolved.
  }
  return undefined;
}

function defaultAethelContextServer(
  env: NodeJS.ProcessEnv = process.env,
): HarnessMcpServer | undefined {
  const script = resolveAethelContextMcpScript(env);
  if (!script) return undefined;
  const db = (env.AETHEL_CONTEXT_DB ?? "").trim();
  return {
    name: "aethel-context",
    transport: {
      type: "stdio",
      command: process.execPath,
      args: ["--experimental-strip-types", "--experimental-sqlite", script],
      env: db ? [{ name: "AETHEL_CONTEXT_DB", value: db, sensitive: false }] : [],
    },
  };
}

function toolsFingerprint(tools: {
  servers: ReadonlyArray<HarnessMcpServer>;
  disabledSkills: ReadonlyArray<string>;
  disabledAgentMcpServers?: ReadonlyArray<string>;
}): string {
  const disabledSkills = [...new Set(tools.disabledSkills)].toSorted();
  const disabledAgentMcpServers = [...new Set(tools.disabledAgentMcpServers ?? [])].toSorted();
  if (
    tools.servers.length === 0 &&
    disabledSkills.length === 0 &&
    disabledAgentMcpServers.length === 0
  ) {
    return "";
  }
  return JSON.stringify({
    servers: tools.servers,
    disabledSkills,
    ...(disabledAgentMcpServers.length === 0 ? {} : { disabledAgentMcpServers }),
  });
}

/** Names for mcpProject.servers, plus aethel-context when harness can inject it. */
export function projectMcpServerNamesForSession(
  configured: ReadonlyArray<string>,
  options?: {
    aethelHarnessEnabled?: boolean;
    harnessServerNames?: ReadonlyArray<string>;
    env?: NodeJS.ProcessEnv;
  },
): ReadonlyArray<string> {
  const filtered = filterProjectMcpServers(configured, options);
  if (!harnessOn(options)) return filtered;
  if (filtered.includes("aethel-context")) return filtered;
  if (resolveAethelContextMcpScript(options?.env ?? process.env)) {
    return [...filtered, "aethel-context"];
  }
  return filtered;
}

/** Harness off: identity. Harness on: allowlist launch servers and inject aethel-context. */
export function applyHarnessMcpPolicy<T extends HarnessMcpTools>(
  tools: T,
  options?: {
    aethelHarnessEnabled?: boolean;
    harnessServerNames?: ReadonlyArray<string>;
    env?: NodeJS.ProcessEnv;
  },
): T {
  if (!harnessOn(options)) return tools;
  const env = options?.env ?? process.env;
  const allowed = new Set(
    filterProjectMcpServers(
      tools.servers.map((server) => server.name),
      options,
    ),
  );
  let servers = tools.servers.filter((server) => allowed.has(server.name));
  if (!servers.some((server) => server.name === "aethel-context")) {
    const injected = defaultAethelContextServer(env);
    if (injected) {
      servers = [...servers, injected].toSorted((left, right) =>
        left.name.localeCompare(right.name),
      );
    }
  }
  const next = {
    ...tools,
    servers,
    fingerprint: toolsFingerprint({
      servers,
      disabledSkills: tools.disabledSkills,
      ...(tools.disabledAgentMcpServers === undefined
        ? {}
        : { disabledAgentMcpServers: tools.disabledAgentMcpServers }),
    }),
  };
  return next;
}
