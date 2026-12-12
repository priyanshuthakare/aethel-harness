# Phase 3 failure-driven learning

## Phase 2 audit

The retained receipt recorded a correct baseline, zero observed tools, and three valid proposals with `kept_base=true` and `fell_back=false`. The proposal inventories contain only the original editable instructions. Their bytes match the seed. The aggregate label selected for delivery refers to a seed-equivalent adapter. All four editor calls returned, including Reflect. No experience entry was retained.

The pinned upstream evidence builder stages the task prompt, harness, rollout trajectories and deliverables when available. Compose and Reflect receive the candidate evidence appropriate to their stages. The builder excludes protected grader verdicts and refuses a proposal when no supplied rollout can be rendered. Editors can examine task performance through deliverables and trajectories. They do not receive the protected oracle or an authoritative correctness score. The successful stages are consistent with sufficient evidence being available to execute them. The retained artifacts do not establish the exact prompt or what each editor read.

Upstream accepts an unchanged tree as a valid result after normal spec validation. Reflect runs after a successful selection. The prompt calls for a supported reusable contrast and allows `NO_ENTRY` when there is none. The parser requires an `<experience>` block with nonempty cue, lesson and evidence, and the library rejects grader-verdict leakage. The add path does not require a positive score delta or a novel tree as a programmatic condition. The unchanged candidates make a supported contrast unlikely. The audit does not distinguish a deliberate abstention from a reply without a usable block. Raw provider transcripts remain excluded.

Local source references are `harness2/core/context.py`, `recursion.py`, `prompts.py`, `selection.py`, `schedule.py` and `library.py` under `upstream/harness2/`.

## Everyday use

Run from the workspace root. The ordinary task command uses one existing subscription-backed read-only Codex turn. It preserves the current permission profile and uses the approved routing adapter.

```powershell
python aethel.py templates
python aethel.py --project work run "Explain the reconciliation mismatch across the parser and importer" --workspace . --template software --skill repository-analysis
python aethel.py --project work runs list
python aethel.py --project work runs evaluate RUN_ID --score 0.5 --schema valid --constraints-met 2 --constraints-total 4 --source local-check --provenance "Frozen reconciliation fixture"
python aethel.py --project work runs feedback RUN_ID missed-requirement --cause skill --note "The output lacked the verification procedure" --provenance "My review of the task output"
python aethel.py --project work learn inspect RUN_ID
python aethel.py --project work learn list --repeats 2 --similarity 0.5 --slow-seconds 120
python aethel.py --project work learn propose RUN_ID --skill debugging --keyword reconciliation
python aethel.py --project work runs inspect RUN_ID
```

Templates provide task instructions for software, GTM, Clay, research and automation. They leave permission and network policy to the runtime. Feedback has user provenance and a typed verdict. Evaluations have a named source and fixed criteria provenance. The objective is persisted locally for new runs and used for comparison. Feedback, rubric results, and model answers remain outside context until the user explicitly records a verified memory entry.

The detector compares recent runs within one project using category, workspace, model, effort, profile and adapter. It combines structured evidence with repeated tool errors and measured outcomes. Missing context or an external provider failure produces a different recommendation from a user-attributed model limitation. A human attribution remains a hypothesis. Confidence is limited by the similarity rule and quality of evaluation evidence. Raw answers cannot affect decisions. No recommendation authorizes training.

The explicit proposal command adds one word from the recorded objective to a registered skill's routing rules. It requires relevant feedback, checks the routing effect on the recorded objective, and evaluates the draft on routing validation fixtures only. Promotion and rollback use the existing separate registry commands. These routing checks measure skill selection. They cannot establish work-task improvement. For a reusable workflow, use `memory add --kind procedural --status verified` after checking it locally.

## Baseline planning

```powershell
python aethel.py --project work --json learn plan python-train automation-train
```

This emits a repeatable digest for at most three acting starts and zero editor starts using the approved adapter, fixed provider configuration, and pinned task and scorer fingerprints. It reads training task text only and includes a checksum of the coordinator's training rubric. Test and validation task IDs are refused. It is a planning artifact without an execution command. Select cases because they represent real work or an observed weakness. Treat a successful baseline as a reason to stop. The fixed receipts evolution entry point is closed because that task demonstrated no learning opportunity. A future protected calibration runner and a task-specific live plan would each need separate authorization.



## Capability audit

| Capability | Status |
|---|---|
| Ordinary execution, workspace selection, bounded Codex subscription use, history and cancellation | Previously live-verified for read-only work. Phase 3 metadata and template paths verified with local tests. |
| Episodic, semantic, procedural and working memory | Local SQLite entries with scope, provenance, retention, export and deletion. Consolidation remains manual. |
| Context retrieval and skills | Verified project-scoped FTS and registered skill discovery. Selected skill Markdown is loaded as reference data. Scripted skill execution and a typed tool registry remain open. |
| Feedback, evaluation and opportunity review | Implemented and deterministically tested. No provider is called. |
| Adapter staging, comparison, approval and rollback | Verified for declarative keyword routing. Harness² artifact deployment and model-backed candidate comparison remain open. |
| Work-task benchmarks | Deterministic scoring exists. Feedback may cite an external evaluator. Live held-out execution needs its own isolation and approval. |
| MCP and external writes | Disabled. No connector execution validation or external authorization in this phase. |
| Git checkpoints | Managed metadata writes remain blocked. First-party snapshots and immutable receipts are local. |

Ordinary Codex uses the existing native read-only sandbox. That does not establish a protected filesystem boundary for unrelated files on the host. Do not use the ordinary task CLI as a held-out evaluator. Protected scoring stays on the coordinator. Learning and calibration commands pass no rubric to a model, and the verified Hermit rehearsal isolates its rubric and held-out paths.

## Installed Hermit methods

The pinned 0.2.0 source contains all four alternatives below. The staged Linux runtime includes Hermit and Harness². The GEPA, SkillOpt and RRSI extras are absent from that runtime. The pinned framework supports `llm: {cli: codex, login: chatgpt}` for methods using `ctx.agent`, in a separate sandbox. A method-specific subscription path, aggregate meter and security checks would still need verification.

| Method | Cost drivers and dataset | Persistence and suitability |
|---|---|---|
| GEPA | Training minibatch plus validation, at least one reflection on a failing round and a second call for an unusable reply. Candidate evaluation adds acting calls on the minibatch and, on improvement, validation. The default skips perfect minibatches. | Retains instruction versions and selects a parent. The narrower fit for a reproducible instruction defect, once a model-free correction or routed skill has been tested. |
| SkillOpt | Training trajectories plus validation. Analyst, merge and rank work scales with batch size and alternatives. Default slow updates and final validation add calls. | Maintains best skill and updates across steps. A possible fit for a measured skill defect with enough examples and budget. |
| Continual Harness | Trajectories and reported failures. Default has four component passes and supports a minimum failure-signal threshold. | Updates policy, skills, subagents and memory in place with template validation. It has no score gate, so it would need independent candidate and regression control before deployment. |
| RRSI Adapter | At least analyst, proposer and critic roles for an actual round, plus configured smoke and candidate rollouts. Digest, repair, retries and variants increase use. | Records hypothesis and edit history and uses a noise and cost-aware replacement gate. Codex subscription roles are supported by the installed source. Better suited to larger, repeatable evaluation sets than the current evidence. |
| Harness² | Four acting and four editor starts in the verified one-task, depth-1 recipe. Reflect can retain a transferable record when upstream accepts it. | Useful if interacting harness choices produce measurable contrasts. The first two task receipts supply no reason for another recursive run. |

No alternative method was installed or trained. Local routing, software correction or procedural memory is the default intervention until ordinary task evidence supports a more expensive comparison. See the pinned method manifests and `upstream/hermit/docs/framework/agent-layers.md` for the CLI-backed learner path.
