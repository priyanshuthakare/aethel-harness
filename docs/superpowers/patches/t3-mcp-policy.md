# Patch note: ProviderSessionManager MCP policy

**Target file:** `apps/server/src/orchestration-v2/ProviderSessionManager.ts`  
**Seam:** MCP project merge / `resolveAgentTools` (~L518–676 at T3 `c6ee9f78`)  
**Policy + tests:** `packages/aethel-harness/src/spawnPolicy.ts`

## Intent

When `AETHEL_HARNESS=1` / `aethelHarness.enabled`:

1. Call `selectMcpServers({ aethelHarnessEnabled, configuredServerNames, harnessServerNames })`.
2. Keep only harness-owned server names (e.g. `aethel-context`); fail closed to `[]` if none overlap.
3. Do not inject unmanaged hooks/MCP that Aethel’s Codex CLI already locks down via `-c` flags.

When the harness flag is off, return configured servers unchanged (identity).

## Aethel CLI ↔ T3 mapping

| Aethel Python Codex CLI (`codex.py`) | T3 harness-on behavior |
|---|---|
| `-c mcp_servers={}` | MCP allowlist = harness intersection only |
| `-c features.hooks=false` | No unmanaged hooks via harness path |
| `-c features.apps=false` / `plugins=false` | Out of scope for this seam; keep CLI lockdown |
| `-c features.skill_mcp_dependency_install=false` | Out of scope for this seam |
| `-c features.multi_agent=false` / `multi_agent_v2=false` | Out of scope for this seam |

## Diff

[provider-session-manager-aethel.diff](./provider-session-manager-aethel.diff) (`#region aethel-harness-mcp`)  
Adapter: [t3-apps-server-aethel/McpPolicy.ts](./t3-apps-server-aethel/McpPolicy.ts)

```bash
AETHEL_APPLY_PROVIDER_SESSION_PATCH=1 bash scripts/setup_t3_harness.sh
```

## aethel-context search (model-free)

McpPolicy allowlists `aethel-context` when harness is on. Search over indexed tool
bodies is implemented in `@aethel/harness`:

- Package: `searchContext` / `handleAethelContextToolCall` (`aethelContextSearch.ts`)
- Demo CLI: `node --experimental-strip-types --experimental-sqlite scripts/demo_aethel_context_search.mjs`
- T3 adapter stub: [t3-apps-server-aethel/AethelContextMcp.ts](./t3-apps-server-aethel/AethelContextMcp.ts)

**Follow-up:** wire that adapter into T3's MCP host `tools/list` + `tools/call` for
server name `aethel-context` (same `AETHEL_CONTEXT_DB` store as the presenter).
Registration is not required for model-free package/CLI search.

## Apply status

- [x] `selectMcpServers` + unit tests in `@aethel/harness`
- [x] Python Codex lockdown regression (`tests/test_codex_lockdown_flags.py` or equivalent)
- [x] ProviderSessionManager MCP filter patch + `McpPolicy.filterProjectMcpServers` adapter
- [x] Package/CLI aethel-context search API (`searchContext`) — MCP host registration follow-up
- [ ] Full T3 `vp` typecheck / focused server test (Node 26)
