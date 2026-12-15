# T3 + Aethel harness parity checklist

**Dual-path rule:** Python Textual / `aethel` CLI remains the default daily product until every item below is checked. T3+harness is opt-in only (`AETHEL_HARNESS=1` / `aethelHarness.enabled`).

1. [ ] `aethel isolate-status --backend codex --json` reports `ok: true` after `providers check codex`
2. [ ] T3 turn with harness flag blocks when isolation proof is missing  
   *(model-free gate path proven via `scripts/demo_harness_gate_block.mjs` + harnessGate CLI test; full desktop EffectWorker path still open)*
3. [x] Digest apply refuses the wrong 64-hex digest (Python + TS vectors)
4. [x] Context budget stubs large outputs (20KB → ≤2KB presented) on the fixture set (`presentToolResult` / `toolResultPresenter`)
5. [x] Unmanaged hooks/MCP absent from spawn/MCP policy tests (`selectMcpServers`)
6. [x] `python -m unittest discover -s tests` green on the Aethel checkout (hermit-archive tests skip when `.aethel/native-hermit` is absent)
7. [x] No Antigravity/OpenCode daily enablement
8. [x] Privacy doc mentions `.aethel/context-index/`
9. [x] Aethel distributions do not use T3 trademarks/branding (product strings say Aethel Harness)
10. [x] Owner license decision remains recorded as open (`docs/DECISIONS.md`)

## Model-free CI for this workstream

```bash
python -m unittest tests.test_aethel_on_t3_contracts -v
python -m unittest discover -s tests
```
