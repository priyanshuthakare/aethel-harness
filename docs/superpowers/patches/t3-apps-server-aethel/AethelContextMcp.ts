/**
 * T3 aethel-context MCP adapter (Approach B′).
 * tools/list returns AETHEL_CONTEXT_SEARCH_TOOL; tools/call uses the presenter store.
 * PSM launch inject starts scripts/aethel_context_mcp_server.mjs when harness is on.
 */
import {
  AETHEL_CONTEXT_SEARCH_TOOL,
  AETHEL_CONTEXT_SERVER_NAME,
  handleAethelContextToolCall,
  openContextBudgetStore,
  type AethelContextToolCall,
  type AethelContextToolResult,
  type ContextBudgetStore,
} from "@aethel/harness";

export { AETHEL_CONTEXT_SEARCH_TOOL, AETHEL_CONTEXT_SERVER_NAME, handleAethelContextToolCall };

export const AETHEL_CONTEXT_TOOLS = [AETHEL_CONTEXT_SEARCH_TOOL] as const;

let store: ContextBudgetStore | null | undefined;

function getStore(): ContextBudgetStore | null {
  if (store !== undefined) {
    return store;
  }
  store = openContextBudgetStore();
  return store ?? null;
}

/** List tools advertised by the aethel-context server. */
export function listTools(): typeof AETHEL_CONTEXT_TOOLS {
  return AETHEL_CONTEXT_TOOLS;
}

/** Handle tools/call for aethel-context (search over AETHEL_CONTEXT_DB). */
export function handleToolCall(call: AethelContextToolCall): AethelContextToolResult {
  return handleAethelContextToolCall(call, { store: getStore() });
}
