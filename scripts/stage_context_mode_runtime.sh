#!/usr/bin/env bash
# Copy the pinned context-mode package into a Linux CLI / WSL runtime archive.
# The staged WSL server looks beside its executable for context-mode/server.mjs.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
ARCHIVE="${1:-}"
if [[ -z "$ARCHIVE" || ! -f "$ARCHIVE" ]]; then
  echo "usage: $0 ARCHIVE.tar.gz" >&2
  exit 1
fi

node "$ROOT/scripts/ensure_context_mode.mjs" >/dev/null
RUNTIME="$ROOT/third_party/context-mode/runtime"
STAGE="$(mktemp -d)"
trap 'rm -rf "$STAGE"' EXIT
tar -xzf "$ARCHIVE" -C "$STAGE"
mapfile -t tops < <(find "$STAGE" -mindepth 1 -maxdepth 1 -type d)
if [[ "${#tops[@]}" -ne 1 ]]; then
  echo "error: expected one top-level directory in $ARCHIVE" >&2
  exit 1
fi
rm -rf "${tops[0]}/context-mode"
cp -a "$RUNTIME" "${tops[0]}/context-mode"
rm -f "${tops[0]}/context-mode/.aethel-extracted"
tar -czf "$ARCHIVE" -C "$STAGE" "$(basename "${tops[0]}")"
echo "staged context-mode into $ARCHIVE"
