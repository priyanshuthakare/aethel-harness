# Aethel-on-T3 execution status (Approach B′)

**Updated:** 2026-12-15  
**Wake command:** `bash scripts/smoke_harness_preview.sh`  
**Spec:** [specs/2026-12-15-aethel-on-t3-bprime-design.md](specs/2026-12-15-aethel-on-t3-bprime-design.md)

## Done

| Area | Status |
|---|---|
| Drop WSL turn-start gate | Done |
| All T3 built-in providers on harness path | Done |
| RuntimeMode user-owned (no harness cap) | Done |
| Admission / digests / MCP / context FTS | Done |
| aethel-context search API (`searchContext` + demo) | Done (MCP host registration follow-up) |
| Presenter package API accepts optional store | Done |
| EffectWorker + ProviderSessionManager patches | Done |
| Parity checklist | **10/10** for listed model-free items |

## Open (model-free product wiring)

1. **decidePreTool → ProviderSessionManager** — Adapter stub ready at
   `docs/superpowers/patches/t3-apps-server-aethel/DecidePreTool.ts`. Next file:
   `apps/server/src/orchestration-v2/ProviderSessionManager.ts` (pre-tool / Read
   admission seam). Call `decidePreTool(name, inputBytes, ranged)` when harness
   is on; deny_rewrite for unranged Read over OUTPUT_CAP.
2. **aethel-context MCP host registration** — Search works via package/CLI;
   wire `AethelContextMcp.ts` into T3 MCP `tools/list` + `tools/call` for server
   name `aethel-context` (same `AETHEL_CONTEXT_DB` as presenter).

## Hard blocks (env / desktop)

1. Live T3 desktop turn exercise across providers
2. Full `vp check` clean (upstream noise may remain)

## Preview surfaces

- `scripts/smoke_harness_preview.sh`
- `scripts/demo_harness_gate_block.mjs` (multi-provider + full-access)
- `scripts/demo_context_store.mjs`
- `scripts/demo_aethel_context_search.mjs` (AETHEL_CONTEXT_DB / package search)
