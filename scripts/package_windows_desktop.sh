#!/usr/bin/env bash
# Build an unsigned Windows desktop installer from pinned T3 Code.
# Modes:
#   linux-cli  self-contained Linux CLI archive used as the Windows WSL runtime
#   desktop    Windows x64 NSIS installer, copied into the Aethel dist folder
# Does not start model sessions. Does not rebrand T3 product names.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
T3_DIR="${AETHEL_T3_DIR:-$ROOT/vendor/t3code}"
MODE="${1:-}"
shift || true

OUT=""
WSL_RUNTIME=""
while [[ $# -gt 0 ]]; do
  case "$1" in
    --out)
      OUT="${2:-}"
      shift 2
      ;;
    --wsl-runtime)
      WSL_RUNTIME="${2:-}"
      shift 2
      ;;
    *)
      echo "error: unknown argument: $1" >&2
      exit 1
      ;;
  esac
done

usage() {
  echo "usage: $0 linux-cli|desktop --out DIR [--wsl-runtime ARCHIVE]" >&2
  exit 1
}

if [[ "$MODE" != "linux-cli" && "$MODE" != "desktop" ]]; then
  usage
fi
if [[ -z "$OUT" ]]; then
  usage
fi

export PATH="${HOME}/.vite-plus/bin:${HOME}/.cargo/bin:${PATH}"

need() {
  if ! command -v "$1" >/dev/null 2>&1; then
    echo "error: missing command: $1" >&2
    exit 1
  fi
}

desktop_version() {
  node -p "JSON.parse(require('fs').readFileSync(process.argv[1], 'utf8')).version" \
    "$T3_DIR/apps/desktop/package.json"
}

setup_pinned_t3() {
  AETHEL_APPLY_EFFECTWORKER_PATCH=1 \
  AETHEL_APPLY_PROVIDER_SESSION_PATCH=1 \
  AETHEL_APPLY_EVAL_FENCE_PATCH=1 \
  AETHEL_T3_DIR="$T3_DIR" \
    bash "$ROOT/scripts/setup_t3_harness.sh"
  if [[ ! -d "$T3_DIR" ]]; then
    echo "error: T3 checkout missing at $T3_DIR" >&2
    exit 1
  fi
}

install_t3() {
  need vp
  need node
  # GitHub Actions sets CI=true, and pnpm then refuses a lockfile that does
  # not yet list the workspace harness package added by setup.
  (
    cd "$T3_DIR"
    vp install --no-frozen-lockfile
  )
}

stage_resource_monitor() {
  local target="$1"
  local binary="$2"
  local dest="$3"
  local built="$T3_DIR/native/resource-monitor/target/${target}/release/${binary}"
  if [[ ! -f "$built" ]]; then
    echo "error: resource monitor missing at $built" >&2
    exit 1
  fi
  mkdir -p "$dest"
  cp "$built" "$dest/$binary"
}

build_linux_cli() {
  need cargo
  need patchelf
  local version
  version="$(desktop_version)"
  mkdir -p "$OUT"
  (
    cd "$T3_DIR"
    cargo build --locked --release --manifest-path native/resource-monitor/Cargo.toml --target x86_64-unknown-linux-gnu
    vp run --filter t3 build
    node apps/server/scripts/cli.ts build-exe --verbose
    local monitor_dir="${TMPDIR:-/tmp}/aethel-cli-resource-monitor"
    stage_resource_monitor "x86_64-unknown-linux-gnu" "t3-resource-monitor" "$monitor_dir"
    node scripts/build-cli-archive.ts \
      --platform linux \
      --arch x64 \
      --version "$version" \
      --resource-monitor-dir "$monitor_dir" \
      --output-dir "$OUT"
  )
  local archive
  archive="$(find "$OUT" -maxdepth 1 -type f -name 't3-*-linux-x64.tar.gz' | head -n 1)"
  if [[ -z "$archive" ]]; then
    echo "error: Linux CLI archive was not produced in $OUT" >&2
    exit 1
  fi
  echo "linux cli archive: $archive"
}

build_desktop() {
  need cargo
  if [[ -z "$WSL_RUNTIME" ]]; then
    echo "error: desktop mode requires --wsl-runtime ARCHIVE" >&2
    exit 1
  fi
  if [[ ! -f "$WSL_RUNTIME" ]]; then
    echo "error: WSL runtime archive missing: $WSL_RUNTIME" >&2
    exit 1
  fi
  local version
  version="$(desktop_version)"
  local host
  host="$(uname -s)"
  (
    cd "$T3_DIR"
    if [[ "$host" == "Linux" ]]; then
      need cargo-xwin
      cargo xwin build --locked --release --manifest-path native/resource-monitor/Cargo.toml --target x86_64-pc-windows-msvc
      export T3CODE_DESKTOP_REUSE_RESOURCE_MONITOR=true
    fi
    node scripts/build-desktop-artifact.ts \
      --platform win \
      --target nsis \
      --arch x64 \
      --build-version "$version" \
      --wsl-runtime "$WSL_RUNTIME" \
      --verbose \
      --output-dir "$T3_DIR/release"
  )
  mkdir -p "$OUT"
  local exe
  exe="$(find "$T3_DIR/release" -maxdepth 1 -type f -name 'T3-Code-*-x64.exe' | head -n 1)"
  if [[ -z "$exe" ]]; then
    echo "error: Windows NSIS installer was not produced under $T3_DIR/release" >&2
    ls -la "$T3_DIR/release" >&2 || true
    exit 1
  fi
  cp "$exe" "$OUT/"
  local base
  base="$(basename "$exe")"
  if [[ -f "${exe}.blockmap" ]]; then
    cp "${exe}.blockmap" "$OUT/"
  fi
  if [[ -f "$T3_DIR/release/latest.yml" ]]; then
    cp "$T3_DIR/release/latest.yml" "$OUT/"
  fi
  cp "$ROOT/scripts/windows_desktop_readme.txt" "$OUT/README-WINDOWS-DESKTOP.txt"
  (
    cd "$OUT"
    sha256sum "$base" > "${base}.sha256"
  )
  echo "windows desktop installer: $OUT/$base"
}

setup_pinned_t3
install_t3

case "$MODE" in
  linux-cli) build_linux_cli ;;
  desktop) build_desktop ;;
esac
