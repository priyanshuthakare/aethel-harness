# `@aethel/harness`

Approach B harness primitives for Aethel-on-T3: admission leases, approval digests, context-budget gates, and MCP spawn policy.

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
| `selectMcpServers` | Fail-closed MCP allowlist when harness is enabled |
| `assertCanStartTurn` / `HarnessBlocked` | Effect-free T3 turn gate (no-op when `AETHEL_HARNESS` off) |
| `CONTEXT_BUDGET` / `ADMISSION_LIMITS` | Hardcoded fixture mirrors |

Constants match `tests/fixtures/aethel_on_t3/context_budget_constants.json` and `admission_limits.json`. Digest golden vector: `tests/fixtures/aethel_on_t3/digest_vectors.json`.
