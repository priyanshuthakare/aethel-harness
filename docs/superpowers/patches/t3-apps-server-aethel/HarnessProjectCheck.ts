// oxlint-disable effecttsgo/node-builtin-import -- spawns project checks outside Effect for harness hooks.
import { execFile } from "node:child_process";
import * as NodeFS from "node:fs";
import * as NodePath from "node:path";

import { DEFAULT_PROJECT_CHECK, type ProjectCheckResult } from "@aethel/harness";

import { normalizeHarnessProjectRoot } from "./HarnessWorkspace.ts";

const DEFAULT_TIMEOUT_MS = 120_000;

function parseTestCount(output: string): number | undefined {
  const match = output.match(/\bran\s+(\d+)\s+tests?\b/i);
  if (match) {
    const n = Number.parseInt(match[1] ?? "", 10);
    return Number.isFinite(n) ? n : undefined;
  }
  return undefined;
}

// Do not block WebSocket traffic or other threads while a project check runs.
function runCommand(command: string, args: readonly string[], cwd: string, timeout: number) {
  return new Promise<{ exitCode?: number; timedOut: boolean; stdout: string; stderr: string }>((resolve) => {
    execFile(command, args, { cwd, timeout, windowsHide: true, encoding: "utf8", killSignal: "SIGKILL" },
      (error, stdout, stderr) => resolve({
        ...(error === null ? { exitCode: 0 } : typeof error.code === "number" ? { exitCode: error.code } : {}),
        timedOut: error?.killed === true,
        stdout,
        stderr,
      }),
    );
  });
}

export async function listGitChangedPaths(workspaceRoot: string): Promise<ReadonlyArray<string>> {
  const root = NodePath.resolve(normalizeHarnessProjectRoot(workspaceRoot));
  const combined = new Set<string>();
  for (const args of [
    ["diff", "--name-only", "-z", "HEAD"],
    ["diff", "--cached", "--name-only", "-z"],
    ["ls-files", "--others", "--exclude-standard", "-z"],
  ]) {
    const result = await runCommand("git", args, root, 5000);
    if (result.exitCode !== 0) continue;
    for (const file of result.stdout.split("\0")) {
      if (file) combined.add(file);
    }
  }
  return [...combined];
}

export async function runDefaultProjectCheck(
  workspaceRoot: string,
  options?: { readonly timeoutMs?: number },
): Promise<ProjectCheckResult> {
  const root = NodePath.resolve(workspaceRoot);
  const command = [...DEFAULT_PROJECT_CHECK];
  const hasTestsDir = NodeFS.existsSync(NodePath.join(root, "tests"));
  const timeout = options?.timeoutMs ?? DEFAULT_TIMEOUT_MS;
  const started = hasTestsDir;
  if (!started) {
    return { started: false, hasTestsDir: false, command };
  }
  const result = await runCommand(command[0]!, command.slice(1), root, timeout);
  const stdout = `${result.stdout ?? ""}\n${result.stderr ?? ""}`;
  const testCount = parseTestCount(stdout);
  return {
    started: true,
    hasTestsDir: true,
    command,
    ...(result.exitCode === undefined ? {} : { exitCode: result.exitCode }),
    timedOut: result.timedOut,
    ...(testCount === undefined ? {} : { testCount }),
  };
}