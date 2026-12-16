import assert from "node:assert/strict"
import { test } from "node:test"
import { contentTokens, isConversationalTask } from "./conversationalTask.ts"

test("greetings are conversational", () => {
  assert.equal(isConversationalTask("hi"), true)
  assert.equal(isConversationalTask("thanks"), true)
})

test("real tasks are not conversational", () => {
  assert.equal(isConversationalTask("fix the importer totals in price.py"), false)
  assert.equal(isConversationalTask("hi, inspect input.txt"), false)
})

test("content tokens drop stopwords", () => {
  assert.deepEqual([...contentTokens("Fix the importer totals")], ["fix", "importer", "totals"])
})