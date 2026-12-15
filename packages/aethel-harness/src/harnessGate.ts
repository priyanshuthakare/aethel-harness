/**
 * Portable harness gate used before a provider turn starts.
 * Effect-free so it can run under Node 22 without the full T3 Effect stack.
 */
import { AdmissionService, type Lease, type Role } from "./admission.ts"

export type IsolationStatus = {
  ok: boolean
  backend: string
  fingerprint: string | null
  reason: string
}

export type IsolationStatusPort = {
  status: (backend: string) => Promise<IsolationStatus>
}

export class HarnessBlocked extends Error {
  readonly reason: string
  constructor(reason: string) {
    super(reason)
    this.name = "HarnessBlocked"
    this.reason = reason
  }
}

export type AssertCanStartTurnInput = {
  aethelHarnessEnabled: boolean
  backend: string
  isolation: IsolationStatusPort
  admission?: AdmissionService
  role?: Role
}

export async function assertCanStartTurn(
  input: AssertCanStartTurnInput,
): Promise<Lease | null> {
  if (!input.aethelHarnessEnabled) {
    return null
  }
  const status = await input.isolation.status(input.backend)
  if (!status.ok) {
    throw new HarnessBlocked(status.reason || "isolation not ready")
  }
  const admission = input.admission ?? AdmissionService.daily()
  return admission.reserve(input.role ?? "acting")
}
