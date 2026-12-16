# Pre-tool gate (Approach B′)

## Purpose

Deny large **unranged Read** tool calls before they flood the model path when `aethelHarness.enabled` / `AETHEL_HARNESS=1` is on. Uses package `decidePreTool` (`OUTPUT_CAP` from `CONTEXT_BUDGET`).

## Adapter (single entry)

`docs/superpowers/patches/t3-apps-server-aethel/PreToolGate.ts` → `apps/server/src/aethel/PreToolGate.ts` (via `setup_t3_harness.sh`).

**Consolidation:** The former duplicate `DecidePreTool.ts` adapter was removed. Use only:

- `decidePreToolIfEnabled({ name, inputBytes, ranged })` — harness-aware (preferred call shape)
- Re-exported package `decidePreTool` / `CONTEXT_BUDGET` / `PreToolDecision` for direct tests

## Preferred call site (T3)

T3 does **not** run host-side tool bodies in `ProviderSessionManager` before the provider executes them. Closest documented seams:

| Priority | File / function | Why |
|---|---|---|
| Best (future central host gate) | New pre-dispatch hook **before** provider tool execution, if T3 adds one on the host | Only place with `toolName` + estimated `inputBytes` + range flags without per-adapter forks |
| Closest today (post-tool, wrong phase) | `ProviderSessionManager.ts` turn-item ingest (~presenter region / `#region aethel-harness-presenter`) | Already Aethel-touched, but **after** tool output — too late for pre-tool deny |
| Per-driver | Provider adapter tool-permission / before-run paths (e.g. Codex/Claude `respondToRuntimeRequest` for `file-read`) | Has request kind, but byte estimates are adapter-specific and not a shared batch digest |

Until a pre-dispatch host seam exists, keep the adapter Effect-free and wrap at the Effect boundary:

```ts
import * as PreToolGate from "../aethel/PreToolGate.ts";

// #region aethel-harness-pretool
const decision = PreToolGate.decidePreToolIfEnabled({
  name: toolName,
  inputBytes: estimatedBytes,
  ranged: hasRangeArgs,
});
if (decision.action === "deny_rewrite") {
  // Return decision.reason to the model; do not run the tool.
}
// #endregion aethel-harness-pretool
```

Do **not** invent `inputBytes` from unrelated turn-item fields just to land a `.diff`.

## Model-free proof

```bash
node --experimental-strip-types --experimental-sqlite scripts/demo_pretool_gate.mjs
```

## Status

- [x] Package `decidePreTool` + tests
- [x] Single T3 adapter `PreToolGate.ts` (DecidePreTool duplicate removed)
- [x] Demo + smoke artifact check
- [ ] Live wire into a real pre-dispatch tool seam (blocked on host/adapter byte sources)
