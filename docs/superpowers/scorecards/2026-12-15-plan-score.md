# Plan quality scorecard — Aethel-on-T3 (2026-12-15)

**Artifact scored:** `docs/superpowers/plans/2026-12-15-aethel-on-t3-harness.md` + `docs/superpowers/specs/2026-12-15-aethel-on-t3-design.md`  
**Approach:** B (T3 control plane + Aethel harness layer + harness-owned context-mode algorithms)  
**Scorer:** coordinator agent — planning completeness only (not product ship readiness)

## Parameters

| ID | Parameter | Weight | Score /10 | Contribution | Notes |
|---|---|---|---|---|---|
| P1 | Architecture clarity | 12 | 9.5 | 11.40 | Approach B locked as overnight default per owner iteration charter; still wants explicit A/B/C reply |
| P2 | Seam accuracy | 12 | 9.7 | 11.64 | EffectWorker L277, ProviderSessionManager MCP ~L518–676 + tool events ~L3137–3455, `approval_digest`, Aethel `codex.py` lockdown flags |
| P3 | Invariant preservation | 15 | 9.5 | 14.25 | Invariants mapped; eval fence fixture task; Codex-only daily |
| P4 | T3 agent-handling fidelity | 10 | 9.5 | 9.50 | Orchestrator stays pure; gates in EffectWorker + ProviderSessionManager |
| P5 | context-mode bake-in | 12 | 9.5 | 11.40 | Rejects provider plugin; algorithm port; separate DB; ELv2 |
| P6 | Task executability | 12 | 9.7 | 11.64 | Tasks 0–7 have tests/commands/seams; Task 8 still needs live wiring proof in T3 tree |
| P7 | License/risk honesty | 8 | 9.5 | 7.60 | MIT / ELv2 / trademark / not-a-sandbox |
| P8 | Measurable success | 8 | 9.5 | 7.60 | 20KB→≤2KB, isolate-status JSON, unittest CI list, p95 bench with fail-honest rule |
| P9 | Migration realism | 6 | 9.5 | 5.70 | Textual remains default until checklist 10/10; opt-in flag only |
| P10 | YAGNI / scope | 5 | 9.5 | 4.75 | Mobile/Connect/Antigravity/training/Gateway out |

**Weighted total: 95.48%**

## Verdict

**Meets ≥95% plan-quality stop line** for this planning iteration.

Residual honesty deductions already baked into scores:

1. Owner has not typed “B” yet (overnight default only).
2. No T3 package has been committed inside the Aethel git tree (sibling-checkout strategy).
3. Product implementation completion remains **far below** 95% — see below.

## Product implementation estimate (separate, updated 2026-12-15 overnight)

| Slice | Est. done |
|---|---|
| Research + design + plan | ~100% of planning track |
| Cross-stack fixtures / Python context budget / isolate-status | ~90% (live WSL proof `ok: true` still env-dependent) |
| T3 `@aethel/harness` package (admission, digest, context+FTS store, spawn, eval fence, presenter, HarnessGate) | ~90% |
| EffectWorker gate patch (assert + finish + `createAdmissionFromEnv` + settings) | ~85% (applied locally; not in T3 upstream) |
| ProviderSessionManager MCP + tool-result seams | ~70% (patched + adapters; `vp` typecheck still pending) |
| `aethelHarness.enabled` (env + overlay; contracts field deferred) | ~75% |
| Full “fastest + safest daily harness” | **~55–65%** of the product goal |

**Do not read 95.48% as “harness is 95% built.”** It means the **refactor plan** is detailed enough to execute.

## Stop conditions honored

- Planning iteration stops here (≥95% plan score).
- Next work is **execution** of Tasks 1+ (model-free), not more planning churn, unless owner picks A or C.
