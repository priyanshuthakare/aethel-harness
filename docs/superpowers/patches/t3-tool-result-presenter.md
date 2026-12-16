# Patch note: Tool result presenter

**Target file:** `apps/server/src/orchestration-v2/ProviderSessionManager.ts`  
**Seam:** native `turn_item.updated` handling  
**Adapter:** `docs/superpowers/patches/t3-apps-server-aethel/ToolResultPresenter.ts`

## Intent

Aethel leaves provider tool output unchanged. Context-mode hooks and `ctx_*` tools keep large results out of the model context. The old stub and `aethel-context` index are not on this path.

## Apply status

- [x] `present` and `maybePresentTurnItemUpdated` return the raw event
- [x] Unit tests cover the passthrough
- [ ] Live desktop turn showing a context-mode hook deny
