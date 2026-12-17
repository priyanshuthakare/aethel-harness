#!/usr/bin/env bash
# Clone or reuse T3 Code (MIT) next to Aethel and wire the Aethel harness package.
# Does not start model sessions. Does not rebrand T3 trademarks.
# Does not commit vendor/t3code (see .gitignore /vendor/).
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
T3_DIR="${AETHEL_T3_DIR:-$ROOT/vendor/t3code}"
T3_REF="${AETHEL_T3_REF:-c6ee9f783c3f941352473934e1237afbe90b15f9}"
HARNESS_PKG="$ROOT/packages/aethel-harness"
AETHEL_SRC_DIR="$ROOT/docs/superpowers/patches/t3-apps-server-aethel"
GATE_SRC="$AETHEL_SRC_DIR/HarnessGate.ts"
EFFECT_PATCH="$ROOT/docs/superpowers/patches/effectworker-provider-turn-start.diff"
PSM_PATCH="$ROOT/docs/superpowers/patches/provider-session-manager-aethel.diff"
EVAL_FENCE_PATCH="$ROOT/docs/superpowers/patches/eval-fence-provider-session.diff"

echo "Aethel root: $ROOT"
echo "T3 target:  $T3_DIR (ref $T3_REF)"

# DigestApproval RuntimeRequest wire: fail closed until a real userProvidedDigest/expected
# pair exists on respond (see docs/superpowers/patches/t3-digest-apply.md).
# Checked before any vendor mutation so a refused flag does not partially apply.
if [[ "${AETHEL_APPLY_DIGEST_PATCH:-0}" == "1" ]]; then
  echo "error: AETHEL_APPLY_DIGEST_PATCH=1 refused — no safe RuntimeRequest digest call-site yet" >&2
  echo "  investigated: RuntimeRequestService.respond + ProviderSessionManager respondToRuntimeRequest (~L3088)" >&2
  echo "  respond carries decision/feedback/answers only; inventing digests would be a false gate" >&2
  echo "  placeholder: docs/superpowers/patches/digest-approval-runtime-request.diff" >&2
  echo "  see: docs/superpowers/patches/t3-digest-apply.md" >&2
  exit 1
fi

if [[ ! -d "$HARNESS_PKG" ]]; then
  echo "error: missing $HARNESS_PKG — build packages/aethel-harness first" >&2
  exit 1
fi

mkdir -p "$(dirname "$T3_DIR")"

resolve_existing_t3() {
  local candidate
  for candidate in "${AETHEL_T3_SOURCE:-}" /tmp/research/t3code /tmp/t3code; do
    if [[ -n "${candidate}" && -d "${candidate}/.git" && -f "${candidate}/apps/server/src/orchestration-v2/EffectWorker.ts" ]]; then
      printf '%s\n' "$(cd "$candidate" && pwd)"
      return 0
    fi
  done
  return 1
}

if [[ ! -e "$T3_DIR" ]]; then
  if EXISTING="$(resolve_existing_t3)"; then
    echo "reusing existing T3 checkout: $EXISTING (symlink -> $T3_DIR)"
    ln -s "$EXISTING" "$T3_DIR"
  else
    echo "cloning T3 (blobless) into $T3_DIR"
    git clone --filter=blob:none https://github.com/pingdotgg/t3code.git "$T3_DIR"
  fi
elif [[ -L "$T3_DIR" ]]; then
  echo "T3 already linked: $T3_DIR -> $(readlink -f "$T3_DIR")"
elif [[ -d "$T3_DIR/.git" ]]; then
  echo "T3 checkout already present at $T3_DIR"
else
  echo "error: $T3_DIR exists but is not a git checkout or symlink" >&2
  exit 1
fi

# Pin ref when the tree is a real checkout we can move (symlink targets included).
if git -C "$T3_DIR" rev-parse --git-dir >/dev/null 2>&1; then
  current="$(git -C "$T3_DIR" rev-parse HEAD 2>/dev/null || true)"
  if [[ "$current" != "$T3_REF" ]]; then
    git -C "$T3_DIR" fetch --depth 1 origin "$T3_REF" 2>/dev/null \
      || git -C "$T3_DIR" fetch --depth 1 origin
    git -C "$T3_DIR" checkout --detach "$T3_REF" 2>/dev/null \
      || git -C "$T3_DIR" checkout --detach origin/main
  else
    echo "T3 already at $T3_REF"
  fi
fi

# Link harness package into T3 packages/ (pnpm-workspace packages/* picks it up).
# Replace a stale symlink so T3 typechecks the checkout that ran setup.
mkdir -p "$T3_DIR/packages"
HARNESS_LINK="$T3_DIR/packages/aethel-harness"
if [[ -L "$HARNESS_LINK" ]]; then
  current="$(readlink -f "$HARNESS_LINK" 2>/dev/null || true)"
  want="$(readlink -f "$HARNESS_PKG")"
  if [[ "$current" != "$want" ]]; then
    ln -sfn "$HARNESS_PKG" "$HARNESS_LINK"
    echo "relinked packages/aethel-harness -> $HARNESS_PKG (was $current)"
  else
    echo "packages/aethel-harness already linked to $HARNESS_PKG"
  fi
elif [[ ! -e "$HARNESS_LINK" ]]; then
  ln -s "$HARNESS_PKG" "$HARNESS_LINK"
  echo "linked packages/aethel-harness -> $HARNESS_PKG"
else
  echo "packages/aethel-harness already present"
fi

# Ensure apps/server depends on the workspace package (pnpm Node 26 installs)
SERVER_PKG="$T3_DIR/apps/server/package.json"
if [[ -f "$SERVER_PKG" ]] && command -v python3 >/dev/null 2>&1; then
  python3 - "$SERVER_PKG" <<'PY'
import json, sys
from pathlib import Path
p = Path(sys.argv[1])
data = json.loads(p.read_text())
deps = data.setdefault("dependencies", {})
if deps.get("@aethel/harness") != "workspace:*":
    deps["@aethel/harness"] = "workspace:*"
    p.write_text(json.dumps(data, indent=2) + "\n")
    print("added apps/server dependency @aethel/harness workspace:*")
else:
    print("apps/server already depends on @aethel/harness")
PY
fi

# Keep the Effect-free Aethel package out of T3 fmt/lint (node:test, no Effect).
VITE_CFG="$T3_DIR/vite.config.ts"
if [[ -f "$VITE_CFG" ]] && command -v python3 >/dev/null 2>&1; then
  python3 - "$VITE_CFG" <<'PY'
from pathlib import Path
import sys
p = Path(sys.argv[1])
text = p.read_text()
needle = '"packages/aethel-harness/**"'
if needle in text:
    print("vite.config.ts already ignores packages/aethel-harness")
else:
    old = '''    ignorePatterns: [
      ".repos/**",'''
    new = '''    ignorePatterns: [
      "packages/aethel-harness",
      "packages/aethel-harness/**",
      ".repos/**",'''
    if old not in text:
        raise SystemExit("vite.config.ts fmt ignorePatterns block not found")
    text = text.replace(old, new, 1)
    old = '''    ignorePatterns: [
      ".repos",'''
    new = '''    ignorePatterns: [
      "packages/aethel-harness",
      "packages/aethel-harness/**",
      ".repos",'''
    if old not in text:
        raise SystemExit("vite.config.ts lint ignorePatterns block not found")
    text = text.replace(old, new, 1)
    p.write_text(text)
    print("vite.config.ts ignores packages/aethel-harness for fmt/lint")
PY
fi

# Install Effect-free Aethel adapters into T3 server tree
mkdir -p "$T3_DIR/apps/server/src/aethel"
REQUIRED_ADAPTERS=(HarnessGate.ts AethelHarnessSettings.ts McpPolicy.ts ToolResultPresenter.ts EvalFence.ts)
OPTIONAL_ADAPTERS=(PreToolGate.ts DigestApproval.ts AethelContextMcp.ts)
for adapter in "${REQUIRED_ADAPTERS[@]}"; do
  if [[ ! -f "$AETHEL_SRC_DIR/$adapter" ]]; then
    echo "error: missing adapter source $AETHEL_SRC_DIR/$adapter" >&2
    exit 1
  fi
  cp "$AETHEL_SRC_DIR/$adapter" "$T3_DIR/apps/server/src/aethel/$adapter"
  echo "installed apps/server/src/aethel/$adapter"
done
for adapter in "${OPTIONAL_ADAPTERS[@]}"; do
  if [[ -f "$AETHEL_SRC_DIR/$adapter" ]]; then
    cp "$AETHEL_SRC_DIR/$adapter" "$T3_DIR/apps/server/src/aethel/$adapter"
    echo "installed apps/server/src/aethel/$adapter"
  fi
done
DESKTOP_UI_ADAPTERS=(
  HarnessThreadState.ts
  HarnessTurnHooks.ts
  HarnessHttp.ts
  HarnessWorkspace.ts
  HarnessProjectCheck.ts
  HarnessLessonPersistence.ts
  HarnessEffectWorkerBridge.ts
  HarnessEffectWorkerGate.ts
)
for adapter in "${DESKTOP_UI_ADAPTERS[@]}"; do
  if [[ -f "$AETHEL_SRC_DIR/$adapter" ]]; then
    cp "$AETHEL_SRC_DIR/$adapter" "$T3_DIR/apps/server/src/aethel/$adapter"
    echo "installed apps/server/src/aethel/$adapter"
  fi
done
WEB_AETHEL_SRC="$ROOT/docs/superpowers/patches/t3-apps-web-aethel"
if [[ -d "$WEB_AETHEL_SRC" ]]; then
  mkdir -p "$T3_DIR/apps/web/src/components/aethel"
  cp -a "$WEB_AETHEL_SRC/"*.ts "$WEB_AETHEL_SRC/"*.tsx "$T3_DIR/apps/web/src/components/aethel/" 2>/dev/null || true
  echo "installed apps/web/src/components/aethel/* (desktop harness UI modules)"
fi
WEB_PKG="$T3_DIR/apps/web/package.json"
if [[ -f "$WEB_PKG" ]] && command -v python3 >/dev/null 2>&1; then
  python3 - "$WEB_PKG" <<'PY'
import json, sys
from pathlib import Path
p = Path(sys.argv[1])
data = json.loads(p.read_text())
deps = data.setdefault("dependencies", {})
if deps.get("@aethel/harness") != "workspace:*":
    deps["@aethel/harness"] = "workspace:*"
    p.write_text(json.dumps(data, indent=2) + "\n")
    print("added apps/web dependency @aethel/harness workspace:*")
else:
    print("apps/web already depends on @aethel/harness")
PY
fi
# Fail closed if EvalFence (or any required adapter) did not land
for adapter in "${REQUIRED_ADAPTERS[@]}"; do
  if [[ ! -f "$T3_DIR/apps/server/src/aethel/$adapter" ]]; then
    echo "error: adapter copy failed for apps/server/src/aethel/$adapter" >&2
    exit 1
  fi
done

apply_marked_patch() {
  local label="$1"
  local marker="$2"
  local target="$3"
  local patch_file="$4"
  local env_flag="$5"
  if [[ "${!env_flag:-0}" != "1" ]]; then
    echo "$label patch not applied (set $env_flag=1 to try)"
    echo "  patch file: $patch_file"
    return 0
  fi
  if [[ ! -f "$patch_file" ]]; then
    echo "error: $env_flag=1 but missing $label patch file: $patch_file" >&2
    exit 1
  fi
  if [[ ! -f "$target" ]]; then
    echo "error: $env_flag=1 but missing $label target: $target" >&2
    exit 1
  fi
  if grep -q "$marker" "$target"; then
    echo "$label already contains $marker — skip patch"
    return 0
  fi
  if ! command -v patch >/dev/null 2>&1; then
    echo "error: $env_flag=1 but patch(1) not found; cannot apply $label" >&2
    exit 1
  fi
  if ! (cd "$T3_DIR" && patch -p1 --forward < "$patch_file"); then
    echo "error: $label patch did not apply cleanly; see $patch_file" >&2
    exit 1
  fi
  if ! grep -q "$marker" "$target"; then
    echo "error: $env_flag=1 but $label marker '$marker' missing after apply" >&2
    exit 1
  fi
  echo "$label patch applied"
}

echo "DigestApproval RuntimeRequest patch not applied (set AETHEL_APPLY_DIGEST_PATCH=1 fails closed until digest pair exists)"

# Optional: apply EffectWorker + ProviderSessionManager patches (idempotent markers)
apply_marked_patch \
  "EffectWorker" \
  '#region aethel-harness' \
  "$T3_DIR/apps/server/src/orchestration-v2/EffectWorker.ts" \
  "$EFFECT_PATCH" \
  AETHEL_APPLY_EFFECTWORKER_PATCH

apply_marked_patch \
  "ProviderSessionManager" \
  '#region aethel-harness-mcp' \
  "$T3_DIR/apps/server/src/orchestration-v2/ProviderSessionManager.ts" \
  "$PSM_PATCH" \
  AETHEL_APPLY_PROVIDER_SESSION_PATCH

apply_marked_patch \
  "EvalFence" \
  '#region aethel-harness-eval-fence' \
  "$T3_DIR/apps/server/src/orchestration-v2/ProviderSessionManager.ts" \
  "$EVAL_FENCE_PATCH" \
  AETHEL_APPLY_EVAL_FENCE_PATCH

HARNESS_HTTP_PATCH="$ROOT/docs/superpowers/patches/server-aethel-harness-http.diff"
apply_marked_patch \
  "AethelHarnessHttp" \
  'AethelHarnessHttp' \
  "$T3_DIR/apps/server/src/server.ts" \
  "$HARNESS_HTTP_PATCH" \
  AETHEL_APPLY_HARNESS_HTTP_PATCH

WEB_CHATVIEW_PATCH="$ROOT/docs/superpowers/patches/t3-apps-web-chatview-harness.diff"
if [[ "${AETHEL_APPLY_WEB_HARNESS_UI:-0}" == "1" ]]; then
  if [[ ! -f "$WEB_CHATVIEW_PATCH" ]]; then
    echo "error: AETHEL_APPLY_WEB_HARNESS_UI=1 but missing $WEB_CHATVIEW_PATCH" >&2
    exit 1
  fi
  if ! command -v patch >/dev/null 2>&1; then
    echo "error: AETHEL_APPLY_WEB_HARNESS_UI=1 but patch(1) not found" >&2
    exit 1
  fi
  web_harness_wired() {
    grep -q "useAethelHarnessDesktop" "$T3_DIR/apps/web/src/components/ChatView.tsx" 2>/dev/null &&
      grep -q "AethelHarnessComposerControl" "$T3_DIR/apps/web/src/components/chat/ComposerControlsBar.tsx" 2>/dev/null &&
      grep -q "AethelHarnessSettingsSection" "$T3_DIR/apps/web/src/components/settings/ToolsSettingsPanel.tsx" 2>/dev/null
  }
  if (cd "$T3_DIR" && patch -p1 --forward < "$WEB_CHATVIEW_PATCH"); then
    echo "web harness UI integration patch applied"
  elif web_harness_wired; then
    echo "web harness UI integration already present — skip patch"
  else
    echo "error: web harness UI patch did not apply cleanly (ChatView/composer/tools wiring missing)" >&2
    exit 1
  fi
  if ! web_harness_wired; then
    echo "error: web harness UI wiring incomplete after patch" >&2
    exit 1
  fi
  find "$T3_DIR/apps/web" -name '*.rej' -delete 2>/dev/null || true
fi

TURN_HOOKS_PATCH="$ROOT/docs/superpowers/patches/effectworker-harness-turn-hooks.diff"
apply_marked_patch \
  "EffectWorkerHarnessTurnHooks" \
  'HarnessTurnHooks.onTurnGateStart' \
  "$T3_DIR/apps/server/src/orchestration-v2/EffectWorker.ts" \
  "$TURN_HOOKS_PATCH" \
  AETHEL_APPLY_HARNESS_TURN_HOOKS_PATCH

PATCH_DIR="$ROOT/docs/superpowers/patches"
mkdir -p "$PATCH_DIR"
cat > "$PATCH_DIR/t3-local-link.md" <<EOF
# Local T3 + Aethel harness link

Generated by \`scripts/setup_t3_harness.sh\`.

- T3 checkout: \`$T3_DIR\`
- Ref requested: \`$T3_REF\`
- Harness package linked at \`packages/aethel-harness\`
- Adapters: \`apps/server/src/aethel/{HarnessGate,AethelHarnessSettings,McpPolicy,ToolResultPresenter,EvalFence,PreToolGate,DigestApproval,AethelContextMcp}.ts\`
- Pre-tool: single adapter \`PreToolGate.ts\` (\`DecidePreTool.ts\` removed as duplicate)
- Digest RuntimeRequest apply: \`AETHEL_APPLY_DIGEST_PATCH=1\` fails closed until digest pair exists (see t3-digest-apply.md)

Next:
1. Node 22 is enough for \`@aethel/harness\` tests; full T3 \`vp\` may want Node 26.
2. \`cd packages/aethel-harness && npm test\` (from Aethel root or the linked path).
3. Set \`AETHEL_HARNESS=1\` only after EffectWorker + ProviderSessionManager patches are applied.
4. Apply patches (fails if a requested patch is missing or does not land):
   \`AETHEL_APPLY_EFFECTWORKER_PATCH=1 AETHEL_APPLY_PROVIDER_SESSION_PATCH=1 AETHEL_APPLY_EVAL_FENCE_PATCH=1 bash scripts/setup_t3_harness.sh\`
5. \`AETHEL_APPLY_DIGEST_PATCH=1\` is intentionally fail-closed until RuntimeRequest carries userProvidedDigest/expected.
6. Keep Aethel Textual as default until live T3 desktop + clean \`vp check\` land (model-free parity is 10/10).
EOF

echo "setup complete"
echo "run harness package tests: (cd \"$HARNESS_PKG\" && npm test)"
echo "T3 full install is optional and may require Node 26 + pnpm vp"
