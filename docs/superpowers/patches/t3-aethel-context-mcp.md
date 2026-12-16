# aethel-context MCP stdio server (Approach B′)

## Purpose

Give T3 a real MCP process it can register as server name `aethel-context`, backed by harness `searchContext` / `handleAethelContextToolCall` over `AETHEL_CONTEXT_DB`.

## Process

`scripts/aethel_context_mcp_server.mjs` — JSON-RPC over stdio (`initialize`, `tools/list`, `tools/call`).

## T3 registration

When harness is on and PSM is patched (`AETHEL_APPLY_PROVIDER_SESSION_PATCH=1`),
`applyHarnessMcpPolicy` injects this stdio server into `tools.servers` if the
script resolves. Set `AETHEL_ROOT` to the Aethel checkout when T3 runs from the
vendor tree. Manual Settings registration remains available:

Add to project MCP servers (Settings → Tools / `mcpServers`):

```json
{
  "aethel-context": {
    "command": "node",
    "args": [
      "--experimental-strip-types",
      "--experimental-sqlite",
      "/ABS/PATH/to/aethel-harness/scripts/aethel_context_mcp_server.mjs"
    ],
    "env": {
      "AETHEL_CONTEXT_DB": "/ABS/PATH/to/context.db"
    }
  }
}
```

With harness on, `McpPolicy.selectMcpServers` already keep-lists `aethel-context`.

## Model-free proof

```bash
node --experimental-strip-types --experimental-sqlite scripts/demo_aethel_context_mcp.mjs
```

## Status

- [x] Package search API + adapter stub
- [x] Stdio MCP server process
- [x] Model-free demo (list + call after index)
- [x] PSM launch inject into `tools.servers` (`demo_mcp_launch_policy.mjs`)
- [ ] Live T3 desktop session proving provider `tools/list` (owner / desktop)
