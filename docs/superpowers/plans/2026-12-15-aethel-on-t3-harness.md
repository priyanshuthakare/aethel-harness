# Aethel-on-T3 Harness Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Deliver Aethel Harness as a layer on T3 Code’s control plane (Approach B): admission, isolation proofs, digest approvals, and harness-owned context-mode algorithms—without unmanaged provider plugins.

**Architecture:** T3 keeps Orchestrator/EventSink/EffectWorker, clients, and providers. New `@aethel/harness` (TS) + existing Python/WSL Hermit proofs gate turns. Context compaction is in-process FTS/index, not `context-mode` npm inside Codex.

**Tech Stack:** T3 monorepo (Node 26, pnpm, Effect 4, TypeScript), Aethel Python 3.12+ / WSL Hermit/`bwrap`, SQLite FTS5, Codex as sole daily backend.

## Global Constraints

- No live model-backed runs, smokes, or training without a fresh exact-plan digest approval from the owner.
- Daily backends remain Codex-only until isolation proofs match Aethel’s bar.
- Provider CLI spawn keeps `features.hooks=false` and empty unmanaged `mcp_servers`; only harness-injected tools allowed.
- Evaluation inputs, admission ledger, and sandbox binaries stay outside learner/worker mounts.
- Do not redistribute T3 trademarks; do not offer context-mode features as a hosted/managed service (ELv2).
- Prefer model-free tests; `python -m unittest discover -s tests` must stay green for retained Python kernel.
- Feature-flag all T3 wiring: `AETHEL_HARNESS=1` (env) / project setting `aethelHarness.enabled`.

**Pinned research refs:** T3 `c6ee9f783c3f941352473934e1237afbe90b15f9`; context-mode `350dd851b41b50dbfa0f908d738dffe36f5522bc`. Spec: `docs/superpowers/specs/2026-12-15-aethel-on-t3-design.md`.

---

## File map (target)

| Path | Responsibility |
|---|---|
| `docs/superpowers/specs/2026-12-15-aethel-on-t3-design.md` | Product/architecture truth |
| `docs/superpowers/plans/2026-12-15-aethel-on-t3-harness.md` | This plan |
| `packages/aethel-harness/` (in T3 sibling/fork workspace) | TS harness: admission, digest, context budget, policy types |
| `packages/aethel-harness/src/admission.ts` | SessionGate-equivalent leases |
| `packages/aethel-harness/src/digest.ts` | Patch staging + SHA-256 apply/rollback gate |
| `packages/aethel-harness/src/contextBudget.ts` | Pre/post tool gate + FTS index API |
| `packages/aethel-harness/src/isolation.ts` | Proof fingerprint check + spawn policy |
| `packages/aethel-harness/src/evalFence.ts` | Paths forbidden in worker mounts |
| `apps/server/src/aethel/` (T3) | Thin adapters from EffectWorker / ProviderSessionManager → harness |
| `src/aethel/isolate_rpc.py` (Aethel) | Stable CLI/RPC for proof status used by TS |
| `integrations/hermit/` | Unchanged authority for bwrap proofs (call, don’t rewrite first) |
| `tests/test_aethel_on_t3_contracts.py` | Cross-stack contract fixtures (JSON schemas / digests) |
| `.aethel/context-index/` | Local tool-output DBs (gitignored) |

Default workspace layout for implementation agents:

```text
~/src/aethel-harness/     # this repo
~/src/t3code/             # sibling clone of pingdotgg/t3code (MIT)
```

Do **not** vendor the full T3 tree into Aethel git in Phase 0.

---

### Task 0: Lock layout + scoring harness (docs only)

**Files:**
- Modify: `docs/PROJECT_STATE.md`, `docs/NEXT_ACTIONS.md`
- Create: `docs/superpowers/scorecards/2026-12-15-plan-score.md`

**Interfaces:**
- Consumes: design spec Approach B
- Produces: recorded decision default B; scorecard template used at end of plan iteration

- [ ] **Step 1: Record Approach B as working default**

Append to `docs/NEXT_ACTIONS.md` a short “Aethel-on-T3” section pointing at the spec/plan and stating B is the default until owner overrides.

- [ ] **Step 2: Write scorecard template**

Create `docs/superpowers/scorecards/2026-12-15-plan-score.md` with the ten parameters from the Outcome Scoring section below (empty scores).

- [ ] **Step 3: Commit**

```bash
git add docs/superpowers docs/PROJECT_STATE.md docs/NEXT_ACTIONS.md
git commit -m "docs: Aethel-on-T3 Approach B design and plan"
```

---

### Task 1: Cross-stack contract fixtures (Aethel repo, model-free)

**Files:**
- Create: `tests/fixtures/aethel_on_t3/admission_limits.json`
- Create: `tests/fixtures/aethel_on_t3/context_budget_constants.json`
- Create: `tests/test_aethel_on_t3_contracts.py`
- Note: `.gitignore` already ignores all of `/.aethel/`; context index lives under `.aethel/context-index/` with no extra ignore entry required

**Interfaces:**
- Consumes: `ROLE_LIMIT` from `src/aethel/session_gate.py`; design constants
- Produces: JSON fixtures the future TS package must match byte-for-byte on keys

- [ ] **Step 1: Write failing test for fixture presence and ROLE_LIMIT parity**

```python
# tests/test_aethel_on_t3_contracts.py
import json
import unittest
from pathlib import Path

from src.aethel.session_gate import ROLE_LIMIT

FIX = Path(__file__).resolve().parent / "fixtures" / "aethel_on_t3"

class ContractFixtures(unittest.TestCase):
    def test_admission_limits_match_session_gate(self):
        data = json.loads((FIX / "admission_limits.json").read_text())
        self.assertEqual(data["acting"], ROLE_LIMIT["acting"])
        self.assertEqual(data["editor"], ROLE_LIMIT["editor"])
        self.assertEqual(data["daily_turn"], {"acting": 1, "editor": 0})

    def test_context_budget_constants_keys(self):
        data = json.loads((FIX / "context_budget_constants.json").read_text())
        for key in (
            "OUTPUT_CAP", "REPLACE_TRIGGER_BYTES", "REPLACE_RETURN_BYTES",
            "STATE_BUDGET", "RRF_K",
        ):
            self.assertIn(key, data)
        self.assertEqual(data["OUTPUT_CAP"], 16384)
        self.assertEqual(data["REPLACE_TRIGGER_BYTES"], 4096)
        self.assertGreaterEqual(data["REPLACE_RETURN_BYTES"], 512)
        self.assertEqual(data["STATE_BUDGET"], 2048)
```

- [ ] **Step 2: Run test — expect FAIL (missing fixtures)**

```bash
python -m unittest tests.test_aethel_on_t3_contracts -v
```

Expected: FAIL with FileNotFoundError or assertion on missing path.

- [ ] **Step 3: Add fixtures + gitignore**

`tests/fixtures/aethel_on_t3/admission_limits.json`:

```json
{"acting": 4, "editor": 4, "daily_turn": {"acting": 1, "editor": 0}}
```

`tests/fixtures/aethel_on_t3/context_budget_constants.json`:

```json
{
  "OUTPUT_CAP": 16384,
  "REPLACE_TRIGGER_BYTES": 4096,
  "REPLACE_RETURN_BYTES": 512,
  "REPLACE_CHUNK_BYTES": 48,
  "STATE_BUDGET": 2048,
  "RRF_K": 60,
  "SEARCH_REPLY_HITS": 5,
  "EXEC_TIMEOUT_MS": 600000
}
```

- [ ] **Step 4: Run tests — expect PASS**

```bash
python -m unittest tests.test_aethel_on_t3_contracts -v
python -m unittest discover -s tests
```

- [ ] **Step 5: Commit**

```bash
git add tests/fixtures/aethel_on_t3 tests/test_aethel_on_t3_contracts.py
git commit -m "test: add Aethel-on-T3 cross-stack contract fixtures"
```

---

### Task 2: Python `ContextBudgetStore` prototype (algorithm port, model-free)

**Files:**
- Create: `src/aethel/context_budget.py`
- Create: `tests/test_context_budget.py`

**Interfaces:**
- Consumes: constants from fixture JSON
- Produces:
  - `class ContextBudgetStore`
  - `def decide_pre_tool(name: str, input_bytes: int, ranged: bool) -> dict` → `{"action":"allow"|"deny_rewrite","reason":str}`
  - `def present_tool_result(call_id: str, text: str) -> str` → original or stub+handle
  - `def search(query: str, limit: int = 5) -> list[dict]`

- [ ] **Step 1: Write failing tests**

```python
# tests/test_context_budget.py
import tempfile
import unittest
from pathlib import Path

from src.aethel.context_budget import ContextBudgetStore, load_constants

class ContextBudgetTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = Path(self.tmp.name) / "context.db"
        self.store = ContextBudgetStore(self.db, load_constants())

    def tearDown(self):
        self.tmp.cleanup()

    def test_small_result_passthrough(self):
        out = self.store.present_tool_result("c1", "hello")
        self.assertEqual(out, "hello")

    def test_large_result_is_stubbed_and_searchable(self):
        blob = ("error: boom\n" * 5000)
        self.assertGreater(len(blob.encode()), 4096)
        presented = self.store.present_tool_result("c2", blob)
        self.assertLess(len(presented.encode()), len(blob.encode()) // 2)
        self.assertIn("c2", presented)
        hits = self.store.search("boom")
        self.assertTrue(hits)
        self.assertEqual(hits[0]["call_id"], "c2")

    def test_pre_tool_denies_unranged_huge_read(self):
        decision = self.store.decide_pre_tool("Read", input_bytes=100_000, ranged=False)
        self.assertEqual(decision["action"], "deny_rewrite")
```

- [ ] **Step 2: Run — expect FAIL (import error)**

```bash
python -m unittest tests.test_context_budget -v
```

- [ ] **Step 3: Implement minimal store**

Implement `src/aethel/context_budget.py` using stdlib `sqlite3` with FTS5 if available; if FTS5 missing in CI, fall back to `LIKE` and skip search relevance assertions behind a helper — but prefer FTS5 (Aethel already requires SQLite FTS5 per README).

Behavior:
- `present_tool_result`: if `len(text.encode()) <= REPLACE_TRIGGER_BYTES`, return text; else insert full text, return a stub containing `call_id`, byte length, and ≤ `REPLACE_RETURN_BYTES` of BM25/first-chunk preview plus instruction to call search.
- `decide_pre_tool`: if name case-insensitive `Read` and not `ranged` and `input_bytes > OUTPUT_CAP`, return `deny_rewrite`.

- [ ] **Step 4: Run tests — expect PASS**

```bash
python -m unittest tests.test_context_budget -v
```

- [ ] **Step 5: Commit**

```bash
git add src/aethel/context_budget.py tests/test_context_budget.py
git commit -m "feat: harness-owned context budget store (context-mode algorithms)"
```

---

### Task 3: Isolation status CLI for TS consumers (model-free)

**Files:**
- Create: `src/aethel/isolate_status.py`
- Modify: `src/aethel/cli.py` (subcommand `isolate-status --json`)
- Create: `tests/test_isolate_status.py`

**Interfaces:**
- Consumes: `wsl_codex.PROOF` (`.aethel/security/wsl-codex.json`) and `wsl_codex.fingerprint()` / ready check patterns already used by `wsl_codex` (do not re-hash ad hoc)
- Produces: JSON `{ "ok": bool, "backend": "codex", "fingerprint": str|null, "reason": str }`

- [ ] **Step 1: Failing test for JSON shape**

```python
import unittest
from aethel.isolate_status import status_for_backend

class IsolateStatusTests(unittest.TestCase):
    def test_unknown_backend_not_ok(self):
        s = status_for_backend("antigravity")
        self.assertFalse(s["ok"])
        self.assertEqual(s["backend"], "antigravity")
        self.assertIn("reason", s)

    def test_codex_missing_proof_file_not_ok(self, tmp_path=None):
        s = status_for_backend("codex", proof_path="/nonexistent/wsl-codex.json")
        self.assertFalse(s["ok"])
        self.assertIsNone(s["fingerprint"])
```

- [ ] **Step 2: Implement using existing helpers**

```python
# conceptual — call into wsl_codex rather than duplicating hash lists
from . import wsl_codex

def status_for_backend(backend, proof_path=None):
    if backend != "codex":
        return {"ok": False, "backend": backend, "fingerprint": None,
                "reason": "daily harness allows Codex only"}
    # If proof_path given (tests), read that file; else use wsl_codex readiness
    ...
```

Wire `aethel isolate-status --backend codex --json`. Exit 0 always for inspection; `ok` encodes readiness. **Never** start a provider or run `check_isolation()` probe from this command (read existing proof only).

- [ ] **Step 3: unittest + commit**

```bash
python -m unittest tests.test_isolate_status -v
git add src/aethel/isolate_status.py src/aethel/cli.py tests/test_isolate_status.py
git commit -m "feat: isolate-status JSON for T3 harness gating"
```

---

### Task 4: Scaffold `@aethel/harness` in sibling T3 checkout (TS, offline)

**Files (in `~/src/t3code` or agent worktree — not necessarily committed to Aethel):**
- Create: `packages/aethel-harness/package.json`
- Create: `packages/aethel-harness/src/admission.ts`
- Create: `packages/aethel-harness/src/admission.test.ts`
- Create: `packages/aethel-harness/src/constants.ts` (copy numbers from Aethel fixtures)

**Interfaces:**
- Consumes: `admission_limits.json` values
- Produces:
  - `export type Role = "acting" | "editor"`
  - `export class AdmissionService { reserve(role: Role): Lease; finish(leaseId: string, outcome: string): void }`

- [ ] **Step 1: Create package with vitest/vp test matching T3 conventions**

`packages/aethel-harness/package.json`:

```json
{
  "name": "@aethel/harness",
  "private": true,
  "type": "module",
  "exports": {
    ".": "./src/index.ts",
    "./admission": "./src/admission.ts",
    "./digest": "./src/digest.ts",
    "./contextBudget": "./src/contextBudget.ts",
    "./isolation": "./src/isolation.ts"
  },
  "scripts": {
    "test": "vp test run src"
  }
}
```

Register the package in the T3 `pnpm-workspace.yaml` packages glob if not already covered by `packages/*`.

- [ ] **Step 2: Failing test — daily turn cannot reserve editor**

```ts
import { expect, test } from "vitest"
import { AdmissionService } from "./admission.ts"

test("daily policy allows one acting and zero editor", () => {
  const gate = AdmissionService.daily()
  const lease = gate.reserve("acting")
  expect(lease.role).toBe("acting")
  expect(() => gate.reserve("editor")).toThrow(/editor/)
})
```

- [ ] **Step 3: Implement in-memory SQLite or map-backed ledger**

Start in-memory; persistence path configurable. Enforce daily caps `{acting:1,editor:0}` and absolute caps `{acting:4,editor:4}`.

- [ ] **Step 4: Run package tests**

```bash
cd /path/to/t3code && vp test run packages/aethel-harness/src/admission.test.ts
```

- [ ] **Step 5: Record patch instructions in Aethel docs**

Add `docs/superpowers/patches/t3-aethel-harness-scaffold.md` describing exact files added in the T3 tree (Aethel repo documents the patch; T3 changes live in the sibling fork until ownership decides).

- [ ] **Step 6: Commit Aethel doc side**

```bash
git add docs/superpowers/patches
git commit -m "docs: record T3 @aethel/harness scaffold patch"
```

---

### Task 5: Wire EffectWorker gate behind flag (T3 sibling)

**Files (T3):**
- Create: `apps/server/src/aethel/HarnessGate.ts`
- Create: `apps/server/src/aethel/HarnessGate.test.ts`
- Modify: `apps/server/src/orchestration-v2/EffectWorker.ts` at the existing `case "provider-turn.start":` branch (currently ~line 277: `return startRun(effect, effect.request.runId, willRetry)...`)

**Exact seam (verified against T3 `c6ee9f78`):**

```ts
// apps/server/src/orchestration-v2/EffectWorker.ts  (conceptual patch)
case "provider-turn.start":
  return Effect.gen(function* () {
    yield* HarnessGate.assertCanStartTurn({
      threadId: effect.threadId,
      runId: effect.request.runId,
      // read from ServerSettings / project setting aethelHarness.enabled
      aethelHarnessEnabled: yield* readAethelHarnessEnabled(),
      backend: "codex", // resolve from provider instance; daily allowlist Codex only
    })
    return yield* startRun(effect, effect.request.runId, willRetry)
  }).pipe(
    Effect.mapError(
      (cause) =>
        new OrchestrationEffectExecutionError({
          effectId: effect.id,
          effectType: effect.request.type,
          cause,
        }),
    ),
  )
```

Do **not** put harness I/O inside `Orchestrator.ts` (pure command→event). Prefer EffectWorker; if start logic grows, a secondary hook at the top of `ProviderTurnStartService` start path is allowed but must remain behind the same flag.

**Interfaces:**
- Consumes: `@aethel/harness` `AdmissionService`, `IsolationStatusPort` (injectable; default shells `aethel isolate-status --backend codex --json`)
- Produces:
  - `export class HarnessBlocked extends Schema.TaggedError<HarnessBlocked>()("HarnessBlocked", { reason: Schema.String })`
  - `assertCanStartTurn(input): Effect<Lease, HarnessBlocked>`

- [ ] **Step 1: Unit test — flag off skips checks**

```ts
test("flag off is no-op", async () => {
  const port = { status: async () => ({ ok: false, backend: "codex", fingerprint: null, reason: "no" }) }
  await Effect.runPromise(HarnessGate.assertCanStartTurn({
    aethelHarnessEnabled: false,
    backend: "codex",
    threadId: "t",
    runId: "r",
    isolation: port,
    admission: AdmissionService.daily(),
  }))
})
```

- [ ] **Step 2: Unit test — flag on + ok=false blocks**

Expect `HarnessBlocked` with reason from port.

- [ ] **Step 3: Unit test — flag on + ok=true reserves acting lease and returns lease id**

- [ ] **Step 4: Implement HarnessGate + EffectWorker case patch**

On turn completion / failure paths that already finalize runs, call `admission.finish(leaseId, outcome)` from the same EffectWorker ownership that today finalizes provider turns (pair with existing `RunFinalizationService` hooks—document the exact finish call site in the patch note; if uncertain, finish in a `Effect.ensuring` around `startRun`).

- [ ] **Step 5: Run focused T3 tests; do not run full `-r test`**

```bash
vp test run apps/server/src/aethel/HarnessGate.test.ts
vp run check:changed
```

- [ ] **Step 6: Register setting `aethelHarness.enabled` (default false)**

Follow T3 server settings patterns in `apps/server/src/serverSettings.ts` (or the project-settings module used for per-project overrides). Requirements:
- Environment override `AETHEL_HARNESS=1` forces enabled for local dev.
- Unavailable settings target must not fall back across environments (T3 settings ownership rule).
- UI: a single project toggle later; v1 may be env-only if UI surface is deferred—but the setting key must exist and be readable from EffectWorker.

- [ ] **Step 7: Document in Aethel `docs/superpowers/patches/t3-effectworker-gate.md` + commit doc**

---

### Task 5b: Eval fence fixture (Aethel, model-free)

**Files:**
- Create: `tests/fixtures/aethel_on_t3/eval_fence_paths.json`
- Create: `tests/test_eval_fence_fixture.py`
- Create (T3): `packages/aethel-harness/src/evalFence.ts` later consuming the same JSON

**Interfaces:**
- Produces: list of path globs / absolute prefixes that must never appear in acting sandbox mounts (benchmarks private dirs, admission DB, host auth dirs).

```json
{
  "forbidden_substrings": [
    "benchmarks/personal/private",
    "admissions.sqlite",
    ".aethel/security",
    "host-auth"
  ],
  "notes": "Mirrors SECURITY.md / runner_common probe_absent intent; expand with exact WSL paths per deploy."
}
```

- [ ] **Step 1: Test that fixture loads and contains `admissions.sqlite` and `benchmarks/personal/private`**

- [ ] **Step 2: Commit fixture + test**

---

### Task 6: Digest approval port (shared semantics)

**Files:**
- Create: `tests/test_digest_contract.py` (golden vectors around existing `integrations.hermit.project_patch.approval_digest`)
- Create: `tests/fixtures/aethel_on_t3/digest_vectors.json`
- Create (T3 later): `packages/aethel-harness/src/digest.ts` matching vectors
- Do **not** reimplement a second digest algorithm in Python — export/document the existing one

**Canonical algorithm (verified in `integrations/hermit/project_patch.py`):**

```python
def approval_digest(proposal):
    return digest(json.dumps(proposal, sort_keys=True, separators=(",", ":")).encode())
```

Batch digests used by `edits.save` hash the whole batch object (session, action, changes[]) the same way via `approval_digest(batch)`. Apply requires `args == [exact_digest]` (`edits.py`).

**Interfaces (TS mirror):**
- `approvalDigest(proposal: unknown): string` — SHA-256 hex of `JSON.stringify` with sorted keys and compact separators matching Python `separators=(",", ":")`
- `assertApplyAllowed(provided: string, expected: string): void` — throws unless byte-identical hex

- [ ] **Step 1: Golden vectors test in Python**

```python
import json
import unittest
from integrations.hermit.project_patch import approval_digest

class DigestContractTests(unittest.TestCase):
    def test_batch_digest_stable(self):
        batch = {
            "session": "s1",
            "action": "apply",
            "changes": [{
                "project": "p", "root": "/tmp/p", "path": "a.py",
                "base": "x\n", "replacement": "y\n", "source_run": "r1",
            }],
        }
        d1 = approval_digest(batch)
        d2 = approval_digest(json.loads(json.dumps(batch)))
        self.assertEqual(d1, d2)
        self.assertEqual(len(d1), 64)
        fixture = json.loads(Path("tests/fixtures/aethel_on_t3/digest_vectors.json").read_text())
        self.assertEqual(approval_digest(fixture["batch"]), fixture["digest"])
```

- [ ] **Step 2: Generate fixture once from Python, commit vector + test**

- [ ] **Step 3: Implement TS `approvalDigest` against the same fixture (sibling T3 package); reject wrong digest in unit test**

- [ ] **Step 4: Document that UI apply buttons must send the full 64-hex digest (phone approval included)—no prefix match**

---

### Task 7: Provider spawn / MCP policy (Codex daily)

**Two realities (do not confuse them):**

1. **Aethel Python Codex CLI** (`src/aethel/codex.py` `command()`): forces  
   `-c mcp_servers={}` `-c features.hooks=false` `-c features.apps=false` `-c features.plugins=false`  
   `-c features.skill_mcp_dependency_install=false` `-c features.multi_agent=false` `-c features.multi_agent_v2=false`.
2. **T3 Codex path** is primarily **App Server** via `CodexDriver.ts` + `effect-codex-app-server`, not that argv list. MCP/tool injection for sessions is assembled in `ProviderSessionManager.ts` (MCP project merge ~L518–676: `mcpProject`, `EMPTY_MCP_PROVIDER_SESSION_TOOLS`, `resolveAgentTools`).

**Files:**
- Create: `packages/aethel-harness/src/spawnPolicy.ts` (pure policy)
- Create: `packages/aethel-harness/src/spawnPolicy.test.ts`
- Modify (T3, flag on): `apps/server/src/orchestration-v2/ProviderSessionManager.ts` MCP assembly block (~L518–676) to call policy when `aethelHarness.enabled`
- Doc: `docs/superpowers/patches/t3-mcp-policy.md` mapping Aethel CLI flags → T3 MCP allowlist

**Interfaces:**

```ts
export type McpPolicyInput = {
  aethelHarnessEnabled: boolean
  configuredServerNames: ReadonlyArray<string>
  harnessServerNames: ReadonlyArray<string> // e.g. ["aethel-context"]
}
export function selectMcpServers(input: McpPolicyInput): ReadonlyArray<string>
// When harness enabled: intersection with harnessServerNames only (fail closed to [] if none).
// When harness disabled: return configuredServerNames unchanged.
```

- [ ] **Step 1: Unit-test `selectMcpServers` — harness on drops non-harness servers**

- [ ] **Step 2: Unit-test harness off is identity**

- [ ] **Step 3: Patch ProviderSessionManager MCP assembly behind flag; document line range in patch note**

- [ ] **Step 4: Add Python regression that `Codex.command` still contains the seven `-c` lockdown flags (protect Aethel CLI path during coexistence)**

```python
# tests/test_codex_lockdown_flags.py
from aethel.codex import Codex
# assert all lockdown -c fragments remain in Codex(...).command(workspace, profile)
```

- [ ] **Step 5: Model-free only; no Codex process start**

---

### Task 8: ContextBudget on tool-result boundary (T3)

**Files (T3):**
- Create: `apps/server/src/aethel/ToolResultPresenter.ts`
- Create: `apps/server/src/aethel/ToolResultPresenter.test.ts`
- Modify: `apps/server/src/orchestration-v2/ProviderSessionManager.ts` where native `turn_item.updated` / `command_output.delta` events are handled (verified hotspots ~lines 3137–3455 in T3 `c6ee9f78`)

**Exact seam intent:** After a tool/command produces text that would re-enter the model-visible turn item, call:

```ts
const presented = aethelHarnessEnabled
  ? toolResultPresenter.present({ callId, text: raw })
  : raw
```

Never put full raw tool bodies onto client bounded snapshots (T3 already routes command output through `CommandOutputHub.ts`—keep that; ContextBudget is for **provider/model context**, not for resurrecting bodies on the wire).

**Interfaces:**
- `present({ callId: string, text: string }): string`
- `search({ query: string, limit?: number }): ReadonlyArray<{ callId: string; snippet: string }>`
- Backing store: SQLite under environment data dir `userdata/aethel-context/<projectKey>/context.db` (not `~/.context-mode`, not Aethel verified memory DB)

- [ ] **Step 1: Unit test — 20KB tool output → presented UTF-8 size ≤ 2KB and `search("boom")` hits**

- [ ] **Step 2: Unit test — harness flag off returns raw unchanged**

- [ ] **Step 3: Wire ProviderSessionManager path behind flag; add regression asserting snapshot transport still omits raw bodies (reuse existing bounded snapshot tests patterns)**

- [ ] **Step 4: Local microbench 256KiB replace; record p95 in `docs/superpowers/scorecards/context-budget-bench.md` (target ≤40ms; if miss, document actual and do not fake pass)**

- [ ] **Step 5: Commit T3 patch notes under Aethel `docs/superpowers/patches/t3-tool-result-presenter.md`**

---

### Task 9: Migration checklist + beta coexistence

**Files:**
- Create: `docs/superpowers/checklists/t3-parity.md`

**Dual-path rule:** Python Textual/`aethel` CLI remains the **default daily product** until the checklist is 10/10. T3+harness is **opt-in only** via `AETHEL_HARNESS=1` / `aethelHarness.enabled`. Never demote Textual because the plan exists.

Checklist items (each must be checked before Textual demotion):

1. `aethel isolate-status --backend codex --json` ok true after `providers check codex`
2. T3 turn with harness flag blocks when proof missing
3. Digest apply refuses wrong digest (Python and TS vectors)
4. Context budget stubs large outputs on fixture set (20KB → ≤2KB presented)
5. Unmanaged hooks/MCP absent from spawn policy tests
6. `python -m unittest discover -s tests` green on the Aethel checkout
7. No Antigravity/OpenCode daily enablement
8. Privacy doc updated for `.aethel/context-index/`
9. Trademark: UI strings say Aethel Harness, not T3 branding in Aethel distributions
10. Owner license decision still recorded as open

**CI for this workstream (model-free):**

```bash
python -m unittest tests.test_aethel_on_t3_contracts tests.test_context_budget tests.test_isolate_status tests.test_digest_contract tests.test_eval_fence_fixture -v
python -m unittest discover -s tests
```

Do not require `vp run -r test` on T3. Use `vp test run <files>` + `vp run check:changed` only.

- [ ] **Step 1: Write checklist file with dual-path rule + CI commands**

- [ ] **Step 2: Commit**

---

### Task 10: Outcome scoring pass (plan quality)

**Files:**
- Modify: `docs/superpowers/scorecards/2026-12-15-plan-score.md`

- [ ] **Step 1: Score the ten parameters honestly (0–10 each)**

- [ ] **Step 2: Compute weighted completion %**

- [ ] **Step 3: If &lt; 95%, fix plan gaps (missing seams, vague tasks, license silence) and rescore**

- [ ] **Step 4: Stop implementation expansion once plan score ≥ 95%; remaining work is execution of Tasks 1+**

---

## Outcome Scoring (brutally honest parameters)

Weights sum to 100. Score each 0–10; contribution = score/10 * weight.

| ID | Parameter | Weight | What “10” means |
|---|---|---|---|
| P1 | Architecture clarity | 12 | Reader can draw Approach B box diagram without ambiguity |
| P2 | Seam accuracy | 12 | Named T3/Aethel files match real paths and ownership |
| P3 | Invariant preservation | 15 | All AGENTS/SECURITY non-negotiables mapped to a task |
| P4 | T3 agent-handling fidelity | 10 | Orchestrator purity, EffectWorker I/O, capabilities model respected |
| P5 | context-mode bake-in correctness | 12 | Explicitly rejects provider plugin; algorithms + constants + store split |
| P6 | Task executability | 12 | Early tasks have tests, commands, expected fail/pass |
| P7 | License/risk honesty | 8 | MIT/ELv2/trademark/not-a-sandbox called out with mitigations |
| P8 | Measurable success | 8 | Numeric gates for stubbing, proofs, suite green |
| P9 | Migration realism | 6 | Coexistence with Python beta; no fantasy big-bang |
| P10 | YAGNI / scope control | 5 | Out-of-scope list prevents mobile rewrite, Antigravity, training |

**Completion %** = sum(contributions). Stop planning iteration at ≥ 95%. Execution of Tasks 1–9 is separate and will have its own scorecard later.

---

## Risks (do not paper over)

1. **T3 Orchestrator.ts ~20k LOC** — wrapping EffectWorker is safer than editing decision logic; still high regression risk → feature flag + focused tests only.
2. **Stack split (Python proofs + TS control plane)** — isolate-status must be boring and versioned or the gate will flake.
3. **ELv2** — legal review before shipping any vendored context-mode source; clean-room preferred for distribution.
4. **False “fastest”** — hook-based plugins regress latency; in-process gate is mandatory.
5. **Owner license still open** — no public release packaging in this plan.
6. **Approach A temptation** — full fork will stall; stay on B until owner explicitly chooses A.

---

## Execution handoff

Plan saved to `docs/superpowers/plans/2026-12-15-aethel-on-t3-harness.md`.

**Recommended execution:** Subagent-driven development, one task per agent, starting at Task 1 after owner confirms Approach B (or after overnight default B stands).

**Not started in this planning pass:** large T3 code edits, live Codex turns, npm publish, trademark/UI rebrand.
