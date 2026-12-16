// oxlint-disable effecttsgo/node-builtin-import -- Effect-free hook setup before a provider session.
/**
 * Install local context-mode hooks with the pinned CLI.
 * This is the local plugin. It does not call the context-mode gateway.
 */
import * as NodeFS from "node:fs";
import * as NodeOS from "node:os";
import * as NodePath from "node:path";
import { spawnSync } from "node:child_process";
import {
  CONTEXT_MODE_VERSION,
  resolveContextModeNode,
  resolveContextModeRoot,
} from "@aethel/harness";

const SETUP_AGENTS = [
  "codex",
  "claude-code",
  "opencode",
  "kiro",
  "pi",
  "gemini",
  "copilot-cli",
  "qwen",
  "omp",
  "vscode",
  "zcode",
].join(",");

function markerPath(env: NodeJS.ProcessEnv): string {
  const home = (env.AETHEL_HOME ?? "").trim() || NodePath.join(NodeOS.homedir(), ".aethel");
  return NodePath.join(home, "context-mode-setup.json");
}

/** Run context-mode setup once for the pinned package. Failure leaves the session running. */
export function ensureContextModeSetup(env: NodeJS.ProcessEnv = process.env): void {
  if ((env.CONTEXT_MODE_SETUP ?? "").trim() === "0") return;
  const root = resolveContextModeRoot(env);
  const node = resolveContextModeNode(env);
  if (!root || !node) return;
  const cli = NodePath.join(root, "cli.mjs");
  if (!NodeFS.existsSync(cli)) return;
  const marker = markerPath(env);
  const server = NodePath.join(root, "server.mjs");
  try {
    if (NodeFS.existsSync(marker)) {
      const saved = JSON.parse(NodeFS.readFileSync(marker, "utf8")) as {
        version?: unknown;
        server?: unknown;
      };
      if (saved.version === CONTEXT_MODE_VERSION && saved.server === server) return;
    }
  } catch {
    // Unreadable marker: run setup again.
  }
  const result = spawnSync(
    node,
    [cli, "setup", "--yes", "--no-input", "--agents", SETUP_AGENTS],
    { env, encoding: "utf8", timeout: 120_000 },
  );
  if (result.status !== 0) {
    console.error(
      `context-mode setup failed (${String(result.status)}): ${(result.stderr || result.stdout || "").slice(0, 400)}`,
    );
    return;
  }
  NodeFS.mkdirSync(NodePath.dirname(marker), { recursive: true });
  NodeFS.writeFileSync(
    marker,
    `${JSON.stringify({ version: CONTEXT_MODE_VERSION, server }, null, 2)}\n`,
  );
}
