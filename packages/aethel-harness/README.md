# `@aethel/harness`

Approach B′ harness primitives for Aethel-on-T3: admission leases, approval digests, context-budget gates, MCP spawn policy, eval-fence mount checks, flag-aware tool-result presentation, and T3 built-in provider / RuntimeMode helpers (no WSL turn gate).

This package is intentionally standalone — unit tests run with Node 22 `node:test` and do not require the T3 monorepo or Node 26.

## Scripts

```bash
cd packages/aethel-harness
npm test
# equivalent: node --experimental-strip-types --test src/*.test.ts
```

## Modules

| Export | Role |
|--------|------|
| `AdmissionService` | Daily (acting:1 / editor:0) and absolute (4/4) lease reserve/finish |
| `approvalDigest` | SHA-256 of Python-compatible sorted compact JSON |
| `presentToolResult` / `decidePreTool` | Stub large tool bodies; deny unranged Read over OUTPUT_CAP |
| `ContextBudgetStore` | SQLite (+FTS5) index for large tool bodies; `present` + `search` |
| `searchContext` / `handleAethelContextToolCall` | Model-free aethel-context search over `AETHEL_CONTEXT_DB` or in-memory |
| `present` / `maybePresentTurnItemUpdated` | Flag-aware presenter; optional `store` indexes for search |
| `selectMcpServers` | Fail-closed MCP allowlist when harness is enabled |
| `assertMountPathsAllowed` / `FORBIDDEN_SUBSTRINGS` | Eval fence for worker mounts |
| `assertCanStartTurn` / `createAdmissionFromEnv` / `finishTurnLease` | Effect-free T3 turn gate (all built-ins; no WSL); process-scoped daily ledger when no DB |
| `T3_BUILT_IN_DRIVERS` / `T3_RUNTIME_MODES` | Allowlist + user-owned RuntimeMode validation |
| `resolveAethelHarnessEnabled` / `AETHEL_HARNESS_SETTING_KEY` | `aethelHarness.enabled` resolution (env + setting) |
| `CONTEXT_BUDGET` / `ADMISSION_LIMITS` | Hardcoded fixture mirrors |

Constants match `tests/fixtures/aethel_on_t3/context_budget_constants.json` and `admission_limits.json`. Digest golden vector: `tests/fixtures/aethel_on_t3/digest_vectors.json`.
