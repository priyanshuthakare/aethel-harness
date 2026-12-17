import assert from "node:assert/strict"
import { mkdtempSync, rmSync } from "node:fs"
import { tmpdir } from "node:os"
import { join } from "node:path"
import { test } from "node:test"
import { AdmissionService } from "./admission.ts"
import {
  assertCanStartTurn,
  createAdmissionFromEnv,
  finishTurnLease,
  HarnessBlocked,
  isAethelHarnessEnabled,
  resetProcessScopedAdmissionForTests,
  type IsolationStatusPort,
} from "./harnessGate.ts"

function port(ok: boolean, reason = "no"): IsolationStatusPort {
  return {
    status: async (backend) => ({
      ok,
      backend,
      fingerprint: ok ? "abc" : null,
      reason,
    }),
  }
}

test("flag off is no-op even when isolation would fail", async () => {
  const lease = await assertCanStartTurn({
    aethelHarnessEnabled: false,
    providerDriver: "codex",
    threadId: "t",
    runId: "r",
    isolation: port(false, "no"),
    admission: AdmissionService.daily(),
  })
  assert.equal(lease, null)
})

test("flag on ignores WSL isolation failure (Approach B′)", async () => {
  const lease = await assertCanStartTurn({
    aethelHarnessEnabled: true,
    providerDriver: "codex",
    threadId: "t",
    runId: "r",
    isolation: port(false, "proof missing"),
    admission: AdmissionService.daily(),
  })
  assert.ok(lease)
  assert.equal(lease.role, "acting")
})

test("flag on allows all T3 built-in providers", async () => {
  for (const driver of [
    "codex",
    "claudeAgent",
    "cursor",
    "fx",
    "opencode",
    "antigravity",
    "kiro",
    "pi",
    "muse",
    "acpRegistry",
  ]) {
    const lease = await assertCanStartTurn({
      aethelHarnessEnabled: true,
      providerDriver: driver,
      runtimeMode: "full-access",
      threadId: "t",
      runId: `r-${driver}`,
      admission: AdmissionService.daily(),
    })
    assert.ok(lease, driver)
  }
})

test("unknown provider driver is blocked", async () => {
  await assert.rejects(
    () =>
      assertCanStartTurn({
        aethelHarnessEnabled: true,
        providerDriver: "not-a-t3-driver",
        threadId: "t",
        runId: "r",
        admission: AdmissionService.daily(),
      }),
    (err: unknown) => {
      assert.ok(err instanceof HarnessBlocked)
      assert.match(err.reason, /built-in/i)
      return true
    },
  )
})

test("user RuntimeMode full-access is allowed (not capped)", async () => {
  const lease = await assertCanStartTurn({
    aethelHarnessEnabled: true,
    providerDriver: "cursor",
    runtimeMode: "full-access",
    threadId: "t",
    runId: "r",
    admission: AdmissionService.daily(),
  })
  assert.ok(lease)
})

test("invalid RuntimeMode string is blocked", async () => {
  await assert.rejects(
    () =>
      assertCanStartTurn({
        aethelHarnessEnabled: true,
        providerDriver: "codex",
        runtimeMode: "danger-full-access",
        threadId: "t",
        runId: "r",
        admission: AdmissionService.daily(),
      }),
    HarnessBlocked,
  )
})

test("deferred empty providerDriver still reserves lease", async () => {
  const lease = await assertCanStartTurn({
    aethelHarnessEnabled: true,
    threadId: "t",
    runId: "r",
    admission: AdmissionService.daily(),
  })
  assert.ok(lease)
})

test("isAethelHarnessEnabled accepts 1/true/yes", () => {
  assert.equal(isAethelHarnessEnabled({}), false)
  assert.equal(isAethelHarnessEnabled({ AETHEL_HARNESS: "0" }), false)
  assert.equal(isAethelHarnessEnabled({ AETHEL_HARNESS: "1" }), true)
  assert.equal(isAethelHarnessEnabled({ AETHEL_HARNESS: "true" }), true)
  assert.equal(isAethelHarnessEnabled({ AETHEL_HARNESS: "YES" }), true)
})

test("createAdmissionFromEnv memoizes process-scoped daily() without DB", () => {
  resetProcessScopedAdmissionForTests()
  try {
    const a = createAdmissionFromEnv({})
    const b = createAdmissionFromEnv({ AETHEL_ADMISSION_DB: "  " })
    assert.equal(a, b)
    const lease = a.reserve("acting")
    // One concurrent acting slot until the lease finishes.
    assert.throws(() => b.reserve("acting"), /exhausted|budget|slot|active/i)
    a.finish(lease.id, "completed")
    assert.ok(b.reserve("acting"))
  } finally {
    resetProcessScopedAdmissionForTests()
  }
})

test("createAdmissionFromEnv process singleton blocks concurrent assertCanStartTurn", async () => {
  resetProcessScopedAdmissionForTests()
  try {
    const admission = createAdmissionFromEnv({})
    const first = await assertCanStartTurn({
      aethelHarnessEnabled: true,
      providerDriver: "codex",
      threadId: "t1",
      runId: "r1",
      admission,
    })
    assert.ok(first)
    await assert.rejects(
      () =>
        assertCanStartTurn({
          aethelHarnessEnabled: true,
          providerDriver: "codex",
          threadId: "t2",
          runId: "r2",
          admission: createAdmissionFromEnv({}),
        }),
      HarnessBlocked,
    )
    finishTurnLease(admission, first, "completed")
    const second = await assertCanStartTurn({
      aethelHarnessEnabled: true,
      providerDriver: "codex",
      threadId: "t2",
      runId: "r2",
      admission: createAdmissionFromEnv({}),
    })
    assert.ok(second)
  } finally {
    resetProcessScopedAdmissionForTests()
  }
})

test("createAdmissionFromEnv shares SQLite ledger via AETHEL_ADMISSION_DB", () => {
  const dir = mkdtempSync(join(tmpdir(), "aethel-adm-"))
  const db = join(dir, "admissions.sqlite")
  try {
    const a = createAdmissionFromEnv({ AETHEL_ADMISSION_DB: db })
    const lease = a.reserve("acting")
    const b = createAdmissionFromEnv({ AETHEL_ADMISSION_DB: db })
    assert.throws(() => b.reserve("acting"), /exhausted|budget|slot|active/i)
    b.finish(lease.id, "completed")
    assert.ok(AdmissionService.openDaily(db).reserve("acting"))
  } finally {
    rmSync(dir, { recursive: true, force: true })
  }
})

test("finishTurnLease no-ops on null and finishes reserved lease", async () => {
  const admission = AdmissionService.daily()
  finishTurnLease(admission, null, "completed")
  const lease = await assertCanStartTurn({
    aethelHarnessEnabled: true,
    providerDriver: "codex",
    threadId: "t",
    runId: "r",
    admission,
  })
  assert.ok(lease)
  finishTurnLease(admission, lease, "completed")
  const again = await assertCanStartTurn({
    aethelHarnessEnabled: true,
    providerDriver: "codex",
    threadId: "t2",
    runId: "r2",
    admission,
  })
  assert.ok(again)
})
