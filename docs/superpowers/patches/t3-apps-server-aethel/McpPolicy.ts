// oxlint-disable effecttsgo/node-builtin-import -- Effect-free MCP launch policy resolved at session prepare.
/**
 * T3 MCP policy.
 * Every session gets the local context-mode server when the pinned package resolves.
 * Harness on still allowlists launch servers. aethel-context is not injected.
 */
import {
  applyContextModeMcpPolicy,
  contextModeProjectNames,
  selectMcpServers,
  type McpPolicyInput,
} from "@aethel/harness";
import * as AethelHarnessSettings from "./AethelHarnessSettings.ts";
import { ensureContextModeSetup } from "./ContextModeSetup.ts";

export { selectMcpServers, type McpPolicyInput };

export const HARNESS_MCP_SERVER_NAMES = ["context-mode"] as const;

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

function harnessOn(options?: { aethelHarnessEnabled?: boolean }): boolean {
  return options?.aethelHarnessEnabled ?? AethelHarnessSettings.isEnabled();
}

/** Filter configured project MCP server names through the harness policy. */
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

/** Names for mcpProject.servers, plus context-mode when the pinned package resolves. */
export function projectMcpServerNamesForSession(
  configured: ReadonlyArray<string>,
  options?: {
    aethelHarnessEnabled?: boolean;
    harnessServerNames?: ReadonlyArray<string>;
    env?: NodeJS.ProcessEnv;
  },
): ReadonlyArray<string> {
  const env = options?.env ?? process.env;
  ensureContextModeSetup(env);
  return contextModeProjectNames(configured, {
    aethelHarnessEnabled: harnessOn(options),
    env,
    ...(options?.harnessServerNames ? { harnessServerNames: options.harnessServerNames } : {}),
  });
}

/** Attach context-mode. Harness on: allowlist first, then inject context-mode. */
export function applyHarnessMcpPolicy<T extends HarnessMcpTools>(
  tools: T,
  options?: {
    aethelHarnessEnabled?: boolean;
    harnessServerNames?: ReadonlyArray<string>;
    env?: NodeJS.ProcessEnv;
  },
): T {
  const env = options?.env ?? process.env;
  ensureContextModeSetup(env);
  return applyContextModeMcpPolicy(tools, {
    aethelHarnessEnabled: harnessOn(options),
    env,
    ...(options?.harnessServerNames ? { harnessServerNames: options.harnessServerNames } : {}),
  }) as T;
}
