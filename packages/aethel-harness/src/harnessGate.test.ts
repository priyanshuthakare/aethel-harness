import assert from "node:assert/strict"
import test from "node:test"
import { AdmissionService } from "./admission.ts"
import { assertCanStartTurn, HarnessBlocked } from "./harnessGate.ts"

test("flag off is no-op", async () => {
  const lease = await assertCanStartTurn({
    aethelHarnessEnabled: false,
    backend: "codex",
    isolation: {
      status: async () => ({
        ok: false,
        backend: "codex",
        fingerprint: null,
        reason: "no",
      }),
    },
  })
  assert.equal(lease, null)
})

test("flag on + ok=false blocks", async () => {
  await assert.rejects(
    () =>
      assertCanStartTurn({
        aethelHarnessEnabled: true,
        backend: "codex",
        isolation: {
          status: async () => ({
            ok: false,
            backend: "codex",
            fingerprint: null,
            reason: "missing proof",
          }),
        },
      }),
    (err: unknown) => err instanceof HarnessBlocked && err.reason === "missing proof",
  )
})

test("flag on + ok=true reserves acting lease", async () => {
  const admission = AdmissionService.daily()
  const lease = await assertCanStartTurn({
    aethelHarnessEnabled: true,
    backend: "codex",
    admission,
    isolation: {
      status: async () => ({
        ok: true,
        backend: "codex",
        fingerprint: "abc",
        reason: "verified",
      }),
    },
  })
  assert.ok(lease)
  assert.equal(lease.role, "acting")
  admission.finish(lease.id, "completed")
})
