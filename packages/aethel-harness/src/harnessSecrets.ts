/** Mirrors src/aethel/state.py SECRET — lesson bodies must not store secrets. */
const SECRET =
  /(?:\bBearer\s+[\w./+=-]{8,}|\bsk-[\w-]{12,}|\b(?:ghp_|github_pat_|xox[baprs]-|AKIA)[\w-]{8,}|\beyJ[\w-]+\.eyJ[\w-]+\.[\w-]+|(?:password|api[-_ ]?key|access[-_ ]?token|refresh[-_ ]?token)\s*['"]?\s*[:=]\s*['"]?[^\s'",;}]{4,}|-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z ]*PRIVATE KEY-----)/i

export function rejectSecrets(value: string): void {
  if (SECRET.test(value)) {
    throw new Error("Recognizable secret material cannot be stored or submitted")
  }
}