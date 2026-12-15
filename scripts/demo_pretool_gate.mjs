#!/usr/bin/env node
/**
 * Model-free demo: unranged Read over OUTPUT_CAP is deny_rewrite.
 */
import assert from "node:assert/strict"
import { dirname, join } from "node:path"
import { fileURLToPath } from "node:url"
import { CONTEXT_BUDGET } from "../packages/aethel-harness/src/constants.ts"
import { decidePreTool } from "../packages/aethel-harness/src/contextBudget.ts"

const root = join(dirname(fileURLToPath(import.meta.url)), "..")
void root

const cap = CONTEXT_BUDGET.OUTPUT_CAP
assert.ok(typeof cap === "number" && cap > 0)

const deny = decidePreTool("Read", cap + 1, false)
assert.equal(deny.action, "deny_rewrite")
assert.match(deny.reason, /OUTPUT_CAP/)

const allowRanged = decidePreTool("Read", cap + 1, true)
assert.equal(allowRanged.action, "allow")

const allowSmall = decidePreTool("Read", Math.max(1, cap - 1), false)
assert.equal(allowSmall.action, "allow")

const allowOther = decidePreTool("Write", cap + 1, false)
assert.equal(allowOther.action, "allow")

console.log(
  JSON.stringify({
    ok: true,
    OUTPUT_CAP: cap,
    deny_reason: deny.reason,
  }),
)
