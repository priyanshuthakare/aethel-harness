---
title: Daily use
summary: Start the terminal from a checkout, or open the Windows desktop app.
type: guide
---

# Daily use

Use `/perf [run id]` to inspect a project run's timing report. The live footer uses the refreshed UI duration. The report also distinguishes the host run, native CLI lifetime and native text span. Exact stand-alone OpenCode greetings use an empty read-only workspace. Repository questions retain the existing staged snapshot.

Codex and OpenCode use their verified WSL boundaries. OpenCode stays on the bounded Plan-mode path. Antigravity discovery can report login and model availability while execution remains blocked. See [performance measurements and reproduction commands](/docs/PERFORMANCE).

The Windows desktop app is covered in [Windows desktop](/docs/DESKTOP). On Windows, the terminal still starts from a checkout. Add the checkout to the current terminal's command search path. The checkout launcher preserves the terminal's working directory.

```powershell
$env:Path = 'E:\opensource_projects\aethel-harness;' + $env:Path
aethel --project work
```

In Ubuntu-24.04 WSL, the matching launcher is `/mnt/e/opensource_projects/aethel-harness/bin/aethel`. Add its containing directory to your shell PATH, or invoke it with `sh`. The package also declares a Python console entry point. Global PATH and profile files were left untouched by the managed workspace.

To install the reversible user-level launchers (without modifying persistent PATH/shell profiles automatically):

```powershell
.\aethel.cmd launcher install --wsl
.\aethel.cmd launcher status
```

To uninstall Aethel-owned launcher files only:

```powershell
.\aethel.cmd launcher uninstall --wsl
```

Start the terminal-native Textual + Rich TUI with `.\aethel.cmd` (or `aethel` once user PATH is enabled), or pass `interactive --plain` for the line-based fallback. Inside the TUI:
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

To return to a session, use `/resume SESSION_ID` in the terminal. Cross-backend handoffs retain the local objective and selected evidence. Native session state stays with its provider. `/compact` reduces future handoff context and retains full local history.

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

See [Phase 4](/docs/PHASE4) for verified paths and pending backend prerequisites.

