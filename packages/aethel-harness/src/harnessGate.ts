/**
 * Effect-free Aethel harness gate for T3 EffectWorker provider-turn.start.
 * When disabled, assertCanStartTurn is a no-op (returns null).
 */
import { spawn } from "node:child_process"
import { AdmissionDenied, AdmissionService, type Lease } from "./admission.ts"
import { isAethelHarnessEnabled } from "./aethelHarnessSettings.ts"

export { isAethelHarnessEnabled }

export class HarnessBlocked extends Error {
  readonly reason: string

  constructor(reason: string) {
    super(reason)
    this.name = "HarnessBlocked"
    this.reason = reason
  }
}

export type IsolationStatus = {
  ok: boolean
  backend: string
  fingerprint: string | null
  reason: string
}

export type IsolationStatusPort = {
  status: (backend: string) => Promise<IsolationStatus>
}

export type AssertCanStartTurnInput = {
  aethelHarnessEnabled: boolean
  backend: string
  threadId: string
  runId: string
  isolation: IsolationStatusPort
  admission: AdmissionService
}

/**
 * Prefer durable SQLite ledger when `AETHEL_ADMISSION_DB` is set; else in-memory daily().
 */
export function createAdmissionFromEnv(
  env: NodeJS.ProcessEnv = process.env,
): AdmissionService {
  const path = (env.AETHEL_ADMISSION_DB ?? "").trim()
  return path ? AdmissionService.openDaily(path) : AdmissionService.daily()
}

const FINISH_OUTCOMES = new Set([
  "completed",
  "failed",
  "timed_out",
  "interrupted",
  "launch_error",
])

/**
 * Release an acting lease after the provider turn settles.
 * Call from T3 run-finalization paths (EffectWorker / RunFinalizationService).
 */
export function finishTurnLease(
  admission: AdmissionService,
  lease: Lease | null | undefined,
  outcome: string,
): void {
  if (lease == null) {
    return
  }
  if (!FINISH_OUTCOMES.has(outcome)) {
    throw new HarnessBlocked(`unknown lease outcome: ${outcome}`)
  }
  admission.finish(lease.id, outcome)
}

/**
 * Shell out to `aethel --json isolate-status --backend <backend>`.
 * Never starts a live isolation probe; the CLI only reads existing proof.
 */
export function createCliIsolationPort(options?: {
  command?: string
  argsPrefix?: string[]
  cwd?: string
  env?: NodeJS.ProcessEnv
  /** Optional proof JSON path forwarded as `isolate-status --proof`. */
  proofPath?: string
}): IsolationStatusPort {
  const command = options?.command ?? "python3"
  const argsPrefix = options?.argsPrefix ?? ["-m", "aethel"]
  const cwd = options?.cwd
  const env = options?.env
  const proofPath = options?.proofPath

  return {
    async status(backend: string): Promise<IsolationStatus> {
      const args = [
        ...argsPrefix,
        "--json",
        "isolate-status",
        "--backend",
        backend,
      ]
      if (proofPath) {
        args.push("--proof", proofPath)
      }
      const captureOpts: { cwd?: string; env?: NodeJS.ProcessEnv } = {}
      if (cwd !== undefined) captureOpts.cwd = cwd
      if (env !== undefined) captureOpts.env = env
      const stdout = await runCapture(command, args, captureOpts)
      const parsed = JSON.parse(stdout) as IsolationStatus
      if (
        typeof parsed?.ok !== "boolean" ||
        typeof parsed?.backend !== "string" ||
        typeof parsed?.reason !== "string"
      ) {
        throw new HarnessBlocked("isolate-status returned invalid JSON shape")
      }
      return {
        ok: parsed.ok,
        backend: parsed.backend,
        fingerprint:
          typeof parsed.fingerprint === "string" ? parsed.fingerprint : null,
        reason: parsed.reason,
      }
    },
  }
}

/**
 * Gate a provider turn start. Returns null when the harness flag is off.
 * When enabled: fail closed on bad isolation, then reserve an acting lease.
 */
export async function assertCanStartTurn(
  input: AssertCanStartTurnInput,
): Promise<Lease | null> {
  if (!input.aethelHarnessEnabled) {
    return null
  }
  if (input.backend !== "codex") {
    throw new HarnessBlocked("daily harness allows Codex only")
  }
  const status = await input.isolation.status(input.backend)
  if (!status.ok) {
    throw new HarnessBlocked(status.reason || "isolation not ready")
  }
  try {
    return input.admission.reserve("acting")
  } catch (err) {
    if (err instanceof AdmissionDenied) {
      throw new HarnessBlocked(err.message)
    }
    throw err
  }
}

function runCapture(
  command: string,
  args: string[],
  options: { cwd?: string; env?: NodeJS.ProcessEnv },
): Promise<string> {
  return new Promise((resolve, reject) => {
    const child = spawn(command, args, {
      cwd: options.cwd,
      env: options.env,
      stdio: ["ignore", "pipe", "pipe"],
    })
    let stdout = ""
    let stderr = ""
    child.stdout.setEncoding("utf8")
    child.stderr.setEncoding("utf8")
    child.stdout.on("data", (chunk: string) => {
      stdout += chunk
    })
    child.stderr.on("data", (chunk: string) => {
      stderr += chunk
    })
    child.on("error", (err) => {
      reject(new HarnessBlocked(`isolate-status launch failed: ${err.message}`))
    })
    child.on("close", (code) => {
      if (code !== 0) {
        reject(
          new HarnessBlocked(
            `isolate-status exited ${code}: ${stderr.trim() || stdout.trim() || "no output"}`,
          ),
        )
        return
      }
      resolve(stdout.trim())
    })
  })
}
