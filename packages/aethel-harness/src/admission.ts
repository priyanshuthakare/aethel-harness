import { randomBytes } from "node:crypto"
import { ADMISSION_LIMITS, type Role } from "./constants.ts"

export type { Role }

export type Lease = {
  id: string
  role: Role
}

export type RoleCaps = Readonly<Record<Role, number>>

const ABSOLUTE_CAPS: RoleCaps = {
  acting: ADMISSION_LIMITS.acting,
  editor: ADMISSION_LIMITS.editor,
}

const DAILY_CAPS: RoleCaps = {
  acting: ADMISSION_LIMITS.daily_turn.acting,
  editor: ADMISSION_LIMITS.daily_turn.editor,
}

const OUTCOMES = new Set([
  "completed",
  "failed",
  "timed_out",
  "interrupted",
  "launch_error",
])

type AdmissionRecord = {
  id: string
  role: Role
  ended: boolean
  outcome: string | null
}

export class AdmissionDenied extends Error {
  constructor(message: string) {
    super(message)
    this.name = "AdmissionDenied"
  }
}

export class AdmissionService {
  #caps: RoleCaps
  #records: AdmissionRecord[] = []

  private constructor(caps: RoleCaps) {
    this.#caps = caps
  }

  static daily(): AdmissionService {
    return new AdmissionService({ ...DAILY_CAPS })
  }

  static create(caps: RoleCaps = ABSOLUTE_CAPS): AdmissionService {
    for (const role of ["acting", "editor"] as const) {
      const cap = caps[role]
      if (
        typeof cap !== "number" ||
        !Number.isInteger(cap) ||
        cap < 0 ||
        cap > ABSOLUTE_CAPS[role]
      ) {
        throw new Error(
          `Session caps must stay within the verified role limits (max ${role}:${ABSOLUTE_CAPS[role]})`,
        )
      }
    }
    return new AdmissionService({ acting: caps.acting, editor: caps.editor })
  }

  reserve(role: Role): Lease {
    if (role !== "acting" && role !== "editor") {
      throw new Error("Unknown session role")
    }
    const cap = this.#caps[role]
    const used = this.#records.filter((r) => r.role === role).length
    if (used >= cap) {
      throw new AdmissionDenied(`The ${role} session budget is exhausted`)
    }
    if (this.#records.some((r) => !r.ended)) {
      throw new AdmissionDenied("Another session still holds the execution slot")
    }
    const id = randomBytes(16).toString("hex")
    this.#records.push({ id, role, ended: false, outcome: null })
    return { id, role }
  }

  finish(leaseId: string, outcome: string): void {
    if (!OUTCOMES.has(outcome)) {
      throw new Error("Unknown session outcome")
    }
    const record = this.#records.find((r) => r.id === leaseId)
    if (!record || record.ended) {
      throw new Error("The admission receipt is already closed or was not issued")
    }
    record.ended = true
    record.outcome = outcome
  }
}
