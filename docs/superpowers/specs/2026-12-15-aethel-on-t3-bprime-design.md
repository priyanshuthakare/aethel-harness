# Aethel-on-T3 Approach B′ — T3-native sandbox + all providers

**Date:** 2026-12-15  
**Status:** Approved (owner: drop WSL gate; user-owned RuntimeMode; all T3 built-ins)

## Decision

Replace the WSL/`isolate-status` turn gate with T3’s provider-native runtime policy path. Do **not** cap `RuntimeMode` — the user switches modes in T3 as today. Allow every T3 built-in provider driver.

## Reality check

T3 has no Hermit/WSL-class OS sandbox. Isolation is per-provider via `RuntimeMode` → adapter `sandboxPolicy`. Daily safety on the T3 path is: **user RuntimeMode + provider sandbox + Aethel admission + digests + MCP/context harness**.

## Built-in drivers (allowlist)

`codex`, `claudeAgent`, `cursor`, `fx`, `opencode`, `antigravity`, `kiro`, `pi`, `muse`, `acpRegistry`

## Runtime modes (user-owned, never harness-capped)

`approval-required`, `auto-accept-edits`, `auto`, `full-access`

## Gate behavior (`assertCanStartTurn`)

When harness off → no-op (`null` lease).  
When harness on:

1. If `providerDriver` is set → must be a built-in driver (else `HarnessBlocked`)
2. If `runtimeMode` is set → must be a known `RuntimeMode` string (validation only; no preference among modes)
3. No WSL / isolate-status check
4. Reserve acting admission lease

## EffectWorker

- Resolve driver from run/`providerInstanceId` when available; otherwise pass deferred empty and only enforce admission
- Remove `createCliIsolationPort` from the turn-start path
- Keep finish lease + `createAdmissionFromEnv`

## Non-goals (this change)

- Rewiring Python Textual daily routing / WSL proofs for the Windows beta path (unchanged unless separately requested)
- Forcing a maximum RuntimeMode
