# T3 Node 26 verify notes (model-free)

**Date:** 2026-12-15  
**Node:** 26.15.0 (nvm)  
**pnpm:** 12.26.0  
**T3 ref:** `c6ee9f783c3f941352473934e1237afbe90b15f9`

## What ran

1. `pnpm install` in the vendor T3 checkout — **ok**
2. Linked `@aethel/harness` via `workspace:*` on `apps/server`
3. Runtime import of adapters under Node 26 — **ok** (`HarnessGate`, `AethelHarnessSettings`, `McpPolicy`, `ToolResultPresenter`)
4. `effect-tsgo tsc -p apps/server` — **upstream T3 errors remain** in unrelated packages; **Aethel-region errors fixed**:
   - `effect.request.runId` narrowing inside `Effect.gen` → capture `runId` before gen
   - `exactOptionalPropertyTypes` on `createCliIsolationPort` spawn opts → omit undefined keys

## Honesty

This is **not** a full green `vp check` / desktop smoke. It proves the harness adapters + patched seams typecheck cleanly relative to our code under Node 26, with T3's existing unrelated diagnostics still present.