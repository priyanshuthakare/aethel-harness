---
title: Windows desktop
summary: Install the Aethel Windows desktop app and keep it beside another desktop agent app.
type: guide
---

# Windows desktop

![Aethel Windows desktop app on a new thread](/desktop.png)

The Windows desktop app is titled **Aethel**. Download the `aethel-windows-desktop` artifact from the GitHub Actions `Windows desktop app` run, then run `Aethel-*-x64.exe`. If SmartScreen appears, choose More info, then Run anyway. Open **Aethel** from the Start menu.

## Separate install

Aethel uses its own program folder, profile, home, command, and backend port:

| Item | Aethel location |
| --- | --- |
| Program | `%LOCALAPPDATA%\Programs\Aethel` |
| Profile | `%APPDATA%\aethel` |
| Home | `%USERPROFILE%\.aethel` |
| Command | `aethel` |
| Backend port | starts at 4783 |

WSL and SSH state stay under `$HOME/.aethel`. That install can stay beside another desktop agent app.

An earlier installer could write into `%LOCALAPPDATA%\Programs\t3code`. If that folder contains `Aethel.exe`, remove Aethel from that folder and reinstall the desktop app that already used it. Keep `%APPDATA%\t3code-v2` and `%USERPROFILE%\.t3` if that app's history should stay.

## Use

- Install at least one coding-agent provider and sign in with that provider.
- Settings lists the built-in providers.
- Settings can select a WSL distro. The installer includes the matching Linux runtime archive.

The harness stays off unless `AETHEL_HARNESS=1` is set for the launch, or `%USERPROFILE%\.aethel\t3-harness-settings.json` has `"enabled": true`. With the harness on, a turn takes an admission lease, unknown providers are blocked, unmanaged MCP servers are filtered, and large tool output is shortened for the model. That switch does not yet run the validator or the self-improvement loop. Those remain the terminal learning path and the bounded Harness² evaluation work.

No model session starts from the installer. Live provider turns still need a fresh exact-plan digest.
