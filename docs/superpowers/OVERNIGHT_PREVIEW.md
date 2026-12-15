# Aethel Harness overnight preview (Approach B)

This is the **usable preview** path while the full T3 EffectWorker gate is still landing.

## What works now (model-free)

```bash
# From repo root
python3 -m unittest tests.test_aethel_on_t3_contracts tests.test_context_budget -v

# Isolation readiness (read existing proof only — does not run a live probe)
python3 -m aethel isolate-status --backend codex --json

# Context budget: index a large tool dump and search it
python3 -m aethel context present --db .aethel/context-index/demo.db --call-id demo1 --file /path/to/big.log
python3 -m aethel context search --db .aethel/context-index/demo.db --query error

# TypeScript harness package
cd packages/aethel-harness && npm test

# Optional: clone/link T3 for local development
bash scripts/setup_t3_harness.sh
```

## Daily product boundary

- **Default UI remains** `aethel` / Textual until `docs/superpowers/checklists/t3-parity.md` is 10/10.
- **Codex remains** the only daily backend.
- **No live model turns** without a fresh exact-plan digest approval.
- **Do not** `npm i context-mode` into Codex under Aethel.

## Env flags

| Flag | Meaning |
|---|---|
| `AETHEL_HARNESS=1` | Enable T3-side harness gates once patched into a T3 checkout |
| `AETHEL_T3_DIR` | Override T3 clone path for `setup_t3_harness.sh` |

## Architecture reminder

T3 = control plane (agents/UI). Aethel = harness (admission, proofs, digests, context budget). context-mode algorithms are harness-owned.
