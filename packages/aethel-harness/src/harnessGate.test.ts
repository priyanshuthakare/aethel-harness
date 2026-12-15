import assert from "node:assert/strict"
import { mkdtempSync, rmSync } from "node:fs"
import { tmpdir } from "node:os"
import { dirname, join } from "node:path"
import { fileURLToPath } from "node:url"
import { test } from "node:test"
import { AdmissionService } from "./admission.ts"
import {
  assertCanStartTurn,
  createAdmissionFromEnv,
  createCliIsolationPort,
  finishTurnLease,
  HarnessBlocked,
  isAethelHarnessEnabled,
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
    backend: "codex",
    threadId: "t",
    runId: "r",
    isolation: port(false, "no"),
    admission: AdmissionService.daily(),
  })
  assert.equal(lease, null)
})

test("flag on + ok=false blocks with isolation reason", async () => {
  await assert.rejects(
    () =>
      assertCanStartTurn({
        aethelHarnessEnabled: true,
        backend: "codex",
        threadId: "t",
        runId: "r",
        isolation: port(false, "proof missing"),
        admission: AdmissionService.daily(),
      }),
    (err: unknown) => {
      assert.ok(err instanceof HarnessBlocked)
      assert.equal(err.reason, "proof missing")
      return true
    },
  )
})

test("flag on + ok=true reserves acting lease", async () => {
  const admission = AdmissionService.daily()
  const lease = await assertCanStartTurn({
    aethelHarnessEnabled: true,
    backend: "codex",
    threadId: "t",
    runId: "r",
    isolation: port(true, "verified"),
    admission,
  })
  assert.ok(lease)
  assert.equal(lease.role, "acting")
  assert.match(lease.id, /^[0-9a-f]{32}$/)
})

test("non-codex backend blocked even when isolation ok", async () => {
  await assert.rejects(
    () =>
      assertCanStartTurn({
        aethelHarnessEnabled: true,
        backend: "opencode",
        threadId: "t",
        runId: "r",
        isolation: port(true, "verified"),
        admission: AdmissionService.daily(),
      }),
    (err: unknown) => {
      assert.ok(err instanceof HarnessBlocked)
      assert.match(err.reason, /codex/i)
      return true
    },
  )
})

test("createCliIsolationPort + missing proof blocks assertCanStartTurn", async () => {
  const root = join(dirname(fileURLToPath(import.meta.url)), "../../..")
  const isolation = createCliIsolationPort({
    command: "python3",
    argsPrefix: ["-m", "aethel"],
    cwd: root,
    env: {
      ...process.env,
      PYTHONPATH: [root, process.env.PYTHONPATH ?? ""].filter(Boolean).join(":"),
    },
    proofPath: join(root, ".aethel", "missing-proof-for-cli-test.json"),
  })
  await assert.rejects(
    () =>
      assertCanStartTurn({
        aethelHarnessEnabled: true,
        backend: "codex",
        threadId: "t",
        runId: "r",
        isolation,
        admission: AdmissionService.daily(),
      }),
    HarnessBlocked,
  )
})

test("isAethelHarnessEnabled accepts 1/true/yes", () => {
  assert.equal(isAethelHarnessEnabled({}), false)
  assert.equal(isAethelHarnessEnabled({ AETHEL_HARNESS: "0" }), false)
  assert.equal(isAethelHarnessEnabled({ AETHEL_HARNESS: "1" }), true)
  assert.equal(isAethelHarnessEnabled({ AETHEL_HARNESS: "true" }), true)
  assert.equal(isAethelHarnessEnabled({ AETHEL_HARNESS: "YES" }), true)
})

test("createAdmissionFromEnv uses daily() without AETHEL_ADMISSION_DB", () => {
  const a = createAdmissionFromEnv({})
  const b = createAdmissionFromEnv({ AETHEL_ADMISSION_DB: "  " })
  a.reserve("acting")
  // Separate in-memory ledgers — second instance still has budget.
  assert.doesNotThrow(() => b.reserve("acting"))
})

test("createAdmissionFromEnv shares SQLite ledger via AETHEL_ADMISSION_DB", () => {
  const dir = mkdtempSync(join(tmpdir(), "aethel-adm-"))
  const db = join(dir, "admissions.sqlite")
  try {
    const a = createAdmissionFromEnv({ AETHEL_ADMISSION_DB: db })
    a.reserve("acting")
    const b = createAdmissionFromEnv({ AETHEL_ADMISSION_DB: db })
    assert.throws(() => b.reserve("acting"), /exhausted|budget/i)
  } finally {
    rmSync(dir, { recursive: true, force: true })
  }
})

test("finishTurnLease no-ops on null and finishes reserved lease", async () => {
  const admission = AdmissionService.daily()
  finishTurnLease(admission, null, "completed")
  const lease = await assertCanStartTurn({
    aethelHarnessEnabled: true,
    backend: "codex",
    threadId: "t",
    runId: "r",
    isolation: port(true, "verified"),
    admission,
  })
  assert.ok(lease)
  finishTurnLease(admission, lease, "completed")
  // Daily cap is 1 acting — after finish, a new reserve should work again only if
  // AdmissionService counts completed leases toward the cap. Mirror SessionGate:
  // issued count includes finished; daily still blocks a second reserve.
  await assert.rejects(
    () =>
      assertCanStartTurn({
        aethelHarnessEnabled: true,
        backend: "codex",
        threadId: "t2",
        runId: "r2",
        isolation: port(true, "verified"),
        admission,
      }),
    HarnessBlocked,
  )
})
