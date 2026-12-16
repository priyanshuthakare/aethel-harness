# Approach B′ product scorecard — overnight finish (2026-12-15)

**Scorer:** overnight worker (model-free only)  
**Base tip scored:** `cursor/aethel-on-t3-plan-a8a1` (MCP launch inject + local `pnpm check`)  
**Smoke evidence:** `bash scripts/smoke_harness_preview.sh` → **fail=0** (Python 179 tests + TS harness + all demos + patch artifacts + stdio MCP + MCP launch policy)  
**Local vendor proof:** EffectWorker + PSM MCP launch filter/inject + presenter + EvalFence regions present; `pnpm check` **exit 0** after relinking the worktree harness package and T3-linting adapters  
**Headless T3:** `t3 serve` listened on `127.0.0.1:18765`; `t3 project add` created a project with zero model sessions. HTTP `/` is 503 without a web static dir.  
**Not scored:** live model turns, live T3 desktop multi-provider turns

This is a **product** score, not a plan-quality score. Do not confuse with [2026-12-15-plan-score.md](2026-12-15-plan-score.md) (~95% planning completeness).

## Exact wake

```bash
bash scripts/smoke_harness_preview.sh
```

## What's shippable model-free now

| Surface | Evidence | Honesty note |
|---|---|---|
| **HarnessGate** — no WSL turn-start gate; all T3 built-ins; RuntimeMode validation only (user-owned) | `harnessGate.ts` + `demo_harness_gate_block.mjs` + smoke | Unknown drivers blocked; full-access mode allowed |
| **Providers module** — `T3_BUILT_IN_DRIVERS` / `T3_RUNTIME_MODES` | `providers.ts` + unit tests | Allowlist is complete for T3 built-ins listed in B′ design |
| **Admission singleton** — process-scoped daily ledger when `AETHEL_ADMISSION_DB` unset; DB path when set | `createAdmissionFromEnv` + gate tests | Spans turns in-process; not a durable multi-process ledger unless DB set |
| **Digests** — `approvalDigest` / `assertApplyAllowed` + T3 `DigestApproval` adapter + demo | package + `DigestApproval.ts` + `demo_digest_apply.mjs` | Adapter + refuse/allow demo ship; **full RuntimeRequest / apply UI patch still open** |
| **PreToolGate** — `decidePreTool` + adapter + demo | `PreToolGate.ts` + `demo_pretool_gate.mjs` (`DecidePreTool.ts` consolidated away) | Model-free deny path proven; **live ProviderSessionManager tool-dispatch wire still open** |
| **EvalFence** — cwd fence + ProviderSessionManager.open call-site diff | `eval-fence-provider-session.diff` + setup flag | Diff/adapters ship; applied only when `AETHEL_APPLY_EVAL_FENCE_PATCH=1` on a local vendor checkout |
| **MCP policy + tool-result presenter** | `McpPolicy.ts` / `ToolResultPresenter.ts` + PSM patch | Launch list is `tools.servers`; harness-on filters unmanaged servers and injects `aethel-context` |
| **Context FTS / search** — store, presenter optional store, `searchContext`, CLI, demo, **stdio MCP server** | `aethelContextSearch.ts` + `aethel_context_mcp_server.mjs` + `demo_mcp_launch_policy.mjs` | Package/CLI/stdio MCP + launch inject ship; **live provider `tools/list`** still needs a desktop/provider session |
| **EffectWorker turn-start patch** — assert + finish lease; no isolate-status | `effectworker-provider-turn-start.diff` | Local apply via setup flag; not upstreamed into T3 |
| **Adapters under** `docs/superpowers/patches/t3-apps-server-aethel/` | Copied by `setup_t3_harness.sh` | Vendor tree is gitignored; local-only |
| **Demos + smoke** | gate, context store, pretool, digest apply, context search | All green in wake smoke |
| **Parity checklist** | [t3-parity.md](../checklists/t3-parity.md) | **10/10** listed model-free items |

## What's blocked

| Blocker | Why it still blocks “full product” |
|---|---|
| **Live T3 desktop multi-provider turns** | Headless server + project add passed; no verified harness-on turn across built-in providers |
| **Live provider `tools/list` for `aethel-context`** | Launch inject is model-free proven; a provider session has not yet listed the tool |
| **PreToolGate live PSM wire** | Still open — decide path is demo-proven, not hooked into ProviderSessionManager tool dispatch |
| **Digest apply UI / RuntimeRequest seam** | Adapter + model-free demo done; **no safe RuntimeRequest call-site** (respond has decision/feedback only). `AETHEL_APPLY_DIGEST_PATCH=1` fails closed intentionally |
| **EvalFence / presenter / MCP filter live behavior** | Patches exist and apply locally with flags; not proven in a live T3 process beyond model-free artifacts |

No live models in this pass. Do not treat adapters-on-disk as live T3 product wiring.

## Completeness estimates (honest)

| Scope | Est. | How to read it |
|---|---|---|
| **Model-free product** (package APIs, adapters, diffs, demos, smoke, parity 10/10, stdio MCP, launch inject) | **~95%** | Remaining ~5% is PreTool live PSM dispatch + digest RuntimeRequest fields + live provider `tools/list` |
| **Full B′ product** (above + live desktop multi-provider + clean local `vp check`) | **~78%** | Local `pnpm check` passed; live multi-provider turns remain |

Breakdown used for the model-free ~95%:

| Slice | Weight | Done | Contribution |
|---|---|---|---|
| Gate + providers + RuntimeMode policy | 20 | 100% | 20 |
| Admission singleton / ledger API | 10 | 100% | 10 |
| Digests package + adapter + demo | 12 | 85% | 10.2 |
| PreTool package + adapter + demo | 10 | 80% | 8.0 |
| EvalFence + MCP launch policy + presenter patches | 15 | 95% | 14.25 |
| Context store / search / presenter / **stdio MCP + inject** | 12 | 98% | 11.76 |
| EffectWorker gate patch + setup | 8 | 95% | 7.6 |
| Smoke / demos / parity / docs wake path | 13 | 100% | 13 |
| **Weighted** | **100** | | **~94.8 → ~95%** |

Haircut remaining: PreTool/digest live wires and live provider `tools/list`.

Full-product ~78% starts from model-free ~95% and discounts live desktop multi-provider verification (~17 pts). Local `pnpm check` is no longer discounted.

## Verdict

**Approach B′ is a real model-free preview**, wakeable with one command, with parity 10/10, green smoke, local T3 `pnpm check` green, and a headless T3 server that accepted a project. It is **not** a finished daily T3 product: desktop multi-provider turns, live provider `tools/list`, and PreTool/digest live wires remain open.

**Hard blocker for the owner:** live T3 desktop multi-provider exercise. PreTool still has no host pre-dispatch seam; digest apply still lacks RuntimeRequest digest fields.

**Default UI stays** `aethel` / Textual until the live desktop block clears. T3 harness path remains opt-in (`AETHEL_HARNESS=1` / `aethelHarness.enabled`).

## Pointers

- Status: [EXECUTION_STATUS.md](../EXECUTION_STATUS.md)
- Wake notes: [OVERNIGHT_PREVIEW.md](../OVERNIGHT_PREVIEW.md)
- Plan: [plans/2026-12-15-aethel-on-t3-bprime.md](../plans/2026-12-15-aethel-on-t3-bprime.md)
- Spec: [specs/2026-12-15-aethel-on-t3-bprime-design.md](../specs/2026-12-15-aethel-on-t3-bprime-design.md)
