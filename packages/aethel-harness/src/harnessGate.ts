/**
 * Effect-free Aethel harness gate for T3 EffectWorker provider-turn.start.
 * Approach B′: no WSL proof; all T3 built-in providers; RuntimeMode user-owned.
 * When disabled, assertCanStartTurn is a no-op (returns null).
 */
import { spawn } from "node:child_process"
import { AdmissionDenied, AdmissionService, type Lease } from "./admission.ts"
import { isAethelHarnessEnabled } from "./aethelHarnessSettings.ts"
import { isT3BuiltInDriver, isT3RuntimeMode } from "./providers.ts"

export { isAethelHarnessEnabled }

export class HarnessBlocked extends Error {
  readonly reason: string

  constructor(reason: string) {
    super(reason)
    this.name = "HarnessBlocked"
    this.reason = reason
  }
}

/**
 * @deprecated Approach B′ — WSL isolation is not part of the T3 turn gate.
 * Kept for package tests and call-site migration only.
 */
export type IsolationStatus = {
  ok: boolean
  backend: string
  fingerprint: string | null
  reason: string
}

/**
 * @deprecated Approach B′ — not used by EffectWorker; prefer omitting `isolation`.
 * Kept for package tests and call-site migration only.
 */
export type IsolationStatusPort = {
  status: (backend: string) => Promise<IsolationStatus>
}

export type AssertCanStartTurnInput = {
  aethelHarnessEnabled: boolean
  /**
   * T3 provider driver kind (e.g. codex, claudeAgent, cursor).
   * Empty/undefined = deferred (admission only); non-empty must be a T3 built-in.
   */
  providerDriver?: string | null
  /**
   * Optional RuntimeMode from T3 settings/UI. Validated if present; never capped.
   */
  runtimeMode?: string | null
  threadId: string
  runId: string
  /**
   * @deprecated Approach B′ — WSL isolation is not required for T3 turns.
   * If provided, it is ignored (kept for call-site compatibility during migration).
   */
  isolation?: IsolationStatusPort
  /** @deprecated Use providerDriver. */
  backend?: string
  admission: AdmissionService
}

/**
 * Process-scoped in-memory daily admission when `AETHEL_ADMISSION_DB` is unset.
 * Without this memoization, each EffectWorker turn would get a fresh MemoryStore and
 * acting:1 would never span turns.
 */
let processScopedDailyAdmission: AdmissionService | null = null

/**
 * Prefer durable SQLite ledger when `AETHEL_ADMISSION_DB` is set; else one
 * process-scoped in-memory `AdmissionService.daily()` singleton.
 */
export function createAdmissionFromEnv(
  env: NodeJS.ProcessEnv = process.env,
): AdmissionService {
  const path = (env.AETHEL_ADMISSION_DB ?? "").trim()
  if (path) {
    return AdmissionService.openDaily(path)
  }
  if (processScopedDailyAdmission == null) {
    processScopedDailyAdmission = AdmissionService.daily()
  }
  return processScopedDailyAdmission
}

/** Test-only: drop the process-scoped in-memory admission singleton. */
export function resetProcessScopedAdmissionForTests(): void {
  processScopedDailyAdmission = null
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
 *
 * @deprecated Approach B′ — optional Aethel CLI helper only; not used by the T3
 * turn gate or the T3 `HarnessGate.ts` adapter re-exports. Kept for package
 * tests and migration call sites.
 */
export function createCliIsolationPort(options?: {
  command?: string
  argsPrefix?: string[]
  cwd?: string
  env?: NodeJS.ProcessEnv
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
 * When enabled: validate optional driver/mode, then reserve an acting lease.
 * Does not consult WSL proofs. Does not restrict RuntimeMode choice.
 */
export async function assertCanStartTurn(
  input: AssertCanStartTurnInput,
): Promise<Lease | null> {
  if (!input.aethelHarnessEnabled) {
    return null
  }
  const driver = (input.providerDriver ?? input.backend ?? "").trim()
  if (driver && !isT3BuiltInDriver(driver)) {
    throw new HarnessBlocked(
      `provider driver not in T3 built-ins: ${driver}`,
    )
  }
  const mode = (input.runtimeMode ?? "").trim()
  if (mode && !isT3RuntimeMode(mode)) {
    throw new HarnessBlocked(`unknown RuntimeMode: ${mode}`)
  }
  // isolation port intentionally ignored (Approach B′)
  void input.isolation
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
