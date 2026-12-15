# Patch note: EvalFence on ProviderSessionManager open (Approach B′)

**Target file:** `apps/server/src/orchestration-v2/ProviderSessionManager.ts`  
**Seam:** `open` → `sessionOpen.withLock` → before `fileSystem.stat(cwd)` (~line 3634, T3 `c6ee9f78`)  
**Diff:** [eval-fence-provider-session.diff](./eval-fence-provider-session.diff)  
**Adapter:** [t3-apps-server-aethel/EvalFence.ts](./t3-apps-server-aethel/EvalFence.ts)  
**Logic:** `packages/aethel-harness/src/evalFence.ts`

## Intent

When harness is enabled (`AethelHarnessSettings.isEnabled()` / `AETHEL_HARNESS=1`):

1. Before accepting a provider session `cwd`, call `EvalFence.assertMountPathsAllowedIfEnabled([cwd])`.
2. Fail closed if the cwd path contains a forbidden substring (`benchmarks/personal/private`, `admissions.sqlite`, `.aethel/security`, `host-auth`).
3. No-op when harness is off.

This is the call-site for the already-shipped EvalFence adapter (previously installed by setup but never invoked).

## Apply

```bash
# Installs apps/server/src/aethel/EvalFence.ts then optional patches
AETHEL_APPLY_EVAL_FENCE_PATCH=1 bash scripts/setup_t3_harness.sh
```

Marker: `// #region aethel-harness-eval-fence` (idempotent skip when already present).

Safe to apply after the MCP/presenter ProviderSessionManager patch — import hunk anchors on `ProviderAdapterRegistry` → `ProjectionStore`.

## Apply status

- [x] Adapter `EvalFence.ts` tracked under Aethel patches
- [x] Call-site diff for ProviderSessionManager `open` cwd check
- [x] Smoke checks patch artifact exists
- [ ] Applied + verified inside a running T3 `vp` server (optional / Node 26)
