# T3 + Aethel harness parity checklist (Approach B′)

**Dual-path rule:** Python Textual / `aethel` CLI remains available; T3+harness is opt-in (`AETHEL_HARNESS=1` / `aethelHarness.enabled`).  
**Sandbox:** T3 provider-native `RuntimeMode` (user-owned). WSL proofs are **not** required on the T3 path.

1. [x] Turn gate does not require WSL `isolate-status` (Approach B′)
2. [x] Model-free gate allows all T3 built-in providers; unknown drivers blocked (`demo_harness_gate_block.mjs`)
3. [x] Digest apply refuses the wrong 64-hex digest (Python + TS vectors)
4. [x] Context budget stubs large outputs (20KB → ≤2KB presented) on the fixture set
5. [x] Unmanaged hooks/MCP absent from spawn/MCP policy tests (`selectMcpServers`)
6. [x] `python -m unittest discover -s tests` green on the Aethel checkout
7. [x] T3 built-ins enabled on harness path (Codex-only daily policy removed for T3)
8. [x] Privacy doc mentions `.aethel/context-index/`
9. [x] Aethel distributions do not use T3 trademarks/branding
10. [x] Owner license decision remains recorded as open

## Still open for full product

- Live T3 desktop/server turn with harness on (all providers)
- Local T3 `pnpm check` passed on the patched vendor tree; keep it green after adapter edits

## Model-free CI for this workstream

```bash
bash scripts/smoke_harness_preview.sh
python -m unittest discover -s tests
cd packages/aethel-harness && npm test
```
