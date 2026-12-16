# Daily use

Start with the [PowerShell quick start](../README.md#quick-start). Review [privacy](PRIVACY.md) before opening a workspace. A GitHub Actions zip can also install the launcher: extract `aethel-windows-launcher`, run `install.ps1`, and keep that folder in place. The `aethel-windows-desktop` artifact installs **Aethel** as a Windows desktop app in `%LOCALAPPDATA%\Programs\Aethel`. That install uses `%APPDATA%\aethel`, `%USERPROFILE%\.aethel`, the `aethel` command, and backend port 4783, and it can stay beside the other desktop app. Desktop sessions start the local context-mode server by default. The first session runs `context-mode setup` for the agents it finds, which writes that plugin's hooks into those agents' config. Aethel does not use the context-mode gateway.

## Sessions

Run `aethel` from the project folder. Press F5 or enter `/sessions` for saved sessions. Use `/resume SESSION_ID` with the full ID. Ctrl+N or `/new` clears the selection and the next submission starts a session. Use `/rename Import audit` once a session exists. Enter sends, Shift+Enter inserts a newline and `/exit` quits. To create a session without a model turn, use the shell.

```powershell
aethel sessions create "Review importer"
aethel sessions list
aethel sessions rename SESSION_ID "Import audit"
aethel resume SESSION_ID
```

The project key derives from the resolved launch directory. Return to the same directory after restarting. Keep workspace paths stable. If using `--project`, use a unique, consistent value per project. `/handoff` previews the portable context, normally the objective and up to three recent turns, shortened when space is tight. `/compact` reduces future portable history to the latest turn. A restarted worker can lose native thread context.

## Model and routing

Use `/mode manual` and `/provider codex`. F3 opens models. F4 selects effort. `/mode smart balanced` uses the qualified Codex route. `/route PROMPT` previews the selection without contacting a model. Eligibility describes routing only. Login and quota can still block a turn. Run `aethel doctor` in PowerShell for current readiness and check the response footer for the actual route. OpenCode and Antigravity cannot run daily tasks. No cross-provider continuation is supported in this beta.

## Review a change

Use a separate project outside the Aethel checkout. Choose one to eight existing Python or JSON files. Use regular, single-link UTF-8 text files up to 256 KiB, forward slashes and double quotes for filenames with spaces. Hidden and protected paths are excluded.

```text
/edit price.py prices.json -- Change the unit price from 2 to 3 in both files
/diff
/apply FULL_DIGEST_FROM_DIFF
/test
/diff
/rollback FULL_DIGEST_FROM_INVERSE_DIFF
/test
```

Only `/edit` sends a model turn here. Read every hunk before typing either full digest. A new proposal supersedes a pending one. Wrong digests, stale bases, invalid syntax and ambiguous snippets block application. After applying, `/diff` shows the inverse, including after restart and resume. Each file replacement is atomic. A batch can stop between files. Inspect actual files before recovery. Rollback refuses unrelated changes to target files.

`/test` runs `python3 -B -m unittest discover -s tests` with WSL system Python on an isolated, networkless, read-only snapshot. Project virtual environments and external services are unavailable. Check the count and exit code. Zero tests provide no validation. The test deadline is 30 seconds and the host helper has 55 seconds. Failed tests leave rollback under your control.

## Harness preview (Aethel-on-T3)

Model-free helpers for the Approach B harness layer. They do not replace Textual daily use.

```powershell
aethel --json isolate-status --backend codex
aethel --json context present --db .aethel/context-index/demo.db --call-id demo1 --file big.log
aethel --json context search --db .aethel/context-index/demo.db --query error
```

`isolate-status` only reads an existing proof; run `aethel providers check codex` when you need a fresh probe. See [OVERNIGHT_PREVIEW.md](superpowers/OVERNIGHT_PREVIEW.md).

## Troubleshooting

| Symptom | What to do |
| --- | --- |
| Command missing or wrong installation | Check `Get-Command aethel.cmd`, add the managed directory to PATH or use `.\aethel.cmd` from the checkout. Use `aethel launcher status` to inspect conflicts. |
| Setup cannot build or stage files | Check `git --version`, `uv --version`, `npm.cmd --version` and `docker info`. Start the Linux engine and check package access. For a local official archive use `--codex-archive PATH` with the same install command. A hash mismatch requires the correct archive. Use a separate clean checkout for a conflicting runtime. |
| WSL or user check fails | Check `wsl -l -v` and `wsl -d Ubuntu-24.04 --exec /usr/bin/python3 --version`. Rerun setup with the correct distribution and ordinary user. Keep sandbox restrictions in place. |
| Login required | Run `aethel providers connect codex --wsl` and then `aethel doctor`. A Windows login alone is insufficient. The Linux file login must be private and owned by that account. |
| Isolation unavailable or stale | Run `aethel providers check codex` after covered source, kernel, user or runtime changes. Require verified isolation and a passing doctor. For missing files rerun the installer. |
| Quota exhausted | Wait for the account reset. Unknown quota means no current measurement. Aethel does not resubmit to a different provider. |
| Slow or stuck turn | Check `/perf`. Worker startup has a 120-second ceiling. Ordinary turns default to 90 seconds with preparation charged to the budget. Escape dismisses open menus first, then cancels. Ctrl+C cancels with no selection. Inspect `aethel runs inspect RUN_ID` before deciding whether to submit again. |
| Terminal rendering problems | Use `aethel interactive --plain`. The opening layout was tested at 44 columns by 13 rows and larger. |

## Uninstall

From the same checkout run `python setup_beta.py uninstall`. Remove the managed directory from your user PATH if you added it. This preserves the checkout, history, login, WSL account and Docker images. See [local records](PRIVACY.md#local-records).
