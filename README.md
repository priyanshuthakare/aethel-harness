# Aethel Harness

A local CLI for bounded Codex tasks, project-scoped memory, skill routing and evaluated adapter versions. The Windows smoke test used an existing ChatGPT subscription login and completed in one Codex session. The official Hermit and Harness² offline demos passed in a pinned Linux Docker image.

[Daily use](docs/DAILY_USE.md) covers the terminal and the WSL Codex and OpenCode backends. [Performance and diagnostics](docs/PERFORMANCE.md) covers `/perf`, offline measurements and the approval-only live plan.

## Provider status

| Provider | Verified scope and current gate |
| --- | --- |
| Codex | The planner, read-only builder, and separately approved patch application were verified on the timeout fixture only. The patch changed `request_timeout_seconds` from 15 to 20 on a temporary copy. |
| OpenCode | The bounded WSL sandbox checks pass. Live Zen free-tier turns are blocked by the reported free usage limit. Managed WSL attempts timed out without provider output, so their exact failure cause remains unconfirmed. |
| Antigravity | Discovery only. Live execution remains blocked because agent-controlled processes with the same UID can read the staged OAuth credential. |

Next steps are to preserve the fixture evidence, wait until Zen free usage is available before seeking approval for another bounded OpenCode turn, and verify an independent Antigravity credential boundary before enabling execution. [Current evidence and next steps](docs/PROJECT_STATE.md#next-steps)

## Start

Use Python 3.12 or newer with SQLite FTS5 and the official Codex CLI installed. Noninteractive CLI commands work with standard-library Python; the interactive Textual + Rich TUI uses the project `.venv` (`textual>=8.0.0`, `uv.lock`) with automatic plain REPL fallback (`--plain`) when Textual is absent. Use the same OS account that owns your Codex login.

```powershell
Set-Location E:\opensource_projects\aethel-harness
codex login status
python aethel.py doctor
python aethel.py init
python aethel.py config validate
python aethel.py --project my-project run "Explain this repository's startup path" --workspace . --timeout 90
```

If Codex reports no login, run `codex login` interactively and choose ChatGPT. An API-key login is rejected. The default model is `gpt-6.2-sol`, discovered through the authenticated Codex app-server catalog on this machine. To select another model available to your Codex account, set `AETHEL_CODEX_MODEL` in the shell before starting a run. Profiles select reasoning effort. The execution profile uses the provider default effort.

## Work with runs and memory

```powershell
python aethel.py --project my-project runs list
python aethel.py --project my-project runs inspect RUN_ID
python aethel.py --project my-project runs cancel RUN_ID
python aethel.py --project my-project memory add "The demo uses SQLite" --source user --provenance "Verified in the application config" --status verified
python aethel.py --project my-project memory search SQLite
python aethel.py --project my-project memory export
python aethel.py --project my-project memory delete MEMORY_ID
python aethel.py skills list
```

Use `--json` before the command for compact output. State defaults to `.aethel/` in this checkout. Use `--state PATH` to select a separate database. Give independent projects distinct `--project` values. Only verified and non-restricted memory from the selected project enters prompts. Use `--no-memory` to omit it and `--skill SKILL_ID` to select a skill explicitly.

## Evaluate routing changes

An adapter is a JSON object whose keys are registered skill IDs and whose values are arrays of lowercase routing keywords. A supplied keyword list replaces that skill's default list. Stage the file, evaluate the candidate ID printed by the CLI, and inspect the diff before explicitly approving it.

```powershell
python aethel.py adapters stage ROUTES_JSON_FILE
python aethel.py evaluate CANDIDATE_ID
python aethel.py adapters diff seed CANDIDATE_ID
python aethel.py adapters promote CANDIDATE_ID --approve
python aethel.py adapters rollback seed --approve
```

Promotion reruns a deterministic comparison and requires an improvement with zero per-task regressions. The score measures skill selection. It cannot establish better model answers. Run `python aethel.py evolve` for the current learning capability error.

## Run the upstream demos

Start Docker Desktop's Linux engine, then run:

```powershell
python aethel.py hermit status
python aethel.py hermit offline
python aethel.py hermit harness2-demo
python aethel.py hermit prepare
python aethel.py hermit network-check
python aethel.py hermit budget-check
python aethel.py hermit credential-check --nested
python aethel.py hermit guard-check
python aethel.py hermit exec-check
python aethel.py hermit network-check --native
python aethel.py hermit auth-check --linux-user aethel
python aethel.py evolve --plan
python aethel.py evolve --preview
python aethel.py evolve --rehearse
python aethel.py evolve --preflight --linux-user aethel
```

The commands exercise the upstream implementations without model access. Docker verification artifacts are stored under `.aethel/hermit/` and WSL probe reports under `.aethel/`. Rebuild instructions, source pins and live-learning prerequisites are in [Hermit setup](docs/HERMIT.md).

## Interactive Aethel terminal

Use `.\aethel.cmd` from the Windows checkout, `sh bin/aethel` in WSL, or install the reversible user-level launcher (`python aethel.py launcher install --wsl`). The terminal-native Textual + Rich TUI (`ansi-dark`/`ansi-light` themes, transparent terminal background, borderless transcript, inline tool activity, compact composer, and single-line footer) supports a searchable provider picker (`F2`), searchable model picker (`F3`, distinguishing `prior_live_verification` from `account_available`, `free_tier`, and `metered_api`), reasoning selector (`F4`), session browser and portable cross-provider handoffs (`F5`), optional hidden-by-default session sidebar (`Ctrl+B` / `/sidebar`), `$EDITOR` composer (`Ctrl+G`), `Ctrl+X` leader chords, command palette (`Ctrl+P`), slash autocomplete, streaming Markdown, and turn cancellation (`Ctrl+C`). [Daily use](docs/DAILY_USE.md) and the [Phase 4 verification record](docs/PHASE4.md) describe the WSL backends and their isolation checks.

## Review and improve everyday runs

Use `runs feedback` to record a user correction, `runs evaluate` to enter measured results, and `learn inspect` to review local recommendations. The fixed live learning pilot is closed. The [Phase 3 guide](docs/PHASE3.md) shows ordinary task templates, feedback, validation-only proposals and baseline planning.

## Verify and troubleshoot

```powershell
python -m unittest discover -s tests
python -m compileall -q src aethel.py
python aethel.py --project smoke runs list
```

A run uses one local read-only Codex session with approval prompts, hooks, apps, plugins and subagents disabled. It stores a summary, tool event counts, reported usage and the redacted final answer. The agent cannot write project artifacts through this CLI. Subscription usage limits come from Codex. Aethel enforces concurrency and time limits and does not retry the session.

Keep the SQLite directory private and avoid entering credentials in prompts or memory. See the [security scope](docs/SECURITY.md), [verification record](docs/TEST_RESULTS.md), and [recovery steps](docs/NEXT_ACTIONS.md).
