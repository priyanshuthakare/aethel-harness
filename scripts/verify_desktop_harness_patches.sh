#!/usr/bin/env bash
# Verify all desktop harness patches apply on the pinned T3 ref (no model sessions).
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
T3_DIR="${AETHEL_T3_DIR:-$ROOT/vendor/t3code}"
REF="${AETHEL_T3_REF:-c6ee9f783c3f941352473934e1237afbe90b15f9}"

if [[ ! -d "$T3_DIR/.git" ]]; then
  echo "error: $T3_DIR is not a git checkout" >&2
  exit 1
fi

PATCHED_PATHS=(
  apps/server/src/orchestration-v2/EffectWorker.ts
  apps/server/src/orchestration-v2/ProviderSessionManager.ts
  apps/server/src/server.ts
  apps/web/src/components/ChatView.tsx
  apps/web/src/components/chat/ChatComposer.tsx
  apps/web/src/components/chat/ComposerControlsBar.tsx
  apps/web/src/components/settings/ToolsSettingsPanel.tsx
  apps/web/src/components/settings/useAvailableSettingsSearchItems.ts
)

echo "verify desktop harness patches (T3 ref $REF)"
for rel in "${PATCHED_PATHS[@]}"; do
  git -C "$T3_DIR" checkout "$REF" -- "$rel"
done
find "$T3_DIR/apps/web" -name '*.rej' -delete 2>/dev/null || true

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