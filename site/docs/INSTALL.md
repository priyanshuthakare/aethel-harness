---
title: Install and start
summary: Install the Windows desktop app, or start Aethel from a checkout.
type: guide
---

# Install and start

![Aethel Windows desktop app](/desktop.png)

The Windows desktop installer is documented in [Windows desktop](/docs/DESKTOP). The terminal still runs from a local source checkout. You need Python 3.12 or newer with SQLite FTS5. The quickstart below uses the official Codex CLI and the OS account that owns your Codex login. See [What is Aethel?](/docs/OVERVIEW) for other provider paths and their current status. For the interactive interface, install the project dependencies in a virtual environment; otherwise Aethel falls back to a plain REPL.

```powershell
cd path\to\aethel-harness
python -m venv .venv
.venv\Scripts\python -m pip install -e .
codex login status
python aethel.py doctor
python aethel.py init
python aethel.py config validate
.\aethel.cmd
```

If needed, run `codex login` and select ChatGPT. An API-key login is rejected. For WSL, run `sh bin/aethel` from the checkout. Before ordinary Codex or OpenCode tasks, verify the matching WSL isolation proof as described in [Daily use](/docs/DAILY_USE).

For an optional user-level launcher, run `.\aethel.cmd launcher install --wsl`. This does not modify your PATH automatically.
