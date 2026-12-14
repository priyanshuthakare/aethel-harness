# Aethel Harness

Use Aethel from your project directory to chat, resume a session or review a proposed change. The terminal keeps local SQLite history. Model tools get read-only snapshots through verified WSL boundaries.

## Start on this Windows installation

From any project directory in PowerShell, run the checkout launcher directly.

```powershell
& 'E:\opensource_projects\aethel-harness\aethel.cmd'
```

For the short command in the current shell, run the following once, then use `aethel` from a project folder.

```powershell
$env:Path = 'E:\opensource_projects\aethel-harness;' + $env:Path
aethel
```

Use `/help`, `/route explain the importer`, `/sessions`, `/rename NAME`, and `/resume SESSION_ID`. See [installation and daily use](docs/DAILY_USE.md) for a fresh checkout, WSL prerequisites, project scopes, and the exact approval workflow. See [verification](docs/V1.md) for test coverage and [startup measurements](docs/PERFORMANCE.md).

## Provider status

| Provider | Daily scope |
| --- | --- |
| Codex | Existing WSL ChatGPT login. Interactive turns require the persistent protected runner. The host can apply reviewed Python and JSON changes after digest approval. Multi-file tests used a fake provider. Earlier live evidence covers a single timeout fixture. |
| OpenCode | Chat-only, one-shot Plan mode with an explicitly authorized provider. A previous Muse greeting succeeded. Native retries were observed on synthetic errors. |
| Antigravity | Discovery only. Same-UID processes could read a dummy credential in the isolation test. |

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

Ordinary runs use one selected backend. Aethel does not automatically resubmit failed interactive turns. The host writes project files only through the separately approved edit workflow. Live validation and training require exact plan approval.

Keep the SQLite directory private and avoid entering credentials in prompts or memory. See the [security scope](docs/SECURITY.md), [verification record](docs/TEST_RESULTS.md), and [recovery steps](docs/NEXT_ACTIONS.md).
