// oxlint-disable effecttsgo/node-builtin-import -- spawns project checks outside Effect for harness hooks.
import { spawnSync } from "node:child_process";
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

export function listGitChangedPaths(workspaceRoot: string): ReadonlyArray<string> {
  const root = NodePath.resolve(normalizeHarnessProjectRoot(workspaceRoot));
  const runGit = (args: ReadonlyArray<string>): string[] => {
    const result = spawnSync("git", args, { cwd: root, encoding: "utf8" });
    if (result.status !== 0) return [];
    return (result.stdout ?? "")
      .split(/\r?\n/u)
      .map((line) => line.trim())
      .filter(Boolean);
  };
  const combined = new Set<string>();
  for (const line of runGit(["diff", "--name-only", "HEAD"])) {
    combined.add(line);
  }
  for (const line of runGit(["diff", "--cached", "--name-only"])) {
    combined.add(line);
  }
  if (combined.size === 0) {
    const status = runGit(["status", "--porcelain"]);
    for (const row of status) {
      const trimmed = row.trim();
      if (trimmed.length < 3) continue;
      const pathPart = trimmed.slice(3).trim();
      if (pathPart.includes(" -> ")) {
        combined.add(pathPart.split(" -> ").pop()!.trim());
      } else {
        combined.add(pathPart);
      }
    }
  }
  return [...combined];
}

export function runDefaultProjectCheck(
  workspaceRoot: string,
  options?: { readonly timeoutMs?: number },
): ProjectCheckResult {
  const root = NodePath.resolve(workspaceRoot);
  const command = [...DEFAULT_PROJECT_CHECK];
  const hasTestsDir = NodeFS.existsSync(NodePath.join(root, "tests"));
  const timeout = options?.timeoutMs ?? DEFAULT_TIMEOUT_MS;
  const started = hasTestsDir;
  if (!started) {
    return { started: false, hasTestsDir: false, command };
  }
  const result = spawnSync(command[0]!, command.slice(1), {
    cwd: root,
    encoding: "utf8",
    timeout,
  });
  const timedOut = result.error?.name === "Error" && /ETIMEDOUT|ETIME/u.test(result.error.message);
  const stdout = `${result.stdout ?? ""}\n${result.stderr ?? ""}`;
  return {
    started: true,
    hasTestsDir: true,
    command,
    exitCode: timedOut ? undefined : result.status ?? undefined,
    timedOut,
    testCount: parseTestCount(stdout),
  };
}