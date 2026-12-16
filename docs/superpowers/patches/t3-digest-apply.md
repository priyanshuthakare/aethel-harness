# Patch note: DigestApproval on RuntimeRequest / apply

**Target seam (investigated):** T3 `RuntimeRequestService.respond` →
`ProviderSessionManager` session `respondToRuntimeRequest` (~L3088) → adapter
`respondToRuntimeRequest`  
**Adapter:** [t3-apps-server-aethel/DigestApproval.ts](./t3-apps-server-aethel/DigestApproval.ts)  
**Logic:** `packages/aethel-harness/src/digest.ts` (`approvalDigest`, `assertApplyAllowed`)  
**Setup flag:** `AETHEL_APPLY_DIGEST_PATCH=1` — **fail-closed** (no operational `.diff` yet)

## Intent

When `AethelHarnessSettings.isEnabled()` (or `AETHEL_HARNESS=1`):

1. Stage the proposed patch / batch object.
2. Compute `expected = approvalDigest(proposal)` (Python-compatible sorted compact JSON → SHA-256 hex).
3. Before apply, call `assertApplyAllowedIfEnabled(providedDigest, expected)`.
4. Refuse unless the provided digest is the **full** 64-hex string (no prefix match).

When the harness flag is off, `assertApplyAllowedIfEnabled` is a no-op (T3 keeps its own approval UX).

## Call-site investigation (model-free, pinned T3 tree)

| Site | File / function | What is available | Digest-safe? |
|---|---|---|---|
| Prefer | `apps/server/src/orchestration-v2/RuntimeRequestService.ts` → `RuntimeRequestServiceV2.respond` (~L78–123) | `threadId`, `requestId`, `decision?`, `feedback?`, `answers?`; loads `OrchestrationV2RuntimeRequest` via `projections.getRuntimeRequest` | **No** — request schema has no staged batch / `expected` digest; respond input has no `userProvidedDigest` |
| Forward | `ProviderSessionManager.ts` session runtime `respondToRuntimeRequest` (~L3088–3095) | Forwards the same `{ requestId, decision?, feedback?, answers? }` to the provider adapter | **No** — still no digest pair |
| Related UI item | `OrchestrationV2` turn item `type: "file_change"` / `approval_request` with `requestKind: "file-change"` (`packages/contracts`) | Diff / prompt metadata for display; approval is accept/decline | **Not enough** — hashing display fields and auto-comparing would invent a digest protocol T3 UI does not collect |

**Conclusion:** There is **no safe model-free call-site** for `assertApplyAllowedIfEnabled` without inventing `userProvidedDigest` / `expected` sources. Shipping a `digest-approval-runtime-request.diff` that fabricates those values would be a false gate. Do not apply a RuntimeRequest digest patch until T3 (or Aethel UI) stages a batch, computes `expected`, and the owner supplies the full 64-hex digest on apply.

Suggested future shape (only after those fields exist):

```ts
import {
  approvalDigest,
  assertApplyAllowedIfEnabled,
} from "../aethel/DigestApproval.ts"

// #region aethel-harness-digest
const expected = approvalDigest(stagedBatch)
assertApplyAllowedIfEnabled(userProvidedDigest, expected)
// #endregion aethel-harness-digest
// … then apply …
```

Install adapter (always copied; patch apply remains blocked):

```bash
bash scripts/setup_t3_harness.sh
# copies DigestApproval.ts → apps/server/src/aethel/DigestApproval.ts
# AETHEL_APPLY_DIGEST_PATCH=1 → exits non-zero until a real call-site lands
```

## Apply status

- [x] `approvalDigest` / `assertApplyAllowed` in `@aethel/harness` + golden vectors
- [x] T3 adapter `DigestApproval.ts` with harness-enabled gate (EvalFence pattern)
- [x] Model-free demo `scripts/demo_digest_apply.mjs`
- [x] Exact investigated sites documented (`RuntimeRequestService.respond`, PSM ~L3088)
- [x] `AETHEL_APPLY_DIGEST_PATCH=1` wired fail-closed in `setup_t3_harness.sh`
- [ ] Full T3 RuntimeRequest / approval UI patch (blocked: no digest pair on respond)
