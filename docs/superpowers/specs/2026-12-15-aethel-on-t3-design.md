# Aethel Harness on T3 Code — Design Spec

**Date:** 2026-12-15  
**Status:** Draft for owner review (Approach B default)  
**Sources:** Aethel checkout `/workspace`, T3 Code `@ c6ee9f783c3f941352473934e1237afbe90b15f9`, context-mode `@ 350dd851b41b50dbfa0f908d738dffe36f5522bc` (npm 2.2.20)

---

## 1. Problem

Aethel’s mature value is a **security / admission / approval kernel** (WSL + Hermit/`bwrap`, `SessionGate` leases, exact-plan digests, Codex-only daily gate, eval outside learner control). Its agent UI, multi-provider orchestration, remote surfaces, and worktree/thread model are thin or gated compared with T3 Code.

T3 Code’s mature value is a **fast multi-surface control plane** (Orchestrator → EventSink → EffectWorker, provider adapters, worktrees, remote/mobile). T3 explicitly is **not a sandbox**; full-scope clients ≈ shell as the environment user.

context-mode’s mature value is **keeping large tool I/O out of the model window** (hooks + MCP + local SQLite FTS5, ~99% byte reduction on large outputs). It is **Elastic-2.0**, not a library API, and its Code Mode “sandbox” isolates *output*, not the OS. Dropping the npm plugin into Aethel’s Codex path **contradicts** Aethel’s current policy (`features.hooks=false`, `mcp_servers={}`).

**Goal:** Build Aethel Harness **on top of** T3 Code: keep T3’s agent handling and UX; make Aethel the harness layer that makes it the fastest *and* safest daily path; bake context-mode **algorithms** into the harness (not the unmanaged plugin).

---

## 2. Chosen approach (B)

| Option | Summary | Verdict |
|---|---|---|
| A — Fork T3 as the product | Rebranded T3 monorepo; rewrite Aethel in TS | Deferred: huge merge tax; trademark/branding risk; kills working Python beta before seams exist |
| **B — T3 control plane + Aethel harness layer** | T3 owns UI/orchestration/providers; Aethel owns admission, digests, isolation proofs, eval integrity, harness-owned context compaction | **Chosen default** |
| C — Import T3 patterns into Python Aethel | Rebuild orchestrator in Python | Rejected for this goal: discards the T3 product surface the owner already likes |

**Approach B product shape**

```text
[Web / Desktop / Mobile clients]     ← T3 surfaces (keep)
            │ WS/RPC contracts
            ▼
[T3 apps/server orchestration-v2]    ← threads, turns, providers, checkpoints
            │ harness hooks at seams
            ▼
[Aethel Harness Layer]               ← NEW packages + Python sidecar where needed
  • AdmissionGate (SessionGate semantics)
  • ExactPlan / digest apply-rollback
  • IsolationLauncher (Hermit/bwrap / WSL proofs)
  • ContextBudget (context-mode algorithms, harness-owned)
  • EvalBoundary (held-out inputs outside learner)
            │
            ▼
[Provider processes: Codex daily; others gated]
```

Default overnight assumption: proceed with **B** unless the owner overrides to A or C.

---

## 3. Non-negotiable invariants (from Aethel)

1. Runtime binaries, sandbox args, permission profiles, and egress allowlists are **outside learner/adapter control**.
2. Admission ledger / sockets stay **outside worker mounts**.
3. Held-out answers, judges, and scoring stay **outside** acting/editor roles.
4. Live model-backed runs, smokes, and training require **exact-plan digest approval** (one-shot spend).
5. Ordinary beta path: **Codex only** until other backends pass the same isolation proof class.
6. No unrestricted Codex execution / trust bypasses.
7. Antigravity stays discovery-only until same-UID credential isolation is proven.
8. Persistent OpenCode ACP stays off daily routing until its live gate passes.
9. Raw tool I/O and reasoning are not stored as durable first-class DB payloads (summaries/counts only), except the new **tool-output index** which is local, project-scoped, and not learner-writable for policy.
10. Owner license for Aethel distribution remains open; do not publish binaries or rebrand T3 trademarks.

---

## 4. Architecture components

### 4.1 `aethel-harness` (TypeScript package in a T3-based workspace)

New package (name TBD: `@aethel/harness` or `packages/aethel-harness`) that T3 server imports at defined seams. It does **not** fork Orchestrator wholesale.

**Exports (conceptual):**

- `AdmissionService` — reserve/finish acting|editor leases; mirror `src/aethel/session_gate.py` semantics (`ROLE_LIMIT` acting:4 editor:4; daily turns acting:1 editor:0).
- `IsolationPolicy` — declares spawn requirements: proof fingerprint, allowlist egress, credential staging rules, hooks/MCP disabled at provider CLI unless harness injects its own tools.
- `DigestApproval` — stage patch → SHA-256 digest → apply/rollback only on full digest match (port of `edits.py` / `change_workflow.py` rules).
- `ContextBudgetGate` — PreTool deny/rewrite + PostTool index/replace + journal resume ≤ 2048 B (context-mode algorithm ports; constants start from context-mode defaults).
- `EvalFence` — paths and env that must never mount into acting sandboxes.

### 4.2 Python/WSL sidecar (keep, shrink)

Keep `integrations/hermit/` and proof generation (`aethel providers check codex`) as the **isolation authority** for Windows/WSL beta. The TS harness calls into a small stable RPC/CLI (`aethel-isolate`) rather than reimplementing `bwrap` proofs in Node on day one.

### 4.3 context-mode bake-in (harness-owned)

**Do not** `npm i context-mode` into Codex under Aethel.

Reimplement (or carefully vendor under legal review) these algorithms inside `ContextBudgetGate`:

| Mechanism | Behavior | Initial constants |
|---|---|---|
| Pre-tool gate | Deny unranged large Read / dump; rewrite to ranged read or harness `ctx_execute` | `OUTPUT_CAP=16384` |
| Post-tool replace | Chunk+FTS5 index; return BM25 snippets + handle | trigger `4096`, return budget start `512` (raise from context-mode’s 96 for quality; measure) |
| Code Mode | Script stdout only, under Hermit/bwrap + admission | timeout ≤ 600s; no host env preload |
| Compaction resume | Journal score → greedy whole rows ≤ budget | `STATE_BUDGET=2048` |
| Search | FTS5 BM25 + recency RRF | `RRF_K=60` |

Store under harness-owned path (e.g. `.aethel/context-index/<project-key>/context.db`), **separate** from Aethel verified semantic memory / T3 handoff stores.

**License:** Elastic-2.0 blocks offering substantial features as a hosted/managed service. Local-only index is the intended mode. Legal review before any redistribution of vendored source. Prefer clean-room port of documented algorithms + constants over wholesale copy if redistribution is planned.

### 4.4 T3 seams to wrap (ranked)

1. `packages/provider-core/src/server/ProviderHost.ts` / spawn path — inject isolation + disable unmanaged hooks/MCP.
2. `apps/server/src/orchestration-v2/EffectWorker.ts` — gate `provider-turn.start` with AdmissionService.
3. `apps/server/src/orchestration-v2/ProviderSessionManager.ts` — session open policy, MCP injection whitelist (harness tools only).
4. Tool-result path into model context (adapter streaming / turn items) — ContextBudgetGate PostTool replace.
5. `RuntimeRequest` / approval UI — map filesystem-mutating approvals to DigestApproval when Aethel mode is on.
6. `apps/server/src/mcp/toolkits/orchestrator/tools.ts` — gate `delegate_task` / thread spawn with admission + eval fence.
7. Managed policy (`apps/server/src/policy`) — ceiling: max runtime mode, allowed providers = Codex until proofs exist.
8. `ContextHandoffService.ts` — compose with ContextBudgetGate; do not double-stuff tool dumps into handoffs.

### 4.5 What T3 keeps owning

- Clients (web/desktop/mobile), contracts, reconnect, remote.
- Orchestrator event sourcing, checkpoints (hidden git refs), worktrees.
- Provider adapters and capability negotiation.
- Performance culture (wire budgets, CommandOutputHub, no raw bodies on snapshots).

### 4.6 What current Aethel Textual/CLI keeps (transition)

- Windows beta installer, doctor, model-free isolation proofs.
- Digest `/apply` `/rollback` for users who stay on Python TUI until T3-fronted path ships.
- Pilot/Harness² research paths remain digest-bound and **out of** the T3 daily path until separately approved.

---

## 5. Data flow (one turn, Aethel mode on)

1. Client sends turn → T3 command `message.dispatch`.
2. Orchestrator decides events + outbox `provider-turn.start` (unchanged purity: no I/O in decision).
3. EffectWorker, before spawn: `AdmissionService.reserve(acting)`; fail closed if ledger unavailable.
4. ProviderSessionManager opens/uses session with IsolationPolicy (proof OK, hooks off, harness MCP only).
5. Provider runs tools; each tool result passes ContextBudgetGate before re-entering model context.
6. Mutating apply path: stage → digest → user/phone approval with full digest → host apply (not model apply).
7. Turn ends → admission finish; checkpoint remains T3’s; tool-output index retained locally; raw dumps not written to Aethel run summary DB.

---

## 6. Performance strategy (“fastest”)

Preserve and measure both stacks’ strengths:

| Lever | Source | Action |
|---|---|---|
| Warm Codex App Server / prewarm | Aethel | Keep; expose as T3 session readiness |
| Greeting empty workspace / cache identity | Aethel | Keep for conversational turns |
| Wire budgets / CommandOutputHub | T3 | Keep; ContextBudgetGate reduces bodies further |
| Skip unmanaged plugin hooks | Aethel | Keep hooks off at provider; harness gate in-process |
| Context index hit path | context-mode idea | Target p95 PostTool replace ≤ 40ms for ≤256KiB (context-mode’s own GS6 is already borderline) |

**Honesty:** “Fastest harness” is not “enable every plugin.” Unmanaged context-mode hooks add latency and conflict with isolation. In-process gate + FTS is the speed path.

---

## 7. Security strategy (“best handling”)

| Gap in T3 | Aethel response |
|---|---|
| Not a sandbox | IsolationLauncher + proof fingerprint required for daily Codex |
| Runtime modes can be full shell | Managed policy ceiling + digest for apply; no fake permission modes |
| MCP/tools unbounded | Whitelist harness tools; block provider plugin installs |
| No exact-plan digests | DigestApproval for patches and live plans |
| No acting/editor admission ledger | AdmissionService outside mounts |
| Subagent/delegate sprawl | Cap concurrency; inherit parent mode; fence eval paths |

---

## 8. Migration plan (high level)

1. **Docs + contracts** (this spec + implementation plan) — no live model runs.
2. **Monorepo strategy:** private Aethel repo gains `vendor/t3` submodule **or** sibling checkout + `packages/aethel-harness` published for a T3 fork — decide in Task 0; default = **sibling checkout + thin integration branch**, not full T3 vendor in Aethel git (repo size / trademark).
3. **Harness package + tests offline** (admission, digest, context index) with zero provider starts.
4. **Wire EffectWorker gate** behind `AETHEL_HARNESS=1` feature flag.
5. **Codex daily path** through T3 + harness; keep Python CLI as fallback.
6. **Deprecate** Textual as primary UI only after parity checklist passes (see plan rubric).
7. Research pilots stay on Python path until re-approved.

---

## 9. Out of scope (YAGNI for v1 harness)

- Replacing T3 Connect / mobile apps.
- Enabling Antigravity or OpenCode on daily path.
- Hosting Context Mode Gateway or any managed context service.
- Autonomous multi-model routing (`AUTONOMOUS_MULTI_MODEL_ENABLED` stays false).
- Training / Harness² promotion into T3.
- Rebranding T3 trademarks; shipping Aethel under T3 name.

---

## 10. Success definition (product)

Aethel-on-T3 v1 is successful when:

1. A Codex turn through T3 with `AETHEL_HARNESS=1` refuses to start without a valid isolation proof and admission lease.
2. A staged file patch cannot apply without the full digest.
3. Tool outputs ≥4KiB are indexed; model-visible payload median reduction ≥90% on a fixed fixture set (local bench).
4. Zero unmanaged provider hooks/MCP servers in the daily Codex spawn args.
5. Existing Aethel model-free unit suite still passes for the Python kernel that remains.
6. No live model session occurs in CI without an explicit spent digest (same rule as today).

---

## 11. Open questions for owner

1. Confirm Approach **B** (or override to A/C).
2. Monorepo: sibling T3 checkout vs submodule vs hard fork.
3. Legal: clean-room context-mode algorithms vs vendored ELv2 source for local-only use.
4. Whether Textual beta remains supported for N releases after T3 front-end ships.

---

## 12. Spec self-review

- No TBD algorithm constants: initial numbers taken from context-mode `constants.ts` with documented return-budget raise.
- No contradiction: hooks stay off at provider; harness owns compaction in-process.
- Scope is one product slice: harness layer + Codex daily; not a full T3 rewrite.
- Ambiguity on monorepo layout called out as owner decision with a default.
