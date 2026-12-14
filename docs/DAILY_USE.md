# Daily use

## Install and launch

Use a checkout on a local drive and Python 3.12 or newer with SQLite FTS5. The standard library is enough for the plain terminal and local session operations. From the checkout run the following checks.

```powershell
python -m unittest discover -s tests
.\aethel.cmd config validate
.\aethel.cmd interactive --plain
```

For the Textual interface, use `uv sync --frozen --no-install-project` in the checkout if you have uv, or create `.venv` with `python -m venv .venv` and install `"textual>=8.0.0"` with `.\.venv\Scripts\python.exe -m pip install "textual>=8.0.0"`. The Windows launcher uses that environment automatically. Without Textual it opens the plain terminal.

For one-command access from another project, use the absolute checkout launcher or put the checkout on PATH. The following affects only the current shell.

```powershell
$env:Path = 'E:\opensource_projects\aethel-harness;' + $env:Path
aethel
```

For persistent access use the managed launcher below and add the directory shown by `launcher status` to your user PATH. Open a new terminal after changing PATH. In Ubuntu-24.04 WSL run `sh /mnt/e/opensource_projects/aethel-harness/bin/aethel` or add its containing directory to PATH. Keep each session on the OS that created it because workspace paths are absolute.

From the checkout, install the reversible user-level launchers and inspect the PATH instructions.

```powershell
.\aethel.cmd launcher install --wsl
.\aethel.cmd launcher status
```

Remove only managed launcher files with the following command.

```powershell
.\aethel.cmd launcher uninstall --wsl
```

## Prepare model access

The checkout excludes native binaries, the Hermit archive, authentication and isolation receipts. On Windows the backend expects Ubuntu-24.04 WSL with the ordinary account `aethel`, Python 3.12 and working unprivileged user namespaces. Follow [Hermit setup](HERMIT.md) to export `.aethel/native-hermit/native-runtime.tar`. Stage the official Linux x64 Codex 0.177.1 package under `upstream/codex-linux-0.177.1/`. Keep `bin/codex`, `bin/codex-code-mode-host` and `codex-resources/bwrap` together under `package/vendor/x86_64-unknown-linux-musl/`. Codex requires the WSL user's existing ChatGPT file login. Windows login alone is insufficient. Keep credentials out of the checkout and project.

```powershell
aethel providers check codex
aethel providers doctor
```

Require a verified matching proof before dispatch. Refresh it after any covered source, binary or runtime change. For optional OpenCode chat, stage the pinned Linux 1.19.6 executable at `upstream/opencode-linux/bin/opencode`, run `aethel providers check opencode` and explicitly select a provider. For Zen free tier only, use `aethel providers select-opencode opencode` then `aethel models list --provider opencode --refresh`. After /provider opencode, use /model to select an eligible free catalog ID. Muse Ember is restricted to the standalone greeting fixture and unavailable for daily chat. Quota is unknown unless measured. OpenCode is chat-only. Native CLI retries may occur on provider errors even though Aethel submits once. Keep ACP and Antigravity out of daily routing.

## Sessions and routing

The default project key derives from the resolved launch directory. At the checkout root it remains `default`. Use `aethel --project default` for legacy unscoped history, or use a consistent explicit project name. Avoid sharing a project key across unrelated workspaces. `/new` starts a session on the next submission. Use `/rename Import audit`, `/sessions` and `/resume SESSION_ID` to switch. The CLI also supports `aethel sessions create "Review importer"`, `aethel sessions list`, `aethel sessions rename SESSION_ID "Import audit"` and `aethel resume SESSION_ID` in a terminal.

Use `/mode manual` for the selected backend or `/mode smart balanced` for the qualified Codex route. Smart Mode overrides the manual selection while active. Preview a normal prompt with `/route PROMPT` and check the actual result footer. Proof or catalog changes can block a subsequent submission. `/handoff` shows the last three turns and original objective, shortened to fit the prompt if needed. Exact short greetings and acknowledgments omit portable context. Native threads stay with their own backend.

On a quota error wait for reset or manually switch to an authorized backend. Check `/perf` in Textual for timing and use `aethel runs inspect RUN_ID` from the shell. Persistent Codex startup has its own ceiling of 120 seconds. The ordinary turn default is 90 seconds, with preparation charged against that turn budget. WSL requires at least 10 seconds left after preparation. Use Ctrl+C to cancel a model turn. Interactive Codex fails closed on worker failure.

## Review, apply, test and roll back

Open a separate project outside this checkout. Use forward slashes and double quotes around filenames containing spaces. Choose one to eight existing, owned Python or JSON files. Each file must be regular, single-link UTF-8 text up to 256 KiB. Hidden and protected paths are excluded. Keep secrets out of the project. Aethel stores original and proposed text in the private state database.

```text
/mode manual
/provider codex
/edit price.py prices.json -- Change the unit price from 2 to 3 in both files
/diff
/apply FULL_DIGEST_FROM_DIFF
/test
/rollback FULL_DIGEST_FROM_INVERSE_DIFF
/test
```

Only `/edit` submits a model turn in this example. Review all hunks before entering the full digest. A new proposal supersedes an unapplied diff. A stale base, invalid syntax, ambiguous snippet or wrong digest blocks application. After applying, `/diff` shows the inverse even after restart and resume. Each replacement is atomic per file. A batch can be interrupted between files. Inspect the project and review the stored inverse for recovery. Rollback refuses unrelated changes to target files.

`/test` runs a fixed `python3 -B -m unittest discover -s tests` in an isolated, networkless WSL sandbox on a fresh read-only snapshot. It uses system Python without your project virtual environment. Check the test count and exit code. A zero-test result provides no validation. Tests have 30 seconds and the host helper has a 55-second deadline. The model cannot choose a host command. Failing tests leave rollback under your control.

## Terminal controls

The TUI supports these controls.

- **Clipboard & Selection**: `Ctrl+C` (or `Ctrl+Shift+C`) copies selected composer or mouse-selected transcript text to the OS clipboard; `Ctrl+C` with nothing selected cancels an active turn. `Ctrl+V` (or `Ctrl+Shift+V`) pastes multiline/Unicode OS clipboard contents without auto-submitting. `Ctrl+X` cuts selected composer text cleanly; `Ctrl+A` selects all composer text.
- **Composer & Navigation**: `Enter` submits; `Shift+Enter` or `Ctrl+J` inserts newline; `Ctrl+G` opens external `$EDITOR`/`$VISUAL`; `Escape` dismisses modals or slash autocomplete first, then cancels an active turn when none are open; `Ctrl+Q` or `/exit` quits cleanly.
- `Ctrl+P` opens the Command Palette; `Ctrl+O` toggles inline tool-detail expansion; `Ctrl+B` or `/sidebar` toggles the optional session sidebar (hidden by default); `/` opens slash autocomplete; `/theme [dark|light]` switches ANSI theme mode.
- `F2` opens the instant cached provider picker, `F3` opens the cached model picker (`Ctrl+R` refreshes discovery), `F4` (or `Ctrl+T`) opens the reasoning selector, and `F5` opens the portable session & handoff browser (`F1` / `Alt+D` toggle compact overlay detail panes).
- `Ctrl+X` leader chords (when no text is selected in composer): `m` model, `p` provider, `l` sessions, `n` new session, `c` compact, `e` external editor, `t` theme, `h` handoff preview.

```powershell
aethel doctor
aethel providers list
aethel providers status
aethel providers doctor
aethel providers check codex
aethel providers usage antigravity
aethel models list --provider codex --refresh
aethel models list --provider antigravity
aethel models list --provider opencode
aethel launcher status
aethel config show
aethel config validate
aethel --project work sessions list
aethel --project work sessions inspect SESSION_ID
aethel --project work sessions handoff SESSION_ID
```

`/compact` limits future portable history to the latest turn and keeps the full local record.

These commands invoke the ordinary protected Codex path. Use them for explicitly authorized tasks after verifying the local boundary.

```powershell
aethel --project work run --provider codex --template software "Trace how the importer validates rows" --workspace 'E:\path\to\project'
aethel --project work resume SESSION_ID "Now identify the test that covers duplicates"
aethel --project work runs feedback RUN_ID missed-requirement --cause context --provenance "My review"
aethel --project work learn inspect RUN_ID
```

Use `/memory`, `/skills`, and `/learn` for local evidence and context. Use existing `memory add/search/export/delete` and `adapters list/evaluate/promote/rollback` commands for explicit administration. `aethel providers connect BACKEND` starts the selected native login flow only when explicitly called. It does not authorize billing or unlock a disabled execution backend.

Optional `.aethel/providers.toml` contains preferences and no credentials.

```toml
backend = "codex"
routing = "manual"
enabled = ["codex"]
timeout = 90

[effort]
codex = "medium"

[preferences]
software = "codex"
```

See [Phase 4](PHASE4.md) for verified paths and pending backend prerequisites.

