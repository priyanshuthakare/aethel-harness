# Patch note: DigestApproval on RuntimeRequest / apply

**Target seam:** T3 `RuntimeRequest` / approval UI path that applies filesystem-mutating patches  
**Adapter:** [t3-apps-server-aethel/DigestApproval.ts](./t3-apps-server-aethel/DigestApproval.ts)  
**Logic:** `packages/aethel-harness/src/digest.ts` (`approvalDigest`, `assertApplyAllowed`)

## Intent

When `AethelHarnessSettings.isEnabled()` (or `AETHEL_HARNESS=1`):

1. Stage the proposed patch / batch object.
2. Compute `expected = approvalDigest(proposal)` (Python-compatible sorted compact JSON → SHA-256 hex).
3. Before apply, call `assertApplyAllowedIfEnabled(providedDigest, expected)`.
4. Refuse unless the provided digest is the **full** 64-hex string (no prefix match).

When the harness flag is off, `assertApplyAllowedIfEnabled` is a no-op (T3 keeps its own approval UX).

## Where to call (even if full T3 apply path is not patched yet)

Preferred call site once T3 apply wiring lands:

- Approval / apply handler that receives the user-confirmed digest for a staged change batch
  (design: `RuntimeRequest` / approval UI — map filesystem-mutating approvals to DigestApproval when Aethel mode is on).
- Immediately **before** writing files / invoking the host apply step; after staging and after the digest is shown to the owner.

Suggested shape:

```ts
import {
  approvalDigest,
  assertApplyAllowedIfEnabled,
} from "../aethel/DigestApproval.ts"

const expected = approvalDigest(stagedBatch)
assertApplyAllowedIfEnabled(userProvidedDigest, expected)
// … then apply …
```

Install adapter:

```bash
bash scripts/setup_t3_harness.sh
# copies DigestApproval.ts → apps/server/src/aethel/DigestApproval.ts
```

## Apply status

- [x] `approvalDigest` / `assertApplyAllowed` in `@aethel/harness` + golden vectors
- [x] T3 adapter `DigestApproval.ts` with harness-enabled gate (EvalFence pattern)
- [x] Model-free demo `scripts/demo_digest_apply.mjs`
- [ ] Full T3 RuntimeRequest / approval UI patch (not in this pass)
