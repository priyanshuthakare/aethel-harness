# Patch note: ProviderSessionManager MCP policy

**Target file:** `apps/server/src/orchestration-v2/ProviderSessionManager.ts`  
**Seam:** MCP project merge / `resolveAgentTools` (~L518–676 at T3 `c6ee9f78`)  
**Policy + tests:** `packages/aethel-harness/src/spawnPolicy.ts`

## Intent

When `AETHEL_HARNESS=1` / `aethelHarness.enabled`:

1. Call `selectMcpServers({ aethelHarnessEnabled, configuredServerNames, harnessServerNames })`.
2. Keep only harness-owned server names (e.g. `aethel-context`); fail closed to `[]` if none overlap.
3. Apply that allowlist to **`mcpSession.tools.servers`**, which is the list Codex/Claude/ACP actually start. Filtering only `mcpProject.servers` is attribution and does not change launch.
4. If `aethel-context` is missing and `scripts/aethel_context_mcp_server.mjs` resolves (`AETHEL_ROOT`, cwd walk, or the T3 `packages/aethel-harness` link), inject that stdio server.
5. Do not inject unmanaged hooks/MCP that Aethel’s Codex CLI already locks down via `-c` flags.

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

[provider-session-manager-aethel.diff](./provider-session-manager-aethel.diff) (`#region aethel-harness-mcp`, `#region aethel-harness-mcp-launch`)  
Adapter: [t3-apps-server-aethel/McpPolicy.ts](./t3-apps-server-aethel/McpPolicy.ts) (`applyHarnessMcpPolicy`)

```bash
AETHEL_APPLY_PROVIDER_SESSION_PATCH=1 bash scripts/setup_t3_harness.sh
```

## aethel-context search (model-free)

McpPolicy allowlists `aethel-context` when harness is on. Search over indexed tool
bodies is implemented in `@aethel/harness`:

- Package: `searchContext` / `handleAethelContextToolCall` (`aethelContextSearch.ts`)
- Demo CLI: `node --experimental-strip-types --experimental-sqlite scripts/demo_aethel_context_search.mjs`
- T3 adapter stub: [t3-apps-server-aethel/AethelContextMcp.ts](./t3-apps-server-aethel/AethelContextMcp.ts)

Host launch: when harness is on, PSM injects `aethel-context` into `tools.servers`
so providers start `scripts/aethel_context_mcp_server.mjs` without a Settings click.
Set `AETHEL_ROOT` to the Aethel checkout if T3's cwd/link cannot see that script.
Model-free proof: `node --experimental-strip-types --experimental-sqlite scripts/demo_mcp_launch_policy.mjs`.
Live provider `tools/list` in a desktop session is still unproven.

## Apply status

- [x] `selectMcpServers` + unit tests in `@aethel/harness`
- [x] Python Codex lockdown regression (`tests/test_codex_lockdown_flags.py` or equivalent)
- [x] ProviderSessionManager MCP filter patch + `McpPolicy.filterProjectMcpServers` adapter
- [x] Launch-path filter + `aethel-context` inject (`applyHarnessMcpPolicy` on `tools.servers`)
- [x] Package/CLI aethel-context search API (`searchContext`) + stdio MCP process
- [x] Full T3 `pnpm check` on the patched vendor tree (exit 0)
