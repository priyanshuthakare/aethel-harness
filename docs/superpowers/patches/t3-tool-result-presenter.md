# Patch note: Tool result presenter (ContextBudget)

**Target file:** `apps/server/src/orchestration-v2/ProviderSessionManager.ts`  
**Seam:** native `turn_item.updated` / `command_output.delta` handling (~L3137–3455 at T3 `c6ee9f78`)  
**Primitive:** `packages/aethel-harness/src/contextBudget.ts` `presentToolResult`  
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

## Apply status

- [x] `presentToolResult` + `present` flag wrapper + unit tests (20KB → ≤2KB)
- [ ] Wire ProviderSessionManager path behind flag (needs T3 `vp`)
- [x] Microbench note: `docs/superpowers/scorecards/context-budget-bench.md` (p95 ~0.3ms ≪ 40ms)
