#!/usr/bin/env bash
# Build an unsigned Aethel Windows desktop installer.
# Modes:
#   linux-cli  self-contained Linux CLI archive used as the managed WSL runtime
#   desktop    Windows x64 NSIS installer, copied into the Aethel dist folder
# Does not start model sessions.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
T3_DIR="${AETHEL_T3_DIR:-$ROOT/vendor/t3code}"
DESKTOP_VERSION_FILE="${AETHEL_DESKTOP_VERSION_FILE:-$ROOT/assets/aethel-desktop-version.json}"
DESKTOP_UPDATE_REPOSITORY="${AETHEL_DESKTOP_UPDATE_REPOSITORY:-priyanshuthakare/aethel-harness}"
export T3CODE_DESKTOP_UPDATE_REPOSITORY="${T3CODE_DESKTOP_UPDATE_REPOSITORY:-$DESKTOP_UPDATE_REPOSITORY}"
export GITHUB_REPOSITORY="${GITHUB_REPOSITORY:-$DESKTOP_UPDATE_REPOSITORY}"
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

need() {
  if ! command -v "$1" >/dev/null 2>&1; then
    echo "error: missing command: $1" >&2
    exit 1
  fi
}

activate_vite_plus() {
  if [[ -f "${HOME}/.config/vite-plus/env" ]]; then
    # shellcheck disable=SC1091
    . "${HOME}/.config/vite-plus/env"
  fi
  export PATH="${HOME}/.local/share/vite-plus/bin:${HOME}/.local/share/vite-plus/fallback-bin:${HOME}/.vite-plus/bin:${HOME}/.cargo/bin:${PATH}"
  if ! command -v vp >/dev/null 2>&1; then
    need curl
    curl -fsSL https://vite.plus | bash
    # shellcheck disable=SC1091
    . "${HOME}/.config/vite-plus/env"
    export PATH="${HOME}/.local/share/vite-plus/bin:${HOME}/.local/share/vite-plus/fallback-bin:${PATH}"
  fi
  need vp
  hash -r 2>/dev/null || true
}

pin_t3_toolchain() {
  local node_version pnpm_version
  node_version="$(node -p "JSON.parse(require('fs').readFileSync(process.argv[1], 'utf8')).engines.node" "$T3_DIR/package.json")"
  pnpm_version="$(node -p "JSON.parse(require('fs').readFileSync(process.argv[1], 'utf8')).packageManager.replace(/^pnpm@/, '')" "$T3_DIR/package.json")"
  vp env use "$node_version"
  vp env use "pnpm@${pnpm_version}"
  hash -r 2>/dev/null || true
  need node
  echo "node $(node -v) pnpm $(pnpm -v)"
}

apply_aethel_desktop_brand() {
  python3 - "$T3_DIR" <<'PY'
from pathlib import Path
import sys

root = Path(sys.argv[1])
replacements = (
    ("T3 Code (Nightly)", "Aethel"),
    ("T3 Code (Beta)", "Aethel"),
    ("T3 Code (Alpha)", "Aethel"),
    ("T3 Code (Dev)", "Aethel"),
    ("T3 Code", "Aethel"),
    ("T3-Code-", "Aethel-"),
    ("com.t3tools.t3code", "com.aethel.harness"),
    ("pingdotgg/t3code", "priyanshuthakare/aethel-harness"),
)
roots = [
    root / "apps" / "desktop",
    root / "apps" / "web",
    root / "scripts" / "build-desktop-artifact.ts",
]
suffixes = {".ts", ".tsx", ".js", ".mjs", ".cjs", ".json", ".html", ".nsh", ".css", ".svg", ".xml", ".webmanifest"}

def brand(path: Path) -> None:
    if path.is_dir():
        for child in path.rglob("*"):
            if child.is_file() and "node_modules" not in child.parts and child.suffix in suffixes:
                brand(child)
        return
    if not path.is_file():
        return
    text = path.read_text(encoding="utf-8")
    updated = text
    for old, new in replacements:
        updated = updated.replace(old, new)
    if updated != text:
        path.write_text(updated, encoding="utf-8")
        print(f"branded {path.relative_to(root)}")

for item in roots:
    brand(item)

desktop_pkg = root / "apps" / "desktop" / "package.json"
data = desktop_pkg.read_text(encoding="utf-8")
if '"productName": "Aethel"' not in data:
    raise SystemExit("desktop productName was not branded as Aethel")
artifact = (root / "scripts" / "build-desktop-artifact.ts").read_text(encoding="utf-8")
if 'artifactName: "Aethel-${version}-${arch}.${ext}"' not in artifact:
    raise SystemExit("desktop artifactName was not branded as Aethel")
if 'const DESKTOP_APP_ID = "com.aethel.harness"' not in artifact:
    raise SystemExit("desktop app id was not branded as Aethel")
print("Aethel desktop brand applied")
PY
}

desktop_version() {
  node -p "JSON.parse(require('fs').readFileSync(process.argv[1], 'utf8')).version" \
    "$T3_DIR/apps/desktop/package.json"
}

setup_pinned_t3() {
  AETHEL_APPLY_EFFECTWORKER_PATCH=1 \
  AETHEL_APPLY_PROVIDER_SESSION_PATCH=1 \
  AETHEL_APPLY_EVAL_FENCE_PATCH=1 \
  AETHEL_APPLY_HARNESS_HTTP_PATCH=1 \
  AETHEL_APPLY_HARNESS_TURN_HOOKS_PATCH=1 \
  AETHEL_APPLY_WEB_HARNESS_UI=1 \
  AETHEL_T3_DIR="$T3_DIR" \
    bash "$ROOT/scripts/setup_t3_harness.sh"
  if [[ ! -d "$T3_DIR" ]]; then
    echo "error: desktop source checkout missing at $T3_DIR" >&2
    exit 1
  fi
  apply_aethel_desktop_brand
  if [[ -f "$DESKTOP_VERSION_FILE" ]]; then
    python3 "$ROOT/scripts/apply_aethel_desktop_version.py" "$T3_DIR" "$DESKTOP_VERSION_FILE"
  fi
  python3 "$ROOT/scripts/aethel_desktop_identity.py" "$T3_DIR" "$ROOT/assets/aethel-logo.png"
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
    (cd apps/web && node --input-type=module < "$ROOT/tests/desktop_harness_runtime.mjs")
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
  exe="$(find "$T3_DIR/release" -maxdepth 1 -type f -name 'Aethel-*-x64.exe' | head -n 1)"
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
  else
    echo "warning: latest.yml not produced; in-app updates need T3CODE_DESKTOP_UPDATE_REPOSITORY or GITHUB_REPOSITORY set during build" >&2
  fi
  cp "$ROOT/scripts/windows_desktop_readme.txt" "$OUT/README-WINDOWS-DESKTOP.txt"
  (
    cd "$OUT"
    sha256sum "$base" > "${base}.sha256"
  )
  echo "windows desktop installer: $OUT/$base"
}

activate_vite_plus
setup_pinned_t3
pin_t3_toolchain
install_t3

case "$MODE" in
  linux-cli) build_linux_cli ;;
  desktop) build_desktop ;;
esac
