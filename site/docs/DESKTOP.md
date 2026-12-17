---
title: Windows desktop
summary: Install the Aethel Windows desktop app and keep it beside another desktop agent app.
type: guide
---

# Windows desktop

![Aethel Windows desktop app on a new thread](/desktop.png)

The Windows desktop app is titled **Aethel**. Enrol with your email on the [home page](/) to download the Windows testing build, then run `Aethel-0.1.0-x64.exe`. If SmartScreen appears, choose More info, then Run anyway. Open **Aethel** from the Start menu.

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

Use the shield in the composer or project Settings → Tools to enable the harness for a project or checkout. Protect checks admission and filters MCP servers. Remember retrieves project lessons and stores eligible lessons after a passing check and an owner success mark. Check runs the supported project test command after a completed turn and presents the result for review. `AETHEL_HARNESS=1` forces the harness on for the server.

No model session starts from the installer. Live provider turns still need a fresh exact-plan digest.
