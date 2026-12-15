# Pre-tool gate (Approach B′)

## Purpose

Deny large **unranged Read** tool calls before they flood the model path when `aethelHarness.enabled` / `AETHEL_HARNESS=1` is on. Uses package `decidePreTool` (`OUTPUT_CAP` from `CONTEXT_BUDGET`).

## Adapter

`docs/superpowers/patches/t3-apps-server-aethel/PreToolGate.ts` → `apps/server/src/aethel/PreToolGate.ts` (via `setup_t3_harness.sh`).

## Call site (T3)

Prefer ProviderSessionManager / ProviderHost **before** dispatching a tool:

```ts
import * as PreToolGate from "../aethel/PreToolGate.ts";

const decision = PreToolGate.decidePreToolIfEnabled({
  name: toolName,
  inputBytes: estimatedBytes,
  ranged: hasRangeArgs,
});
if (decision.action === "deny_rewrite") {
  // Return decision.reason to the model; do not run the tool.
}
```

Exact file/line depends on T3 tool-dispatch layout; keep the adapter Effect-free and wrap at the Effect boundary if needed.

## Model-free proof

```bash
node --experimental-strip-types --experimental-sqlite scripts/demo_pretool_gate.mjs
```

## Status

- [x] Package `decidePreTool` + tests
- [x] T3 adapter + demo + smoke artifact check
- [ ] Live wire into ProviderSessionManager tool-dispatch (desktop / vendor apply)
