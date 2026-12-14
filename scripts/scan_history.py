"""Offline pattern scan of all Git refs. Never emit matched data or filenames."""
from collections import Counter
import re
import subprocess

RULES = {
    "private-key": rb"-----BEGIN (?:[A-Z0-9]+ )*PRIVATE KEY-----\s+[A-Za-z0-9+/=]{32,}",
    "service-token": rb"\b(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{40,}|"
                     rb"sk-(?:proj-|ant-)?[A-Za-z0-9_-]{24,}|glpat-[a-zA-Z0-9_-]{18,}|"
                     rb"xox[baprs]-[A-Za-z0-9-]{20,}|AIza[A-Za-z0-9_-]{35}|"
                     rb"(?:AKIA|ASIA)[0-9A-Z]{16}|npm_[A-Za-z0-9]{32,}|sk_live_[a-zA-Z0-9]{16,})",
    "jwt": rb"\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{12,}",
    "bearer": rb"(?i)\b(?:bearer|basic)\s+[A-Za-z0-9._+/=-]{20,}",
    "assignment": rb"""(?i)\b\w*(?:api[_-]?key|token|password|passwd|secret|access[_-]?key|"""
                  rb"""private[_-]?key)["']?\s*[:=]\s*["']?[A-Za-z0-9_+/.~!$=-]{16,}""",
    "url-password": rb"(?i)://[a-z0-9._-]{1,64}:[^/\s@]{6,}@",
}
PATTERNS = {name: re.compile(pattern) for name, pattern in RULES.items()}


def matches(data):
    return [name for name, regex in PATTERNS.items() if regex.search(data)]


def main():
    if subprocess.check_output(["git", "rev-parse", "--is-shallow-repository"]).strip() != b"false":
        raise SystemExit("A complete clone is required.")
    ids = subprocess.check_output(["git", "--no-replace-objects", "rev-list", "--objects", "--all",
                                   "--no-object-names"]).splitlines()
    counts = Counter()
    findings = 0
    with subprocess.Popen(["git", "--no-replace-objects", "cat-file", "--batch"],
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE) as proc:
        for oid in dict.fromkeys(ids):
            proc.stdin.write(oid + b"\n")
            proc.stdin.flush()
            actual, kind, size = proc.stdout.readline().split()
            data = proc.stdout.read(int(size))
            if actual != oid or len(data) != int(size) or proc.stdout.read(1) != b"\n":
                raise SystemExit("Incomplete Git object stream.")
            counts[kind.decode()] += 1
            for rule in matches(data):
                print(oid.decode(), rule)
                findings += 1
        proc.stdin.close()
        if proc.wait():
            raise SystemExit("Git failed to supply all objects.")
    print(dict(counts), "findings", findings)
    return int(bool(findings))


if __name__ == "__main__":
    raise SystemExit(main())
