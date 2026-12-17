#!/usr/bin/env bash
# Verify all desktop harness patches apply on the pinned T3 ref (no model sessions).
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
T3_DIR="${AETHEL_T3_DIR:-$ROOT/vendor/t3code}"
REF="${AETHEL_T3_REF:-c6ee9f783c3f941352473934e1237afbe90b15f9}"

resolve_t3_git_root() {
  if [[ -L "$T3_DIR" ]]; then
    local target
    target="$(readlink -f "$T3_DIR" 2>/dev/null || true)"
    if [[ -n "$target" && -d "$target/.git" ]]; then
      printf '%s\n' "$target"
      return 0
    fi
  fi
  if [[ -d "$T3_DIR/.git" ]]; then
    (cd "$T3_DIR" && pwd)
    return 0
  fi
  return 1
}

# CI may leave a non-git vendor/t3code directory; setup requires clone or symlink.
if [[ -e "$T3_DIR" ]]; then
  if ! resolve_t3_git_root >/dev/null; then
    echo "removing non-git $T3_DIR so setup can clone T3"
    rm -rf "$T3_DIR"
  fi
fi

PATCHED_PATHS=(
  apps/server/src/orchestration-v2/EffectWorker.ts
  apps/server/src/orchestration-v2/ProviderTurnStartService.ts
  apps/server/src/orchestration-v2/ProviderTurnStartService.ts
  apps/server/src/orchestration-v2/ProviderSessionManager.ts
  apps/server/src/server.ts
  apps/server/src/httpCors.ts
  apps/web/src/components/ChatView.tsx
  apps/web/src/components/chat/ChatComposer.tsx
  apps/web/src/components/chat/ComposerControlsBar.tsx
  apps/web/src/components/settings/ToolsSettingsPanel.tsx
  apps/web/src/components/settings/useAvailableSettingsSearchItems.ts
)

echo "verify desktop harness patches (T3 ref $REF)"
if T3_GIT="$(resolve_t3_git_root)"; then
  for rel in "${PATCHED_PATHS[@]}"; do
    git -C "$T3_GIT" checkout "$REF" -- "$rel"
  done
  find "$T3_GIT/apps/web" -name '*.rej' -delete 2>/dev/null || true
else
  echo "no T3 git checkout yet — setup will clone pinned ref"
fi

AETHEL_T3_DIR="$T3_DIR" \
AETHEL_APPLY_EFFECTWORKER_PATCH=1 \
AETHEL_APPLY_PROVIDER_SESSION_PATCH=1 \
AETHEL_APPLY_EVAL_FENCE_PATCH=1 \
AETHEL_APPLY_HARNESS_HTTP_PATCH=1 \
AETHEL_APPLY_HARNESS_TURN_HOOKS_PATCH=1 \
AETHEL_APPLY_WEB_HARNESS_UI=1 \
  bash "$ROOT/scripts/setup_t3_harness.sh"

require_marker() {
  local file="$1"
  local needle="$2"
  local label="$3"
  if ! grep -q "$needle" "$file"; then
    echo "error: $label missing ($needle in $file)" >&2
    exit 1
  fi
}

require_marker "$T3_DIR/apps/server/src/orchestration-v2/EffectWorker.ts" \
  "settleHarnessBlockedTurn" "EffectWorker harness gate settlement"
require_marker "$T3_DIR/apps/server/src/orchestration-v2/ProviderTurnStartService.ts" \
  "provider-session-open-timeout" "Provider startup timeout"
require_marker "$T3_DIR/apps/server/src/httpCors.ts" '"PUT"' "Harness settings CORS"
require_marker "$T3_DIR/apps/server/src/server.ts" "AethelHarnessHttp.layer" "Harness HTTP routes"
require_marker "$T3_DIR/apps/web/src/components/ChatView.tsx" \
  "resolveHarnessOverlayProjectRoot" "ChatView harness project root"
require_marker "$T3_DIR/apps/web/src/components/chat/ComposerControlsBar.tsx" \
  "AethelHarnessComposerControl" "Composer harness shield"
require_marker "$T3_DIR/apps/web/src/components/settings/ToolsSettingsPanel.tsx" \
  "AethelHarnessSettingsSection" "Tools harness settings"
require_marker "$T3_DIR/apps/server/src/orchestration-v2/ProviderSessionManager.ts" \
  "aethel-harness-eval-fence" "Eval fence region"

(
  cd "$ROOT"
  python3 -m unittest -q \
    tests.test_harness_web_chatview_patch \
    tests.test_harness_server_adapters \
    tests.test_effectworker_harness_patches \
    tests.test_harness_web_api
)

echo "verify desktop harness patches: OK"