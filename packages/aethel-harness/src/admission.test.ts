import assert from "node:assert/strict"
import { mkdtempSync } from "node:fs"
import { tmpdir } from "node:os"
import { join } from "node:path"
import { test } from "node:test"
import { AdmissionService } from "./admission.ts"

test("daily policy allows one acting and zero editor", () => {
  const gate = AdmissionService.daily()
  const lease = gate.reserve("acting")
  assert.equal(lease.role, "acting")
  assert.match(lease.id, /^[0-9a-f]{32}$/)
  assert.throws(() => gate.reserve("editor"), /editor/i)
})

test("daily policy rejects a second acting reserve while first is active", () => {
  const gate = AdmissionService.daily()
  gate.reserve("acting")
  assert.throws(() => gate.reserve("acting"), /slot|active|exhausted|budget/i)
})

test("finish releases the slot so another acting reserve can proceed on daily policy", () => {
  const gate = AdmissionService.daily()
  const lease = gate.reserve("acting")
  gate.finish(lease.id, "completed")
  const second = gate.reserve("acting")
  assert.equal(second.role, "acting")
})

test("absolute create enforces acting:4 editor:4 caps", () => {
  const gate = AdmissionService.create({ acting: 4, editor: 4 })
  for (let i = 0; i < 4; i++) {
    const lease = gate.reserve("acting")
    gate.finish(lease.id, "completed")
  }
  assert.throws(() => gate.reserve("acting"), /exhausted|budget/i)

  const editors = AdmissionService.create({ acting: 4, editor: 4 })
  for (let i = 0; i < 4; i++) {
    const lease = editors.reserve("editor")
    editors.finish(lease.id, "failed")
  }
  assert.throws(() => editors.reserve("editor"), /exhausted|budget/i)
})

test("create rejects caps above absolute limits", () => {
  assert.throws(() => AdmissionService.create({ acting: 5, editor: 0 }), /limit|cap/i)
})

test("openDaily shares ledger across instances on the same sqlite file", () => {
  const dir = mkdtempSync(join(tmpdir(), "aethel-admit-"))
  const db = join(dir, "admissions.sqlite")
  const a = AdmissionService.openDaily(db)
  const lease = a.reserve("acting")
  const b = AdmissionService.openDaily(db)
  assert.throws(() => b.reserve("acting"), /slot|active|exhausted|budget/i)
  b.finish(lease.id, "completed")
  const afterFinish = AdmissionService.openDaily(db).reserve("acting")
  assert.equal(afterFinish.role, "acting")
})
