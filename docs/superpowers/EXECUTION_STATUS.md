# Aethel-on-T3 execution status (Approach B′)

**Updated:** 2026-12-15  
**Wake command:** `bash scripts/smoke_harness_preview.sh`  
**Spec:** [specs/2026-12-15-aethel-on-t3-bprime-design.md](specs/2026-12-15-aethel-on-t3-bprime-design.md)  
**Product scorecard:** [scorecards/2026-12-15-bprime-product.md](scorecards/2026-12-15-bprime-product.md) (~88% model-free / ~65% full product)

## Done

| Area | Status |
|---|---|
| Drop WSL turn-start gate | Done |
| All T3 built-in providers on harness path | Done |
| RuntimeMode user-owned (no harness cap) | Done |
| Admission / digests / MCP / context FTS | Done |
| Process-scoped admission singleton (no DB) | Done |
| EvalFence ProviderSessionManager call-site patch | Done (apply via `AETHEL_APPLY_EVAL_FENCE_PATCH=1`; diff regenerated vs post-MCP PSM line numbers; local vendor apply proven) |
| aethel-context search API (`searchContext` + demo) | Done |
| aethel-context stdio MCP server | Done (model-free); live T3 Settings registration still owner/desktop |
| Presenter package API accepts optional store | Done |
| EffectWorker + ProviderSessionManager patches | Done |
| PreToolGate adapter + model-free demo | Done; **DecidePreTool.ts removed** (duplicate of PreToolGate); live pre-dispatch wire still open |
| DigestApproval T3 adapter + model-free demo | Done; RuntimeRequest call-site **honestly blocked** (no `userProvidedDigest`/`expected` on `respond`); `AETHEL_APPLY_DIGEST_PATCH=1` fail-closed |
| Parity checklist | **10/10** for listed model-free items |

## Open (model-free product wiring)

1. **Live wire** `PreToolGate` / `EvalFence` into a real pre-dispatch / already-patched seams as documented; digest apply waits on T3 digest pair fields.
2. **aethel-context live T3 registration** — Stdio MCP server + demo ship
   (`scripts/aethel_context_mcp_server.mjs`); add server in T3 Settings → Tools
   (see `t3-aethel-context-mcp.md`). Not proven in a live desktop session.

## Hard blocks (env / desktop)

1. Live T3 desktop turn exercise across providers
2. Full `vp check` clean (upstream noise may remain)

## Preview surfaces

- `scripts/smoke_harness_preview.sh`
- `scripts/demo_harness_gate_block.mjs` (multi-provider + full-access)
- `scripts/demo_context_store.mjs`
- `scripts/demo_pretool_gate.mjs`
- `scripts/demo_digest_apply.mjs` (wrong digest refused / match allowed)
- `scripts/demo_aethel_context_search.mjs` (AETHEL_CONTEXT_DB / package search)
- `scripts/demo_aethel_context_mcp.mjs` (stdio MCP list + call)
- `scripts/aethel_context_mcp_server.mjs` (register in T3 as `aethel-context`)
