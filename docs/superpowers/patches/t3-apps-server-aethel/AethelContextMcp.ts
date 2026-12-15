/**
 * T3-side aethel-context MCP adapter (Approach B′).
 * Installed into `apps/server/src/aethel/AethelContextMcp.ts` via setup_t3_harness.sh.
 *
 * Search works model-free today via `@aethel/harness` (`searchContext` /
 * `handleAethelContextToolCall`) and `scripts/demo_aethel_context_search.mjs`.
 * Full MCP server process registration into T3's MCP host is a follow-up —
 * McpPolicy already allowlists `aethel-context` when harness is on.
 *
 * Suggested registration (when wiring):
 * 1. Ensure project MCP config includes server name `aethel-context`.
 * 2. On tools/list for that server, return `[AETHEL_CONTEXT_SEARCH_TOOL]`.
 * 3. On tools/call, delegate to `handleToolCall` below (same store as presenter).
 */
import {
  AETHEL_CONTEXT_SEARCH_TOOL,
  AETHEL_CONTEXT_SERVER_NAME,
  handleAethelContextToolCall,
  openContextBudgetStore,
  type AethelContextToolCall,
  type AethelContextToolResult,
  type ContextBudgetStore,
} from "@aethel/harness"

export {
  AETHEL_CONTEXT_SEARCH_TOOL,
  AETHEL_CONTEXT_SERVER_NAME,
  handleAethelContextToolCall,
}

export const AETHEL_CONTEXT_TOOLS = [AETHEL_CONTEXT_SEARCH_TOOL] as const

let store: ContextBudgetStore | null | undefined

function getStore(): ContextBudgetStore | null {
  if (store !== undefined) {
    return store
  }
  store = openContextBudgetStore()
  return store
}

/** List tools advertised by the aethel-context server. */
export function listTools(): typeof AETHEL_CONTEXT_TOOLS {
  return AETHEL_CONTEXT_TOOLS
}

/** Handle tools/call for aethel-context (search over AETHEL_CONTEXT_DB). */
export function handleToolCall(
  call: AethelContextToolCall,
): AethelContextToolResult {
  return handleAethelContextToolCall(call, { store: getStore() })
}
