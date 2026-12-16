# Aethel Harness

A Windows terminal for persistent Codex sessions. Start in a project, ask about the code and review a proposed diff. Only a separate approval applies changes. The beta supports existing Python and JSON files and isolated Python unit tests.

[Opening screen](docs/screenshots/after-84.svg) | [Daily use](docs/DAILY_USE.md) | [Privacy](docs/PRIVACY.md) | [Verification](docs/V1.md)

## Quick start

Use a private checkout on a local Windows drive visible to WSL. You need Windows x64, Python 3.12+ with SQLite FTS5, Git, uv, npm and a running Docker Desktop Linux engine with BuildKit. Prepare a WSL2 x86-64 distribution with Python 3.12 at `/usr/bin/python3`, a writable home, a non-root default user and working unprivileged namespaces. Ubuntu 24.04 is the tested daily environment. Check the distribution name with `wsl -l -v`. You need repository access and your own ChatGPT account with Codex access.

In PowerShell, run the following from the directory where you keep checkouts.

```powershell
git clone https://github.com/priyanshuthakare/aethel-harness.git
Set-Location aethel-harness
python setup_beta.py install --distro Ubuntu-24.04
$env:Path = "$env:LOCALAPPDATA\Aethel\bin;$env:Path"
aethel providers connect codex --wsl
aethel doctor
```

Replace `Ubuntu-24.04` with your distribution name. Append `--user alice` to the install command if you need to select a different ordinary Linux user. Complete sign-in through the native CLI. An existing working WSL file login can be reused. The installer downloads dependencies, verifies Codex hashes, prepares the Hermit runtime and runs a model-free isolation check. The first build may take several minutes.

GitHub Actions builds a Windows zip on the `Windows packaged launcher` workflow. Download the `aethel-windows-launcher` artifact, extract it, then run `powershell -ExecutionPolicy Bypass -File .\install.ps1` from the extracted folder. That install writes the managed launcher and does not modify PATH. Daily Codex setup still uses `python setup_beta.py install`.

For the Aethel Windows desktop app, download the `aethel-windows-desktop` artifact from the `Windows desktop app` workflow and run the `Aethel-*-x64.exe` installer. The installed app is titled **Aethel** and installs to `%LOCALAPPDATA%\Programs\Aethel`. It keeps its own profile in `%APPDATA%\aethel`, its own home in `%USERPROFILE%\.aethel`, the `aethel` command, and a backend port that starts at 4783, so it can stay installed beside the other desktop app. It is an unsigned build with the Aethel harness patches. SmartScreen may ask for More info, then Run anyway. Provider logins stay with the coding agents you already use. No model session starts from the installer. An earlier installer could write into `%LOCALAPPDATA%\Programs\t3code`. If that folder now contains `Aethel.exe`, reinstall the desktop app that already used that folder. Keep `%APPDATA%\t3code-v2` and `%USERPROFILE%\.t3` if that app's history should stay.

The PATH line lasts for this shell. Add `%LOCALAPPDATA%\Aethel\bin` to your Windows user PATH for future windows. Keep the checkout in place. In a separate project directory, start with one command.

```powershell
aethel
```

Press F5 to resume, Ctrl+N for a new session or type `/help`. Try `/route Explain how tests are organized` before sending the prompt. Sending a prompt uses your account quota. Use `aethel interactive --plain` for a line terminal.

## Aethel-on-T3 harness preview

Approach B preview (T3 control plane + Aethel harness layer + harness-owned context budget). Textual/`aethel` remains the default daily UI until the [parity checklist](docs/superpowers/checklists/t3-parity.md) is complete. Wake-up commands: [OVERNIGHT_PREVIEW.md](docs/superpowers/OVERNIGHT_PREVIEW.md).

```bash
python3 -m aethel --json isolate-status --backend codex
python3 -m aethel --json context present --db .aethel/context-index/demo.db --call-id demo1 --file big.log
cd packages/aethel-harness && npm test
bash scripts/setup_t3_harness.sh
```

Do not install the context-mode npm plugin into Codex under Aethel. No live model turns without a fresh exact-plan digest.

## Beta scope

Codex is the only supported daily backend. OpenCode and Antigravity are discovery-only. There is no automatic switch on failure. Research, training and alternate-provider commands are outside the supported workflow. Use only projects cleared for provider access. [Review privacy and local storage](docs/PRIVACY.md) first.

[Edit, test, roll back, troubleshoot and uninstall](docs/DAILY_USE.md). [Project status](docs/PROJECT_STATE.md) and [decisions](docs/DECISIONS.md) distinguish live checks from simulations. The owner has yet to choose a distribution license. Keep this checkout private.
