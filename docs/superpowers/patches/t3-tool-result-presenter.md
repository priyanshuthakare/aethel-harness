# Patch note: Tool result presenter (ContextBudget)

**Target file:** `apps/server/src/orchestration-v2/ProviderSessionManager.ts`  
**Seam:** native `turn_item.updated` / `command_output.delta` handling (~L3137–3455 at T3 `c6ee9f78`)  
**Primitive:** `packages/aethel-harness/src/contextBudget.ts` `presentToolResult`  
**Store:** `packages/aethel-harness/src/contextBudgetStore.ts` `ContextBudgetStore` (SQLite FTS5)  
**Flag wrapper:** `packages/aethel-harness/src/toolResultPresenter.ts` `present`

## Intent

After a tool/command produces text that would re-enter the **model-visible** turn item:

```ts
const presented = present({
  aethelHarnessEnabled,
  callId,
  text: raw,
})
```

- Harness **off** → raw unchanged.
- Harness **on** → bodies above `REPLACE_TRIGGER_BYTES` become a stub + index hint (≤ ~2KB presented for the 20KB fixture).

Keep T3 `CommandOutputHub` for client-bounded snapshots; ContextBudget is for provider/model context only.

## Store location (when wired)

SQLite under T3 userdata: `userdata/aethel-context/<projectKey>/context.db`  
Not `~/.context-mode`, not the Aethel verified-memory DB. Local Aethel CLI demos use `.aethel/context-index/`.

## Diff

Same file as MCP: [provider-session-manager-aethel.diff](./provider-session-manager-aethel.diff) (`#region aethel-harness-presenter`)  
Adapter: [t3-apps-server-aethel/ToolResultPresenter.ts](./t3-apps-server-aethel/ToolResultPresenter.ts)

```bash
AETHEL_APPLY_PROVIDER_SESSION_PATCH=1 bash scripts/setup_t3_harness.sh
```

## Package API (store options)

`maybePresentTurnItemUpdated(event, enabledOrOptions)` accepts a boolean **or**
`{ aethelHarnessEnabled, store? }`. When `store` is set, large bodies are indexed
for later `searchContext` / aethel-context search. The T3 adapter passes
`openContextBudgetStore()` so it stays thin.

## Apply status

- [x] `presentToolResult` + `present` + `maybePresentTurnItemUpdated` + unit tests (20KB → ≤2KB)
- [x] Package `maybePresentTurnItemUpdated` accepts optional `ContextBudgetStore`
- [x] Microbench note: `docs/superpowers/scorecards/context-budget-bench.md` (p95 ~0.3ms ≪ 40ms)
- [x] ProviderSessionManager ingest path patched (command_execution outputs before `ingestNormalized`)
- [ ] Full T3 `vp` typecheck / focused server test (Node 26)
