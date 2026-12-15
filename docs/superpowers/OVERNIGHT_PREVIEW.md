# Aethel Harness overnight preview (Approach B)

Usable **model-free** Approach **B′** preview: T3-native RuntimeMode (user-owned), all built-in providers, no WSL turn gate.

## Wake-up commands (exact)

```bash
# From Aethel repo root (/workspace or your checkout)
cd /workspace   # or: cd ~/path/to/aethel-harness

# 1) Python contract + context budget tests
PYTHONPATH=src python3 -m unittest \
  tests.test_aethel_on_t3_contracts \
  tests.test_context_budget \
  tests.test_isolate_status -v

# 2) Isolation readiness (reads existing proof only — no live probe)
# Note: --json is a *global* flag and must come before the subcommand.
PYTHONPATH=src python3 -m aethel --json isolate-status --backend codex

# 3) Context budget CLI (demo)
tmpdir=$(mktemp -d)
printf 'error: boom\n%.0s' {1..5000} > "$tmpdir/big.log"
PYTHONPATH=src python3 -m aethel --json context present \
  --db "$tmpdir/demo.db" --call-id demo1 --file "$tmpdir/big.log"
PYTHONPATH=src python3 -m aethel --json context search \
  --db "$tmpdir/demo.db" --query error

# 4) TypeScript harness + HarnessGate unit tests (Node >= 22)
cd packages/aethel-harness && npm test && cd ../..

# 5) Model-free smoke (Python + TS + missing-proof gate block + patch artifacts)
bash scripts/smoke_harness_preview.sh
# Optional focused demos:
# node --experimental-strip-types --experimental-sqlite scripts/demo_harness_gate_block.mjs
# node --experimental-strip-types --experimental-sqlite scripts/demo_context_store.mjs

# 6) Wire local T3 checkout (reuses /tmp/research/t3code or /tmp/t3code when present)
bash scripts/setup_t3_harness.sh
# Optional: apply EffectWorker + ProviderSessionManager patches
AETHEL_APPLY_EFFECTWORKER_PATCH=1 AETHEL_APPLY_PROVIDER_SESSION_PATCH=1 AETHEL_APPLY_EVAL_FENCE_PATCH=1 bash scripts/setup_t3_harness.sh

# Confirm gate file landed (vendor/ is gitignored — local only)
test -f vendor/t3code/apps/server/src/aethel/HarnessGate.ts && echo "HarnessGate present"
test -L vendor/t3code/packages/aethel-harness && echo "harness package linked"
```

## What works on wake

| Surface | Status |
|---|---|
| `isolate-status` JSON | Works (fail-closed without a verified WSL proof file) |
| `context present/search` | Works |
| `@aethel/harness` admission/digest/context/spawn/evalFence/presenter + **HarnessGate** | Works via `npm test` |
| `scripts/setup_t3_harness.sh` | Works; prefers symlink from `/tmp/research/t3code` or `/tmp/t3code` |
| T3 `apps/server/src/aethel/HarnessGate.ts` | Installed into local vendor checkout by setup |
| EffectWorker `provider-turn.start` gate | Patch includes assert + **finishTurnLease** + `createAdmissionFromEnv`; apply with `AETHEL_APPLY_EFFECTWORKER_PATCH=1` |
| `finishTurnLease` / `AETHEL_HARNESS` / `AETHEL_ADMISSION_DB` | Package API + tests |
| Parity checklist | **8/10** (open: live isolate-status ok; T3 missing-proof block) |
| Full T3 `vp` install / live server | **Not** required for the above; Node 26 + pnpm still needed for ProviderSessionManager wires |

## Daily product boundary

- **Default UI remains** `aethel` / Textual until `docs/superpowers/checklists/t3-parity.md` is 10/10.
- **Codex remains** the only daily backend.
- **No live model turns** without a fresh exact-plan digest approval.
- **Do not** `npm i context-mode` into Codex under Aethel.
- **Do not** commit `vendor/t3code` (covered by `/vendor/` in `.gitignore`).

## Env flags

| Flag | Meaning |
|---|---|
| `AETHEL_HARNESS=1` | Force-enable T3 harness gates (overrides overlay) |
| `AETHEL_HARNESS_SETTINGS_PATH` | Optional path for `{ "enabled": true }` overlay (`aethelHarness.enabled`) |
| `AETHEL_T3_DIR` | Override T3 path (default `vendor/t3code`) |
| `AETHEL_T3_SOURCE` | Prefer this existing checkout for symlink/reuse |
| `AETHEL_T3_REF` | Pin ref (default `c6ee9f783c3f941352473934e1237afbe90b15f9`) |
| `AETHEL_APPLY_EFFECTWORKER_PATCH=1` | Attempt to apply `docs/superpowers/patches/effectworker-provider-turn-start.diff` |
| `AETHEL_APPLY_PROVIDER_SESSION_PATCH=1` | Apply MCP filter + tool-result presenter into ProviderSessionManager |
| `AETHEL_APPLY_EVAL_FENCE_PATCH=1` | Apply EvalFence cwd check into ProviderSessionManager.open |
| `AETHEL_ADMISSION_DB` | Path to shared SQLite admissions ledger (`AdmissionService.openDaily`); unset → process-scoped in-memory daily singleton |
| `AETHEL_CONTEXT_DB` | Path to tool-output context SQLite (file or directory) for FTS indexing |

## Architecture reminder

T3 = control plane (agents/UI). Aethel = harness (admission, proofs, digests, context budget). context-mode algorithms are harness-owned.
