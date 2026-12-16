# Patch note: ProviderSessionManager MCP policy

**Target file:** `apps/server/src/orchestration-v2/ProviderSessionManager.ts`  
**Seam:** MCP project merge / `resolveAgentTools`  
**Policy:** `docs/superpowers/patches/t3-apps-server-aethel/McpPolicy.ts`

## Intent

Every provider session attaches the local context-mode MCP server when the pinned package resolves. This happens with the harness flag on or off.

1. `applyHarnessMcpPolicy` injects `context-mode` into `mcpSession.tools.servers`.
2. Harness on still allowlists launch servers, then injects `context-mode`.
3. `aethel-context` is not injected.
4. `ensureContextModeSetup` runs the pinned `cli.mjs setup --yes --no-input` once, so the plugin installs its own hooks. `CONTEXT_MODE_SETUP=0` skips that write. The gateway CLI is not used.

When the package or a new enough Node is missing, the session continues without the server. Aethel does not fall back to stubbing tool output.

## Apply status

- [x] Package launch + policy tests
- [x] Adapter injects context-mode by default
- [x] Model-free MCP handshake and large-Read hook deny (`scripts/demo_context_mode.mjs`)
- [ ] Live desktop provider `tools/list`
