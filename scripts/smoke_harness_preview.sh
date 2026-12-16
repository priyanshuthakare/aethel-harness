#!/usr/bin/env bash
# Model-free wake-up smoke for Aethel-on-T3 Approach B′ preview.
# No live model sessions. Exit nonzero on any failed check.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

fail=0
pass() { printf 'PASS  %s\n' "$*"; }
bad()  { printf 'FAIL  %s\n' "$*"; fail=1; }

echo "=== Aethel harness smoke (Approach B′, model-free) ==="

# 1) Python focused contracts
if PYTHONPATH=src python3 -m unittest \
  tests.test_aethel_on_t3_contracts \
  tests.test_context_budget \
  tests.test_isolate_status \
  -q; then
  pass "python focused unittest"
else
  bad "python focused unittest"
fi

# 2) Full Python suite (hermit-archive cases skip when missing)
if PYTHONPATH=src python3 -m unittest discover -s tests -q; then
  pass "python discover -s tests"
else
  bad "python discover -s tests"
fi

# 3) TS harness package
if (cd packages/aethel-harness && npm test >/tmp/aethel-harness-npm-test.log 2>&1); then
  pass "packages/aethel-harness npm test"
else
  bad "packages/aethel-harness npm test (see /tmp/aethel-harness-npm-test.log)"
fi

# 4) B′ gate demo (built-in providers + full-access; unknown driver blocked)
if node --experimental-strip-types --experimental-sqlite \
  scripts/demo_harness_gate_block.mjs >/tmp/aethel-gate-block.log 2>&1; then
  pass "demo_harness_gate_block (B′ providers)"
else
  bad "demo_harness_gate_block (see /tmp/aethel-gate-block.log)"
fi

# 4b) ContextBudgetStore FTS demo (~20KB → stub + search)
if node --experimental-strip-types --experimental-sqlite \
  scripts/demo_context_store.mjs >/tmp/aethel-context-store.log 2>&1; then
  pass "demo_context_store (FTS)"
else
  bad "demo_context_store (see /tmp/aethel-context-store.log)"
fi

# 4c) Pre-tool gate: unranged Read over OUTPUT_CAP
if node --experimental-strip-types --experimental-sqlite \
  scripts/demo_pretool_gate.mjs >/tmp/aethel-pretool.log 2>&1; then
  pass "demo_pretool_gate"
else
  bad "demo_pretool_gate (see /tmp/aethel-pretool.log)"
fi

# 4d) Digest apply: wrong digest refused, matching digest allowed
if node --experimental-strip-types \
  scripts/demo_digest_apply.mjs >/tmp/aethel-digest-apply.log 2>&1; then
  pass "demo_digest_apply"
else
  bad "demo_digest_apply (see /tmp/aethel-digest-apply.log)"
fi

# 4e) aethel-context search helpers (AETHEL_CONTEXT_DB + MCP-ish tool call)
if node --experimental-strip-types --experimental-sqlite \
  scripts/demo_aethel_context_search.mjs >/tmp/aethel-context-search.log 2>&1; then
  pass "demo_aethel_context_search"
else
  bad "demo_aethel_context_search (see /tmp/aethel-context-search.log)"
fi

# 4f) aethel-context stdio MCP server (tools/list + tools/call)
if node --experimental-strip-types --experimental-sqlite \
  scripts/demo_aethel_context_mcp.mjs >/tmp/aethel-context-mcp.log 2>&1; then
  pass "demo_aethel_context_mcp"
else
  bad "demo_aethel_context_mcp (see /tmp/aethel-context-mcp.log)"
fi

# 4g) MCP launch policy: inject context-mode by default
if node --experimental-strip-types --experimental-sqlite \
  scripts/demo_mcp_launch_policy.mjs >/tmp/aethel-mcp-launch.log 2>&1; then
  pass "demo_mcp_launch_policy"
else
  bad "demo_mcp_launch_policy (see /tmp/aethel-mcp-launch.log)"
fi

# 4h) Pinned context-mode MCP handshake and large-Read hook
if node --experimental-strip-types \
  scripts/demo_context_mode.mjs >/tmp/aethel-context-mode.log 2>&1; then
  pass "demo_context_mode"
else
  bad "demo_context_mode (see /tmp/aethel-context-mode.log)"
fi

# 5) Settings key resolution (env + overlay)
tmpdir="$(mktemp -d)"
overlay="$tmpdir/t3-harness-settings.json"
printf '%s\n' '{ "enabled": true }' >"$overlay"
if AETHEL_HARNESS_SETTINGS_PATH="$overlay" node --experimental-strip-types -e '
import { resolveAethelHarnessEnabled, AETHEL_HARNESS_SETTING_KEY } from "./packages/aethel-harness/src/index.ts"
if (AETHEL_HARNESS_SETTING_KEY !== "aethelHarness.enabled") process.exit(2)
if (!resolveAethelHarnessEnabled({ env: {}, settingEnabled: true })) process.exit(3)
if (resolveAethelHarnessEnabled({ env: {}, settingEnabled: false })) process.exit(4)
if (!resolveAethelHarnessEnabled({ env: { AETHEL_HARNESS: "1" }, settingEnabled: false })) process.exit(5)
'; then
  pass "aethelHarness.enabled resolution"
else
  bad "aethelHarness.enabled resolution"
fi
rm -rf "$tmpdir"

# 6) Patch artifacts present (including EvalFence adapter)
for f in \
  docs/superpowers/patches/effectworker-provider-turn-start.diff \
  docs/superpowers/patches/provider-session-manager-aethel.diff \
  docs/superpowers/patches/eval-fence-provider-session.diff \
  docs/superpowers/patches/t3-eval-fence.md \
  docs/superpowers/patches/t3-apps-server-aethel/HarnessGate.ts \
  docs/superpowers/patches/t3-apps-server-aethel/AethelHarnessSettings.ts \
  docs/superpowers/patches/t3-apps-server-aethel/McpPolicy.ts \
  docs/superpowers/patches/t3-apps-server-aethel/ContextModeSetup.ts \
  docs/superpowers/patches/t3-apps-server-aethel/ToolResultPresenter.ts \
  scripts/ensure_context_mode.mjs \
  scripts/demo_context_mode.mjs \
  third_party/context-mode/context-mode-2.2.20.tgz \
  docs/superpowers/patches/t3-apps-server-aethel/EvalFence.ts \
  docs/superpowers/patches/t3-apps-server-aethel/PreToolGate.ts \
  docs/superpowers/patches/t3-pretool-gate.md \
  docs/superpowers/patches/t3-apps-server-aethel/DigestApproval.ts \
  docs/superpowers/patches/t3-digest-apply.md \
  docs/superpowers/patches/digest-approval-runtime-request.diff \
  docs/superpowers/patches/t3-apps-server-aethel/AethelContextMcp.ts \
  docs/superpowers/patches/t3-aethel-context-mcp.md \
  scripts/aethel_context_mcp_server.mjs \
  scripts/demo_mcp_launch_policy.mjs
do
  if [[ -f "$f" ]]; then
    pass "artifact $f"
  else
    bad "missing $f"
  fi
done

# DecidePreTool.ts must stay removed (consolidated into PreToolGate.ts)
if [[ -f docs/superpowers/patches/t3-apps-server-aethel/DecidePreTool.ts ]]; then
  bad "DecidePreTool.ts must remain deleted (use PreToolGate.ts only)"
else
  pass "DecidePreTool.ts consolidated away"
fi

# 6b) EvalFence call-site patch must invoke assertMountPathsAllowedIfEnabled
if grep -q 'assertMountPathsAllowedIfEnabled' \
  docs/superpowers/patches/eval-fence-provider-session.diff \
  && grep -q 'aethel-harness-eval-fence' \
  docs/superpowers/patches/eval-fence-provider-session.diff; then
  pass "eval-fence patch call-site content"
else
  bad "eval-fence patch missing assertMountPathsAllowedIfEnabled / region marker"
fi

# 6b2) DigestApproval docs + adapter + placeholder must name assertApplyAllowedIfEnabled / sites / region
if grep -q 'assertApplyAllowedIfEnabled' \
  docs/superpowers/patches/t3-apps-server-aethel/DigestApproval.ts \
  && grep -q 'RuntimeRequestService.respond' docs/superpowers/patches/t3-digest-apply.md \
  && grep -q 'respondToRuntimeRequest' docs/superpowers/patches/t3-digest-apply.md \
  && grep -q 'aethel-harness-digest' docs/superpowers/patches/t3-digest-apply.md \
  && grep -q 'aethel-harness-digest' docs/superpowers/patches/digest-approval-runtime-request.diff; then
  pass "digest-approval docs + region marker content"
else
  bad "digest-approval missing assertApplyAllowedIfEnabled / RuntimeRequest sites / region marker"
fi

# 6b3) PreToolGate docs must point at single adapter + region marker
if grep -q 'decidePreToolIfEnabled' \
  docs/superpowers/patches/t3-apps-server-aethel/PreToolGate.ts \
  && grep -q 'aethel-harness-pretool' docs/superpowers/patches/t3-pretool-gate.md \
  && grep -q 'DecidePreTool' docs/superpowers/patches/t3-pretool-gate.md; then
  pass "pretool gate docs + region marker content"
else
  bad "pretool gate missing decidePreToolIfEnabled / region marker / consolidation note"
fi

# 6c) T3 adapter surface must not re-export WSL isolation helpers (B′)
if grep -E -q 'createCliIsolationPort|IsolationStatusPort|\bIsolationStatus\b' \
  docs/superpowers/patches/t3-apps-server-aethel/HarnessGate.ts; then
  bad "T3 HarnessGate.ts still re-exports WSL isolation symbols"
else
  pass "T3 HarnessGate.ts quarantines WSL isolation exports"
fi

# 7) Vendor adapters + optional apply-flag enforcement
T3_DIR="${AETHEL_T3_DIR:-$ROOT/vendor/t3code}"
AETHEL_VENDOR="$T3_DIR/apps/server/src/aethel"
if [[ -d "$AETHEL_VENDOR" ]]; then
  if [[ -f "$AETHEL_VENDOR/EvalFence.ts" ]]; then
    pass "vendor EvalFence adapter present"
  else
    bad "vendor aethel/ present but EvalFence.ts missing (re-run setup_t3_harness.sh)"
  fi
  if [[ -f "$AETHEL_VENDOR/HarnessGate.ts" ]]; then
    pass "vendor HarnessGate adapter present"
  else
    bad "vendor aethel/ present but HarnessGate.ts missing (re-run setup_t3_harness.sh)"
  fi
fi

if [[ -e "$T3_DIR/apps/server/src/orchestration-v2/EffectWorker.ts" ]]; then
  if grep -q '#region aethel-harness' "$T3_DIR/apps/server/src/orchestration-v2/EffectWorker.ts"; then
    pass "vendor EffectWorker harness region"
  elif [[ "${AETHEL_APPLY_EFFECTWORKER_PATCH:-0}" == "1" ]]; then
    bad "AETHEL_APPLY_EFFECTWORKER_PATCH=1 but EffectWorker harness region missing after apply"
  else
    echo "INFO  vendor EffectWorker present but unpatched (ok; apply with AETHEL_APPLY_EFFECTWORKER_PATCH=1)"
  fi
elif [[ "${AETHEL_APPLY_EFFECTWORKER_PATCH:-0}" == "1" ]]; then
  bad "AETHEL_APPLY_EFFECTWORKER_PATCH=1 but EffectWorker.ts not found under $T3_DIR"
fi

if grep -q 'applyHarnessMcpPolicy' \
  docs/superpowers/patches/t3-apps-server-aethel/McpPolicy.ts \
  && grep -q 'aethel-harness-mcp-launch' \
  docs/superpowers/patches/provider-session-manager-aethel.diff \
  && grep -q 'applyHarnessMcpPolicy' \
  docs/superpowers/patches/provider-session-manager-aethel.diff; then
  pass "mcp launch policy patch + adapter content"
else
  bad "mcp launch policy missing applyHarnessMcpPolicy / aethel-harness-mcp-launch"
fi

if [[ -e "$T3_DIR/apps/server/src/orchestration-v2/ProviderSessionManager.ts" ]]; then
  if grep -q '#region aethel-harness-mcp' "$T3_DIR/apps/server/src/orchestration-v2/ProviderSessionManager.ts"; then
    pass "vendor ProviderSessionManager harness region"
  elif [[ "${AETHEL_APPLY_PROVIDER_SESSION_PATCH:-0}" == "1" ]]; then
    bad "AETHEL_APPLY_PROVIDER_SESSION_PATCH=1 but ProviderSessionManager harness region missing after apply"
  else
    echo "INFO  vendor ProviderSessionManager present but unpatched (ok; apply with AETHEL_APPLY_PROVIDER_SESSION_PATCH=1)"
  fi
  if grep -q '#region aethel-harness-mcp-launch' "$T3_DIR/apps/server/src/orchestration-v2/ProviderSessionManager.ts"; then
    pass "vendor ProviderSessionManager MCP launch filter"
  elif grep -q '#region aethel-harness-mcp' "$T3_DIR/apps/server/src/orchestration-v2/ProviderSessionManager.ts"; then
    echo "INFO  vendor PSM MCP names filtered but launch list unpatched (re-apply AETHEL_APPLY_PROVIDER_SESSION_PATCH=1)"
  fi
  if grep -q '#region aethel-harness-eval-fence' "$T3_DIR/apps/server/src/orchestration-v2/ProviderSessionManager.ts"; then
    pass "vendor ProviderSessionManager eval-fence region"
  elif [[ "${AETHEL_APPLY_EVAL_FENCE_PATCH:-0}" == "1" ]]; then
    bad "AETHEL_APPLY_EVAL_FENCE_PATCH=1 but eval-fence region missing after apply"
  else
    echo "INFO  vendor ProviderSessionManager eval-fence unpatched (ok; apply with AETHEL_APPLY_EVAL_FENCE_PATCH=1)"
  fi
elif [[ "${AETHEL_APPLY_PROVIDER_SESSION_PATCH:-0}" == "1" || "${AETHEL_APPLY_EVAL_FENCE_PATCH:-0}" == "1" ]]; then
  bad "ProviderSessionManager apply flag set but ProviderSessionManager.ts not found under $T3_DIR"
fi

# Digest apply flag must fail closed (no invented digest sources on RuntimeRequest.respond)
if grep -q 'AETHEL_APPLY_DIGEST_PATCH' scripts/setup_t3_harness.sh; then
  pass "setup wires AETHEL_APPLY_DIGEST_PATCH"
else
  bad "setup_t3_harness.sh missing AETHEL_APPLY_DIGEST_PATCH fail-closed gate"
fi
if AETHEL_APPLY_DIGEST_PATCH=1 bash scripts/setup_t3_harness.sh >/tmp/aethel-digest-apply-flag.log 2>&1; then
  bad "AETHEL_APPLY_DIGEST_PATCH=1 must fail closed (see /tmp/aethel-digest-apply-flag.log)"
else
  if grep -qi 'refused\|no safe' /tmp/aethel-digest-apply-flag.log; then
    pass "AETHEL_APPLY_DIGEST_PATCH=1 fail-closed"
  else
    bad "AETHEL_APPLY_DIGEST_PATCH=1 failed without refusal message (see /tmp/aethel-digest-apply-flag.log)"
  fi
fi

echo "=== smoke done (fail=$fail) ==="
exit "$fail"
