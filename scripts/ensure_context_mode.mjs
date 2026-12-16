#!/usr/bin/env node
/**
 * Verify and extract the pinned local context-mode package.
 * Does not contact the context-mode gateway and does not start a model.
 */
import { createHash } from "node:crypto"
import { spawnSync } from "node:child_process"
import {
  cpSync,
  existsSync,
  mkdirSync,
  readFileSync,
  rmSync,
  writeFileSync,
} from "node:fs"
import { dirname, join } from "node:path"
import { fileURLToPath } from "node:url"

const root = join(dirname(fileURLToPath(import.meta.url)), "..")
const version = "2.2.20"
const expected = "27bfd1075c810ed5c6b10586bc84f0ed21f1f40e3f53ae6557550e9e5a7320d3"
const tarball = join(root, "third_party", "context-mode", `context-mode-${version}.tgz`)
const runtime = join(root, "third_party", "context-mode", "runtime")
const marker = join(runtime, ".aethel-extracted")

function sha256(path) {
  return createHash("sha256").update(readFileSync(path)).digest("hex")
}

if (!existsSync(tarball)) {
  console.error(`missing pinned context-mode archive: ${tarball}`)
  process.exit(1)
}
const actual = sha256(tarball)
if (actual !== expected) {
  console.error(`context-mode archive hash mismatch: ${actual}`)
  process.exit(1)
}

const ready =
  existsSync(join(runtime, "server.mjs")) &&
  existsSync(marker) &&
  readFileSync(marker, "utf8").trim() === `${version} ${expected}`

if (!ready) {
  rmSync(runtime, { recursive: true, force: true })
  mkdirSync(runtime, { recursive: true })
  const extracted = spawnSync("tar", ["-xzf", tarball, "-C", runtime, "--strip-components=1"], {
    stdio: "inherit",
  })
  if (extracted.status !== 0) {
    console.error("failed to extract context-mode")
    process.exit(extracted.status ?? 1)
  }
  if (!existsSync(join(runtime, "server.mjs")) || !existsSync(join(runtime, "LICENSE"))) {
    console.error("extracted context-mode is missing server.mjs or LICENSE")
    process.exit(1)
  }
  writeFileSync(marker, `${version} ${expected}\n`)
}

const copyTo = process.argv.includes("--copy-to")
  ? process.argv[process.argv.indexOf("--copy-to") + 1]
  : ""
if (copyTo) {
  rmSync(copyTo, { recursive: true, force: true })
  mkdirSync(dirname(copyTo), { recursive: true })
  cpSync(runtime, copyTo, { recursive: true })
}

console.log(runtime)
