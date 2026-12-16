<<<<<<< HEAD
# Aethel Harness overnight preview (Approach B′)

Usable **model-free** Approach **B′** preview: T3-native RuntimeMode (user-owned), all built-in providers, no WSL turn gate.

**Status:** model-free parity **10/10** (see [t3-parity.md](checklists/t3-parity.md), [EXECUTION_STATUS.md](EXECUTION_STATUS.md), and [scorecards/2026-12-15-bprime-product.md](scorecards/2026-12-15-bprime-product.md)). Local T3 `pnpm check` passed. Remaining for full product: live T3 desktop multi-provider exercise; live provider `tools/list`; PreTool/digest live PSM/UI wires.

=======
# Aethel Harness overnight preview (Approach B)

Usable **model-free** Approach **B′** preview: T3-native RuntimeMode (user-owned), all built-in providers, no WSL turn gate.

>>>>>>> origin/main
## Wake-up commands (exact)

```bash
# From Aethel repo root (/workspace or your checkout)
cd /workspace   # or: cd ~/path/to/aethel-harness

<<<<<<< HEAD
# 1) One-shot model-free smoke (Python + TS + gate demo + patch artifacts)
bash scripts/smoke_harness_preview.sh

# 2) Python contract + context budget tests (optional focused)
=======
# 1) Python contract + context budget tests
>>>>>>> origin/main
PYTHONPATH=src python3 -m unittest \
  tests.test_aethel_on_t3_contracts \
  tests.test_context_budget \
  tests.test_isolate_status -v

<<<<<<< HEAD
# 3) Isolation readiness (reads existing WSL proof only — not required on T3 B′ path)
# Note: --json is a *global* flag and must come before the subcommand.
PYTHONPATH=src python3 -m aethel --json isolate-status --backend codex

# 4) Context budget CLI (demo)
=======
# 2) Isolation readiness (reads existing proof only — no live probe)
# Note: --json is a *global* flag and must come before the subcommand.
PYTHONPATH=src python3 -m aethel --json isolate-status --backend codex

# 3) Context budget CLI (demo)
>>>>>>> origin/main
tmpdir=$(mktemp -d)
printf 'error: boom\n%.0s' {1..5000} > "$tmpdir/big.log"
PYTHONPATH=src python3 -m aethel --json context present \
  --db "$tmpdir/demo.db" --call-id demo1 --file "$tmpdir/big.log"
PYTHONPATH=src python3 -m aethel --json context search \
  --db "$tmpdir/demo.db" --query error

<<<<<<< HEAD
# 5) TypeScript harness + HarnessGate unit tests (Node >= 22)
cd packages/aethel-harness && npm test && cd ../..

=======
# 4) TypeScript harness + HarnessGate unit tests (Node >= 22)
cd packages/aethel-harness && npm test && cd ../..

# 5) Model-free smoke (Python + TS + missing-proof gate block + patch artifacts)
bash scripts/smoke_harness_preview.sh
>>>>>>> origin/main
# Optional focused demos:
# node --experimental-strip-types --experimental-sqlite scripts/demo_harness_gate_block.mjs
# node --experimental-strip-types --experimental-sqlite scripts/demo_context_store.mjs

# 6) Wire local T3 checkout (reuses /tmp/research/t3code or /tmp/t3code when present)
bash scripts/setup_t3_harness.sh
# Optional: apply EffectWorker + ProviderSessionManager patches
<<<<<<< HEAD
AETHEL_APPLY_EFFECTWORKER_PATCH=1 AETHEL_APPLY_PROVIDER_SESSION_PATCH=1 AETHEL_APPLY_EVAL_FENCE_PATCH=1 bash scripts/setup_t3_harness.sh
# AETHEL_APPLY_DIGEST_PATCH=1 intentionally fails closed until RuntimeRequest carries a digest pair

# Confirm gate + EvalFence adapters landed (vendor/ is gitignored — local only)
test -f vendor/t3code/apps/server/src/aethel/HarnessGate.ts && echo "HarnessGate present"
test -f vendor/t3code/apps/server/src/aethel/EvalFence.ts && echo "EvalFence present"
=======
AETHEL_APPLY_EFFECTWORKER_PATCH=1 AETHEL_APPLY_PROVIDER_SESSION_PATCH=1 bash scripts/setup_t3_harness.sh

# Confirm gate file landed (vendor/ is gitignored — local only)
test -f vendor/t3code/apps/server/src/aethel/HarnessGate.ts && echo "HarnessGate present"
>>>>>>> origin/main
test -L vendor/t3code/packages/aethel-harness && echo "harness package linked"
```

## What works on wake

| Surface | Status |
|---|---|
<<<<<<< HEAD
| `isolate-status` JSON | Works as a **legacy WSL helper** (not consulted by T3 turn gate under B′) |
| `context present/search` | Works |
| `@aethel/harness` admission/digest/context/spawn/evalFence/presenter + **HarnessGate** | Works via `npm test` |
| `scripts/setup_t3_harness.sh` | Works; prefers symlink from `/tmp/research/t3code` or `/tmp/t3code`; copies EvalFence + HarnessGate adapters |
| T3 `apps/server/src/aethel/{HarnessGate,EvalFence,…}.ts` | Installed into local vendor checkout by setup |
| EffectWorker `provider-turn.start` gate | B′ patch: assert (no WSL) + **finishTurnLease** + `createAdmissionFromEnv`; apply with `AETHEL_APPLY_EFFECTWORKER_PATCH=1` |
| `finishTurnLease` / `AETHEL_HARNESS` / `AETHEL_ADMISSION_DB` | Package API + tests |
| Parity checklist | **10/10** model-free items |
| Local T3 `pnpm check` | **Passed** on the patched vendor tree |
| Headless T3 serve | Listening; `t3 project add` worked; HTTP `/` 503 without web static dir |
| Live desktop multi-provider turns | **Open** |

## Daily product boundary

- **Default UI remains** `aethel` / Textual until live T3 desktop verification lands.
- **T3 harness path** allows **all T3 built-in providers**; RuntimeMode stays user-owned (not harness-capped).
- **No live model turns** without a fresh exact-plan digest approval.
- **Do not** `npm i context-mode` into Codex under Aethel (context-mode algorithms stay harness-owned).
=======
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
>>>>>>> origin/main
- **Do not** commit `vendor/t3code` (covered by `/vendor/` in `.gitignore`).

## Env flags

| Flag | Meaning |
|---|---|
| `AETHEL_HARNESS=1` | Force-enable T3 harness gates (overrides overlay) |
| `AETHEL_HARNESS_SETTINGS_PATH` | Optional path for `{ "enabled": true }` overlay (`aethelHarness.enabled`) |
| `AETHEL_T3_DIR` | Override T3 path (default `vendor/t3code`) |
| `AETHEL_T3_SOURCE` | Prefer this existing checkout for symlink/reuse |
| `AETHEL_T3_REF` | Pin ref (default `c6ee9f783c3f941352473934e1237afbe90b15f9`) |
<<<<<<< HEAD
| `AETHEL_APPLY_EFFECTWORKER_PATCH=1` | Apply `effectworker-provider-turn-start.diff` (fails if patch missing or does not land) |
| `AETHEL_APPLY_PROVIDER_SESSION_PATCH=1` | Apply MCP name filter, `tools.servers` launch filter/inject, and tool-result presenter into ProviderSessionManager (fails if missing / does not land) |
| `AETHEL_ROOT` | Aethel checkout used to resolve `scripts/aethel_context_mcp_server.mjs` when injecting `aethel-context` |
| `AETHEL_APPLY_EVAL_FENCE_PATCH=1` | Apply EvalFence cwd check into ProviderSessionManager.open (fails if missing / does not land) |
| `AETHEL_APPLY_DIGEST_PATCH=1` | **Fail-closed** until RuntimeRequest `respond` has `userProvidedDigest`/`expected` (see `t3-digest-apply.md`) |
| `AETHEL_ADMISSION_DB` | Path to shared SQLite admissions ledger (`AdmissionService.openDaily`); unset → process-scoped in-memory daily singleton |
=======
| `AETHEL_APPLY_EFFECTWORKER_PATCH=1` | Attempt to apply `docs/superpowers/patches/effectworker-provider-turn-start.diff` |
| `AETHEL_APPLY_PROVIDER_SESSION_PATCH=1` | Apply MCP filter + tool-result presenter into ProviderSessionManager |
| `AETHEL_ADMISSION_DB` | Path to shared SQLite admissions ledger (`AdmissionService.openDaily`) |
>>>>>>> origin/main
| `AETHEL_CONTEXT_DB` | Path to tool-output context SQLite (file or directory) for FTS indexing |

## Architecture reminder

<<<<<<< HEAD
T3 = control plane (agents/UI). Aethel = harness (admission, digests, MCP/context). Provider isolation is T3 `RuntimeMode` → adapter `sandboxPolicy` (no WSL turn-start gate). Context-mode algorithms are harness-owned.
=======
T3 = control plane (agents/UI). Aethel = harness (admission, proofs, digests, context budget). context-mode algorithms are harness-owned.
>>>>>>> origin/main
