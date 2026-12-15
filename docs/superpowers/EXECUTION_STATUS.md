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
| EffectWorker + ProviderSessionManager patches | Done |
| PreToolGate adapter + model-free demo | Done (live PSM wire still open) |
| DigestApproval T3 adapter + model-free demo | Done (RuntimeRequest apply seam note; full T3 UI patch pending) |
| Parity checklist | **10/10** for listed model-free items |

## Open model-free / patch follow-ups

- Live wire `PreToolGate` / `EvalFence` / digest apply into ProviderSessionManager / apply UI
- Process-scoped admission singleton when `AETHEL_ADMISSION_DB` unset
- `aethel-context` MCP registration (search API/demo may land separately)

## Hard blocks (env / desktop)

1. Live T3 desktop turn exercise across providers
2. Full `vp check` clean (upstream noise may remain)

## Preview surfaces

- `scripts/smoke_harness_preview.sh`
- `scripts/demo_harness_gate_block.mjs` (multi-provider + full-access)
- `scripts/demo_context_store.mjs`
- `scripts/demo_pretool_gate.mjs`
- `scripts/demo_digest_apply.mjs` (wrong digest refused / match allowed)
