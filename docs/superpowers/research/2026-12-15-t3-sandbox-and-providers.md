# T3 Code: native sandboxing & provider drivers

**Date:** 2026-12-15  
**Source tree:** `/tmp/research/t3code`  
**Purpose:** Approach B harness — what replaces Aethel’s WSL `isolate-status` gate if we lean on T3’s provider-native sandbox / permission model.

---

## Verdict

T3 Code is **not** an OS sandbox. There is **no** `SecureRuntime`, no first-party `bwrap` launcher, and no Hermit/WSL proof layer inside the monorepo. Agent isolation is **provider-native**: `RuntimeMode` → adapter `sandboxPolicy` / permission modes → Codex bubblewrap / Cursor `cursorsandbox` / Claude permission modes / ACP client policy.

Aethel’s WSL `isolate-status` gate should be replaced by a harness check on **T3 runtime-policy + provider sandbox posture** (and keep admission), not by re-proving WSL/Hermit fingerprints.

---

## 1. How “sandboxing” works in T3

### 1.1 Explicit non-sandbox environment model

| File | Lines | Symbol / claim |
|---|---|---|
| `/tmp/research/t3code/SECURITY.md` | 16–22 | Environment “is not a sandbox”; full-scope ≈ shell as OS user |
| `/tmp/research/t3code/docs/internals/03_providers.md` | 42–50 | Declare only natively enforced permission modes; never fake them |
| `/tmp/research/t3code/docs/user/permission-modes.md` | 1–42 | Supervised / Auto-accept edits / Auto / Full access UX |

### 1.2 Core types

| File | Lines | Names |
|---|---|---|
| `packages/contracts/src/providerPolicy.ts` | 10–32 | `ProviderApprovalPolicy`, `ProviderSandboxMode` (`read-only` \| `workspace-write` \| `danger-full-access`), `RuntimeMode` (`approval-required` \| `auto-accept-edits` \| `auto` \| `full-access`) |
| `packages/provider-core/src/server/ProviderAdapter.ts` | 65–78 | `ProviderAdapterRuntimePolicy` (`runtimeMode`, `interactionMode`, `cwd`, optional `approvalPolicy` / `sandboxPolicy` / `maxRuntimeMode` / `workspace`) |
| `packages/contracts/src/server.ts` | 181–207 | `ProviderRuntimeModeLimit`, `ProviderRuntimeModeLimitsResult` |
| `packages/contracts/src/providerInstance.ts` | 17–18 | `ProviderDriverKind` — branded slug, **not** a closed enum |

### 1.3 Policy resolution (before a turn opens a session)

| File | Lines | Function |
|---|---|---|
| `apps/server/src/orchestration-v2/RuntimePolicy.ts` | 83–92 | `providerRuntimeMode` — unsupported modes fall back to `"approval-required"` |
| `apps/server/src/orchestration-v2/RuntimePolicy.ts` | 132–208 | `layerFromProjectStore` / `RuntimePolicyV2.resolve` — cwd, ceiling, workspace folders |
| `apps/server/src/orchestration-v2/ProviderTurnStartService.ts` | 1410–1534 | Resolves `RuntimePolicyV2`, then `providerSessions.open({ runtimePolicy })` |

### 1.4 Provider mappings (the real sandbox)

**Codex** — maps `RuntimeMode` → Codex App Server `sandboxPolicy` + approval policy:

| File | Lines | Function |
|---|---|---|
| `apps/server/src/orchestration-v2/Adapters/CodexAdapter.ts` | 909–984 | `codexRuntimeModeTurnDefaults`, `codexTurnPermissions` |
| same | 992–1007 | `codexLoadPermissions` (resume: non–full-access → `"read-only"`) |
| same | 1036–1121 | `buildCodexTurnStartParams` — embeds `sandboxPolicy` on turn start |

Mode → Codex policy (from `codexRuntimeModeTurnDefaults`):

| RuntimeMode | sandboxPolicy.type | approvalPolicy |
|---|---|---|
| `approval-required` | `readOnly` | `untrusted` |
| `auto-accept-edits` | `workspaceWrite` | `on-request` |
| `auto` | `workspaceWrite` | `on-request` + `auto_review` |
| `full-access` | `dangerFullAccess` | granular (sandbox_approval false) |

Codex itself uses **bubblewrap** (OS PATH or bundled). T3 only surfaces that via Codex `configWarning` frames in fixtures (e.g. `apps/server/testkit/fixtures/simple/codex_transcript.ndjson`). T3 does **not** install or prove bwrap.

**Grok Build (`cursor`)** — Cursor SDK sandbox:

| File | Lines | Function |
|---|---|---|
| `packages/provider-cursor/src/server/adapter.ts` | 188–216 | `cursorRuntimeAgentPolicy` → `{ autoReview, sandboxEnabled }` |
| same | ~370 | passes `sandboxOptions: { enabled }` into SDK |
| `packages/provider-cursor/src/server/CursorAgentSdk.ts` | 571–658 | `primeCursorSandboxSupport` — primes `cursorsandbox` before Full access / unsandboxed runs |
| `packages/provider-cursor/src/server/textGeneration.ts` | 52–58, 239–244 | fails without sandbox / rejects ambient `~/.cursor/sandbox.json` for text gen |

**Claude** — permission modes + optional read-only tool allowlist:

| File | Lines | Function |
|---|---|---|
| `apps/server/src/orchestration-v2/Adapters/ClaudeAdapter.ts` | 4265–4379 | `permissionModeForClaudeRuntimePolicy`, `claudeRuntimeQueryPolicyForRuntimePolicy` |
| `apps/server/src/provider/Drivers/ClaudeDriver.ts` | 540–556 | `runtimeModeLimitsForCwd` (Auto disabled by Claude settings) |

**ACP family** (fx, kiro, muse, antigravity, acpRegistry):

| File | Lines | Function |
|---|---|---|
| `packages/provider-acp/src/server/clientPolicy.ts` | 200–299 | Interprets `sandboxPolicy.type` (`readOnly` / `workspaceWrite` / `dangerFullAccess` / `externalSandbox`) for allow/deny/ask |

### 1.5 Other “sandbox” uses (not agent OS isolation)

| File | Lines | What |
|---|---|---|
| `apps/server/src/preview/PreviewBrowserHost.ts` | 132–146 | Chromium userns / AppArmor for HTML preview browser |
| `docs/internals/01_architecture.md` | 67–71 | Desktop **process** isolation for native modules |
| `docs/user/html-renders.md` | — | iframe / content sandbox for renders |

### 1.6 Seam where turn/start should check sandbox readiness

Ordered call chain:

1. **Orchestrator** enqueues `provider-turn.start` (`EffectOutbox` / `Orchestrator.ts`).
2. **`EffectWorker.ts` `case "provider-turn.start"`** (≈279–335) — **current Aethel harness gate** (`HarnessGate.assertCanStartTurn` → Python `isolate-status`).
3. **`ProviderTurnStartService`** resolves `RuntimePolicyV2` (≈1410) and opens the provider session with that policy (≈1515–1520).
4. **Adapter turn start** applies provider-native sandbox (`codexTurnPermissions`, `cursorRuntimeAgentPolicy`, Claude/ACP policy).

There is **no** existing T3 preflight equivalent to Aethel’s verified WSL proof fingerprint. Closest hooks:

- Cursor `primeCursorSandboxSupport` (lazy, process-cached)
- Claude `runtimeModeLimitsForCwd` (settings-based mode limits, not OS sandbox)
- `ProviderRegistry.runtimeModeLimits` (`apps/server/src/provider/ProviderRegistry.ts` ≈1502–1509)

---

## 2. Provider drivers / backends

### 2.1 First-class in `apps/server` (`BUILT_IN_DRIVERS`)

Source: `apps/server/src/provider/builtInDrivers.ts` **31–42**.

| # | `ProviderDriverKind` | Display | Package / driver module |
|---|---|---|---|
| 1 | `codex` | Codex | `apps/server/.../Drivers/CodexDriver.ts` |
| 2 | `claudeAgent` | Claude | `apps/server/.../Drivers/ClaudeDriver.ts` |
| 3 | `cursor` | Grok Build | `packages/provider-cursor` |
| 4 | `fx` | fx | `packages/provider-fx` |
| 5 | `opencode` | OpenCode | `packages/provider-opencode` |
| 6 | `antigravity` | Antigravity | `apps/server/.../Drivers/AntigravityDriver.ts` |
| 7 | `kiro` | Kiro | `packages/provider-kiro` |
| 8 | `pi` | Pi | `packages/provider-pi` |
| 9 | `muse` | Muse Code | `packages/provider-muse` |
| 10 | `acpRegistry` | ACP Registry | `packages/provider-acp-registry` |

Registration path:

1. `BUILT_IN_DRIVERS` listed in `builtInDrivers.ts`
2. `ProviderInstanceRegistryHydration.ts` (≈60–65, ≈203) seeds default instances + `makeProviderInstanceRegistry({ drivers: BUILT_IN_DRIVERS })`
3. Client labels: `packages/client-runtime/src/providerClients.ts` **50–80**
4. Display names / defaults: `packages/contracts/src/model.ts` **129–220**

Usage readers subset: `BUILT_IN_USAGE_DRIVERS` in same file **54–64** (Claude, Codex, Pi, OpenCode, Muse, Antigravity, Cursor — not fx/kiro/acpRegistry).

### 2.2 Related / non–first-class kinds

| Kind | Role |
|---|---|
| `grok` | Legacy display alias “Grok Build (legacy ACP)” in `PROVIDER_DISPLAY_NAMES` |
| `claude` / `claudeCode` | Appear in tests / older fixtures; daily driver is `claudeAgent` |
| test-only | `nativeCli`, `replay`, `ollama`, `fake`, etc. |

### 2.3 Declared `supportedRuntimeModes` (when set)

| Driver | Modes | Source |
|---|---|---|
| Codex / Claude / Cursor | *(omit → all modes accepted)* | `CODEX_PRESENTATION` / `CLAUDE_PRESENTATION` / `CURSOR_PRESENTATION` omit the field |
| OpenCode | all four | `packages/provider-opencode/src/server/status.ts:906` |
| Pi | approval / auto-accept / full-access (no auto) | `packages/provider-pi/src/server/status.ts:62` |
| Muse | approval / auto / full-access | `packages/provider-muse/src/server/status.ts:35` |
| Kiro | approval / full-access | `KIRO_SUPPORTED_RUNTIME_MODES` in `provider-kiro/.../acpSupport.ts:58–61` |
| fx | approval / auto (+ full-access if CLI advertises) | `FX_SUPPORTED_RUNTIME_MODES` in `provider-fx/.../acpSupport.ts:73–76` |
| Antigravity | without Auto, or all four if session advertises Auto | `AntigravityProvider.ts:274–288` |

---

## 3. What replaces Aethel’s WSL `isolate-status` gate

### Current Aethel gate

| File | Lines | Behavior |
|---|---|---|
| `packages/aethel-harness/src/harnessGate.ts` (T3 + Aethel copies) | 134–155 | `assertCanStartTurn`: Codex-only; `isolation.status(backend)` must `ok`; then `admission.reserve("acting")` |
| same | 81–128 | `createCliIsolationPort` → `python3 -m aethel --json isolate-status` |
| `/workspace/src/aethel/isolate_status.py` | 11–59 | Reads `.aethel/security/wsl-codex.json`; verifies fingerprint |
| `apps/server/src/orchestration-v2/EffectWorker.ts` | 279–335 | Wired on `provider-turn.start` |

### Recommended Approach B harness changes

1. **Drop WSL proof** as the daily gate: remove / stop calling `createCliIsolationPort` and Python `isolate-status` from `EffectWorker`.
2. **Gate on T3 sandbox posture** instead, still inside `assertCanStartTurn` (or a renamed `assertSandboxReady`):
   - Require harness-on turns to use a non–`full-access` `RuntimeMode` **or** require an explicit digest/managed ceiling when Full access is allowed.
   - For Codex: treat mapped `sandboxPolicy.type !== "dangerFullAccess"` as the restricted posture (same table as `codexRuntimeModeTurnDefaults`).
   - For Cursor: require `cursorRuntimeAgentPolicy(...).sandboxEnabled === true` when restricted; optionally fail closed if Windows + no filesystem sandbox (already warned in adapter).
   - For Claude/ACP: require native enforcement path (`runtimePolicy.enforcement: "native"`) and refuse modes the snapshot does not list in `supportedRuntimeModes`.
   - Optional hard checks: Cursor `cursorsandbox` presence / Codex bwrap warning — only if product wants OS-tool readiness, not just policy mapping.
3. **Allow all T3 first-class providers**: delete `backend !== "codex"` in `assertCanStartTurn`; pass the turn’s real `ProviderDriverKind` / instance id from `EffectWorker` / `ProviderTurnStartService`.
4. **Keep** `AdmissionService` reserve/finish and digest apply unchanged.
5. **Do not claim** T3 provides Aethel-class Hermit/WSL isolation; document that daily safety is **provider-native sandbox + admission + digests + managed policy ceiling**.

### Suggested replacement port shape

```ts
type T3SandboxStatus = {
  ok: boolean
  driver: string
  runtimeMode: RuntimeMode
  sandboxKind: "readOnly" | "workspaceWrite" | "dangerFullAccess" | "sdk" | "permission-mode" | "none"
  reason: string
}
```

Implement against already-resolved `ProviderAdapterRuntimePolicy` at the EffectWorker / TurnStart seam (after `RuntimePolicyV2.resolve`, before or wrapping `startRun`), rather than shelling out to Python proofs.

---

## 4. Search negatives (important)

No matches in first-party T3 packages/apps (excluding `.repos`, fixtures, Cursor SDK binary name) for:

- `SecureRuntime`
- first-party `bwrap` / `bubblewrap` launcher
- Aethel/Hermit/WSL isolation proofs

Bubblewrap appears only as **Codex-emitted** `configWarning` text in replay fixtures; `cursorsandbox` appears in Cursor SDK packaging / priming comments.
