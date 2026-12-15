# Aethel-on-T3 execution status (Approach B)

**Updated:** 2026-12-15 overnight  
**Wake command:** `bash scripts/smoke_harness_preview.sh`

## Done (model-free)

| Plan area | Status |
|---|---|
| Task 0 docs / Approach B default / plan score ≥95% | Done |
| Task 1 contract fixtures | Done |
| Task 2 Python ContextBudgetStore + CLI | Done |
| Task 3 isolate-status CLI | Done (live `ok: true` needs WSL proof) |
| Task 4 `@aethel/harness` package | Done (41 tests) |
| Task 5 EffectWorker gate + finish + admission DB + settings | Done (patch apply via env) |
| Task 5b eval fence fixture + TS module + T3 adapter | Done |
| Task 6 digest vectors Python + TS | Done |
| Task 7 MCP spawn policy + PSM patch | Done (patch apply via env) |
| Task 8 tool-result presenter + ContextBudgetStore FTS | Done (PSM patch; desktop wire pending) |
| Task 9 parity checklist | **8/10** |
| Task 10 plan scoring | Done (95.48%) |

## Hard blocks (need owner / machine)

1. Refresh WSL Codex isolation proof → checklist #1 `isolate-status ok: true`
2. Run patched T3 desktop/server turn with harness on → checklist #2 complete
3. Full `vp check` green (upstream T3 diagnostics remain outside Aethel region)

## Preview surfaces

- `scripts/smoke_harness_preview.sh`
- `scripts/demo_harness_preview.py`
- `scripts/demo_harness_gate_block.mjs`
- `scripts/demo_context_store.mjs`
- `docs/superpowers/OVERNIGHT_PREVIEW.md`
