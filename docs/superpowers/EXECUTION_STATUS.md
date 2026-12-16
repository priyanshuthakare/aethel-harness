# Aethel-on-T3 execution status (Approach B′)

<<<<<<< HEAD
**Updated:** 2026-12-16  
**Wake command:** `bash scripts/smoke_harness_preview.sh`  
**Spec:** [specs/2026-12-15-aethel-on-t3-bprime-design.md](specs/2026-12-15-aethel-on-t3-bprime-design.md)  
**Product scorecard:** [scorecards/2026-12-15-bprime-product.md](scorecards/2026-12-15-bprime-product.md) (~95% model-free / ~78% full product)
=======
**Updated:** 2026-12-15  
**Wake command:** `bash scripts/smoke_harness_preview.sh`  
**Spec:** [specs/2026-12-15-aethel-on-t3-bprime-design.md](specs/2026-12-15-aethel-on-t3-bprime-design.md)
>>>>>>> origin/main

## Done

| Area | Status |
|---|---|
| Drop WSL turn-start gate | Done |
| All T3 built-in providers on harness path | Done |
| RuntimeMode user-owned (no harness cap) | Done |
| Admission / digests / MCP / context FTS | Done |
<<<<<<< HEAD
| Process-scoped admission singleton (no DB) | Done |
| EvalFence ProviderSessionManager call-site patch | Done (apply via `AETHEL_APPLY_EVAL_FENCE_PATCH=1`; diff regenerated vs post-MCP PSM line numbers; local vendor apply proven) |
| aethel-context search API (`searchContext` + demo) | Done |
| aethel-context stdio MCP server | Done (model-free) |
| MCP launch path (`tools.servers` filter + `aethel-context` inject) | Done (`applyHarnessMcpPolicy` + PSM `#region aethel-harness-mcp-launch`; `demo_mcp_launch_policy.mjs`) |
| Presenter package API accepts optional store | Done |
| EffectWorker + ProviderSessionManager patches | Done |
| PreToolGate adapter + model-free demo | Done; **DecidePreTool.ts removed** (duplicate of PreToolGate); live pre-dispatch wire still open |
| DigestApproval T3 adapter + model-free demo | Done; RuntimeRequest call-site **honestly blocked** (no `userProvidedDigest`/`expected` on `respond`); `AETHEL_APPLY_DIGEST_PATCH=1` fail-closed |
| Parity checklist | **10/10** for listed model-free items |
| Local T3 `pnpm check` | Passed (exit 0) after worktree package relink + adapter lint |
| Headless T3 serve + project add | Passed; zero model sessions |

## Open (model-free product wiring)

1. **Live wire** `PreToolGate` / `EvalFence` into a real pre-dispatch / already-patched seams as documented; digest apply waits on T3 digest pair fields.
2. **Live provider `tools/list`** — launch inject ships; a live desktop session
   proving the provider actually starts `aethel-context` is still owner/desktop.
=======
| EffectWorker + ProviderSessionManager patches | Done |
| Parity checklist | **10/10** for listed model-free items |
>>>>>>> origin/main

## Hard blocks (env / desktop)

1. Live T3 desktop turn exercise across providers
<<<<<<< HEAD
=======
2. Full `vp check` clean (upstream noise may remain)
>>>>>>> origin/main

## Preview surfaces

- `scripts/smoke_harness_preview.sh`
- `scripts/demo_harness_gate_block.mjs` (multi-provider + full-access)
- `scripts/demo_context_store.mjs`
<<<<<<< HEAD
- `scripts/demo_pretool_gate.mjs`
- `scripts/demo_digest_apply.mjs` (wrong digest refused / match allowed)
- `scripts/demo_aethel_context_search.mjs` (AETHEL_CONTEXT_DB / package search)
- `scripts/demo_aethel_context_mcp.mjs` (stdio MCP list + call)
- `scripts/demo_mcp_launch_policy.mjs` (tools.servers filter + inject)
- `scripts/aethel_context_mcp_server.mjs` (injected when harness is on)
=======
>>>>>>> origin/main
