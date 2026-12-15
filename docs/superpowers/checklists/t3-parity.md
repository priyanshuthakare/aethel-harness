# T3 + Aethel harness parity checklist

**Dual-path rule:** Python Textual / `aethel` CLI remains the default daily product until every item below is checked. T3+harness is opt-in only (`AETHEL_HARNESS=1` / `aethelHarness.enabled`).

1. [ ] `aethel isolate-status --backend codex --json` reports `ok: true` after `providers check codex`
2. [ ] T3 turn with harness flag blocks when isolation proof is missing
3. [ ] Digest apply refuses the wrong 64-hex digest (Python + TS vectors)
4. [ ] Context budget stubs large outputs (20KB → ≤2KB presented) on the fixture set
5. [ ] Unmanaged hooks/MCP absent from spawn/MCP policy tests
6. [ ] `python -m unittest discover -s tests` green on the Aethel checkout
7. [ ] No Antigravity/OpenCode daily enablement
8. [ ] Privacy doc mentions `.aethel/context-index/`
9. [ ] Aethel distributions do not use T3 trademarks/branding
10. [ ] Owner license decision remains recorded as open

## Model-free CI for this workstream

```bash
python -m unittest tests.test_aethel_on_t3_contracts -v
python -m unittest discover -s tests
```
