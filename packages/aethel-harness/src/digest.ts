import { createHash } from "node:crypto"

/** Recursively sort object keys to match Python json.dumps(..., sort_keys=True). */
function sortKeys(value: unknown): unknown {
  if (value === null || typeof value !== "object") {
    return value
  }
  if (Array.isArray(value)) {
    return value.map(sortKeys)
  }
  const entries = Object.entries(value as Record<string, unknown>).sort(([a], [b]) =>
    a < b ? -1 : a > b ? 1 : 0,
  )
  const out: Record<string, unknown> = {}
  for (const [key, child] of entries) {
    out[key] = sortKeys(child)
  }
  return out
}

/**
 * SHA-256 hex of canonical JSON matching Python:
 * json.dumps(proposal, sort_keys=True, separators=(",", ":"))
 */
export function approvalDigest(proposal: unknown): string {
  const canonical = JSON.stringify(sortKeys(proposal))
  return createHash("sha256").update(canonical, "utf8").digest("hex")
}

export function assertApplyAllowed(provided: string, expected: string): void {
  if (provided !== expected) {
    throw new Error("Approval digest mismatch; apply refused")
  }
}
