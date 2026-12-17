import { randomBytes } from "node:crypto"
import { mkdirSync } from "node:fs"
import { dirname } from "node:path"
import { DatabaseSync } from "node:sqlite"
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

type AdmissionStore = {
  list(role?: Role): AdmissionRecord[]
  insert(record: AdmissionRecord): void
  closeLease(id: string, outcome: string): boolean
}

export class AdmissionDenied extends Error {
  constructor(message: string) {
    super(message)
    this.name = "AdmissionDenied"
  }
}

class MemoryStore implements AdmissionStore {
  #records: AdmissionRecord[] = []

  list(role?: Role): AdmissionRecord[] {
    return role == null
      ? [...this.#records]
      : this.#records.filter((r) => r.role === role)
  }

  insert(record: AdmissionRecord): void {
    this.#records.push(record)
  }

  closeLease(id: string, outcome: string): boolean {
    const record = this.#records.find((r) => r.id === id)
    if (!record || record.ended) {
      return false
    }
    record.ended = true
    record.outcome = outcome
    return true
  }
}

class SqliteStore implements AdmissionStore {
  #db: DatabaseSync

  constructor(path: string) {
    mkdirSync(dirname(path), { recursive: true })
    this.#db = new DatabaseSync(path)
    this.#db.exec(`
      CREATE TABLE IF NOT EXISTS admissions (
        id TEXT PRIMARY KEY,
        role TEXT NOT NULL,
        ended INTEGER,
        outcome TEXT
      );
    `)
  }

  list(role?: Role): AdmissionRecord[] {
    const rows =
      role == null
        ? this.#db.prepare("SELECT id, role, ended, outcome FROM admissions").all()
        : this.#db
            .prepare(
              "SELECT id, role, ended, outcome FROM admissions WHERE role = ?",
            )
            .all(role)
    return rows.map((row) => ({
      id: String(row.id),
      role: row.role as Role,
      ended: Boolean(row.ended),
      outcome: row.outcome == null ? null : String(row.outcome),
    }))
  }

  insert(record: AdmissionRecord): void {
    this.#db
      .prepare(
        "INSERT INTO admissions(id, role, ended, outcome) VALUES (?, ?, ?, ?)",
      )
      .run(record.id, record.role, record.ended ? 1 : 0, record.outcome)
  }

  closeLease(id: string, outcome: string): boolean {
    const result = this.#db
      .prepare(
        "UPDATE admissions SET ended = 1, outcome = ? WHERE id = ? AND ended = 0",
      )
      .run(outcome, id)
    return Number(result.changes) > 0
  }
}

export class AdmissionService {
  #caps: RoleCaps
  #store: AdmissionStore

  private constructor(caps: RoleCaps, store: AdmissionStore) {
    this.#caps = caps
    this.#store = store
  }

  static daily(): AdmissionService {
    return new AdmissionService({ ...DAILY_CAPS }, new MemoryStore())
  }

  /** Durable daily gate shared across processes via SQLite (node:sqlite). */
  static openDaily(dbPath: string): AdmissionService {
    return new AdmissionService({ ...DAILY_CAPS }, new SqliteStore(dbPath))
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
    return new AdmissionService(
      { acting: caps.acting, editor: caps.editor },
      new MemoryStore(),
    )
  }

  /** Durable absolute-cap gate. */
  static open(dbPath: string, caps: RoleCaps = ABSOLUTE_CAPS): AdmissionService {
    const mem = AdmissionService.create(caps)
    return new AdmissionService(mem.#caps, new SqliteStore(dbPath))
  }

  /** Daily turn policy (acting:1 / editor:0): one concurrent acting lease; not one turn per process lifetime. */
  #isDailyTurnPolicy(): boolean {
    return (
      this.#caps.acting === DAILY_CAPS.acting && this.#caps.editor === DAILY_CAPS.editor
    )
  }

  reserve(role: Role): Lease {
    if (role !== "acting" && role !== "editor") {
      throw new Error("Unknown session role")
    }
    const cap = this.#caps[role]
    if (!this.#isDailyTurnPolicy()) {
      const used = this.#store.list(role).length
      if (used >= cap) {
        throw new AdmissionDenied(`The ${role} session budget is exhausted`)
      }
    } else if (role === "editor" && cap === 0) {
      throw new AdmissionDenied("The editor session budget is exhausted")
    }
    if (this.#store.list().some((r) => !r.ended)) {
      throw new AdmissionDenied("Another session still holds the execution slot")
    }
    const id = randomBytes(16).toString("hex")
    this.#store.insert({ id, role, ended: false, outcome: null })
    return { id, role }
  }

  finish(leaseId: string, outcome: string): void {
    if (!OUTCOMES.has(outcome)) {
      throw new Error("Unknown session outcome")
    }
    if (!this.#store.closeLease(leaseId, outcome)) {
      throw new Error("The admission receipt is already closed or was not issued")
    }
  }
}
