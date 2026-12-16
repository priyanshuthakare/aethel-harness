# Overnight desktop work (2026-12-16)

Owner asleep — autonomous polish on Aethel Windows desktop.

## Landed on `main`

- **#23** — full desktop/harness stack (`f166df5`)
- **#24** — harness HTTP `:threadId` routes (fixes `server could not start code=1` / wildcard route error); merge `317a9d8`
- **#25** — boot splash branding: `index.html` boot shell uses `/aethel-logo.png`, Aethel migration hint, branded `favicon.ico` and public icon PNGs via `aethel_desktop_identity.py`; merge **`36d53eb`**

## Your morning download

1. **Windows desktop app** on `main` — green artifact after #25: [Actions run 57](https://github.com/priyanshuthakare/aethel-harness/actions/runs/49897135535) (`9e6c656`, docs-only; same desktop bits as merge run [56](https://github.com/priyanshuthakare/aethel-harness/actions/runs/49896159098) on `36d53eb`). Workflow: [windows-desktop.yml](https://github.com/priyanshuthakare/aethel-harness/actions/workflows/windows-desktop.yml)
2. Artifact **`aethel-windows-desktop`** → install `Aethel-*-x64.exe`
3. Optional: **Aethel desktop release** workflow for GitHub Release + in-app `latest.yml`

## Known gaps (not blocking install)

- In-chat `T3Wordmark` icons (lifecycle/tool activity), not boot shell
- Lesson inject into PSM prompt; some harness UI wiring
- Private-repo updater auth; code signing
- Live multi-provider turns still need exact-plan digest