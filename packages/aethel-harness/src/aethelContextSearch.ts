/**
 * Model-free aethel-context search surface over ContextBudgetStore.
 * MCP allowlist already names `aethel-context`; this module is the search API
 * presenter stubs promise. T3 launch inject starts the stdio MCP process when
 * harness is on; live provider `tools/list` still needs a desktop session.
 */
import { join } from "node:path"
import { CONTEXT_BUDGET } from "./constants.ts"
import {
  ContextBudgetStore,
  type SearchHit,
} from "./contextBudgetStore.ts"

export const AETHEL_CONTEXT_SERVER_NAME = "aethel-context" as const

export const AETHEL_CONTEXT_SEARCH_TOOL_NAME = "aethel_context_search" as const

/** MCP-ish tool descriptor for registration docs / thin T3 adapters. */
export const AETHEL_CONTEXT_SEARCH_TOOL = {
  name: AETHEL_CONTEXT_SEARCH_TOOL_NAME,
  description:
    "Search indexed tool/command outputs previously stubbed by aethel-context. " +
    "Use call_id or keywords from the stub hint.",
  inputSchema: {
    type: "object",
    properties: {
      query: {
        type: "string",
        description: "Keyword or call_id fragment to search",
      },
      limit: {
        type: "number",
        description: `Max hits (default ${CONTEXT_BUDGET.SEARCH_REPLY_HITS})`,
      },
    },
    required: ["query"],
  },
} as const

export type OpenContextStoreOptions = {
  /** Explicit db file or directory. When set, overrides AETHEL_CONTEXT_DB. */
  dbPath?: string | null
  /** Env map for AETHEL_CONTEXT_DB; defaults to process.env. */
  env?: NodeJS.ProcessEnv
  /** Open an ephemeral SQLite :memory: store (ignores path/env). */
  inMemory?: boolean
}

/**
 * Resolve AETHEL_CONTEXT_DB (file ending in .db, or a directory → context.db).
 * Returns null when unset.
 */
export function resolveContextDbPath(
  env: NodeJS.ProcessEnv = process.env,
): string | null {
  const raw = (env.AETHEL_CONTEXT_DB ?? "").trim()
  if (!raw) {
    return null
  }
  return raw.endsWith(".db") ? raw : join(raw, "context.db")
}

/**
 * Open a ContextBudgetStore from options / AETHEL_CONTEXT_DB / :memory:.
 * Returns null when no path is configured and inMemory is not requested.
 */
export function openContextBudgetStore(
  options?: OpenContextStoreOptions,
): ContextBudgetStore | null {
  if (options?.inMemory) {
    return new ContextBudgetStore(":memory:")
  }
  const explicit = options?.dbPath
  const dbPath =
    explicit !== undefined
      ? explicit && explicit.trim()
        ? explicit.endsWith(".db")
          ? explicit.trim()
          : join(explicit.trim(), "context.db")
        : null
      : resolveContextDbPath(options?.env ?? process.env)
  if (!dbPath) {
    return null
  }
  return new ContextBudgetStore(dbPath)
}

export type SearchContextInput = {
  query: string
  limit?: number
  /** Existing store; caller retains ownership / close(). */
  store?: ContextBudgetStore | null
  dbPath?: string | null
  env?: NodeJS.ProcessEnv
  inMemory?: boolean
}

/**
 * Search indexed tool bodies. Uses `store` when provided; otherwise opens from
 * dbPath / AETHEL_CONTEXT_DB / inMemory. Transient stores opened here are closed.
 */
export function searchContext(input: SearchContextInput): SearchHit[] {
  const query = (input.query ?? "").trim()
  if (!query) {
    return []
  }
  const limit = input.limit ?? CONTEXT_BUDGET.SEARCH_REPLY_HITS
  if (input.store) {
    return input.store.search(query, limit)
  }
  const store = openContextBudgetStore({
    dbPath: input.dbPath,
    env: input.env,
    inMemory: input.inMemory,
  })
  if (!store) {
    return []
  }
  try {
    return store.search(query, limit)
  } finally {
    store.close()
  }
}

export type AethelContextToolCall = {
  name: string
  arguments?: Record<string, unknown> | null
}

export type AethelContextToolResult = {
  content: Array<{ type: "text"; text: string }>
  isError?: boolean
}

/**
 * Handle an MCP-ish tools/call for aethel-context. Only `aethel_context_search`
 * is implemented; other names return isError.
 */
export function handleAethelContextToolCall(
  call: AethelContextToolCall,
  options?: OpenContextStoreOptions & { store?: ContextBudgetStore | null },
): AethelContextToolResult {
  const name = String(call?.name ?? "").trim()
  if (name !== AETHEL_CONTEXT_SEARCH_TOOL_NAME) {
    return {
      isError: true,
      content: [
        {
          type: "text",
          text: `unknown aethel-context tool: ${name || "(empty)"}`,
        },
      ],
    }
  }
  const args = call.arguments ?? {}
  const query = String(args.query ?? "").trim()
  const limitRaw = args.limit
  const limit =
    typeof limitRaw === "number" && Number.isFinite(limitRaw)
      ? Math.max(1, Math.floor(limitRaw))
      : CONTEXT_BUDGET.SEARCH_REPLY_HITS
  if (!query) {
    return {
      isError: true,
      content: [{ type: "text", text: "query is required" }],
    }
  }
  const hits = searchContext({
    query,
    limit,
    store: options?.store,
    dbPath: options?.dbPath,
    env: options?.env,
    inMemory: options?.inMemory,
  })
  return {
    content: [
      {
        type: "text",
        text: JSON.stringify({ hits }, null, 2),
      },
    ],
  }
}
