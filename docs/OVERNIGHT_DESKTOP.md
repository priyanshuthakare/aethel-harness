# Overnight desktop work (2026-12-16)

Owner asleep — autonomous polish on Aethel Windows desktop.

## Landed on `main`

- **#23** — full desktop/harness stack
- **#24** — harness HTTP `:threadId` routes (fixes `server could not start code=1` / wildcard route error)

## In flight

- **Boot splash** — PR from `cursor/desktop-polish-a8a1`: copy Aethel logo to `apple-touch-icon.png` for `index.html` boot shell
- Worker [Overnight desktop polish](bc-1b988252-2ddc-5f5e-a8cb-9231e7049eac) — merge CI, further branding gaps, `main` desktop artifact

## Your morning download

1. **Actions** → **Windows desktop app** → latest **`main`** run (wait ~12m if just merged)
2. Artifact **`aethel-windows-desktop`** → install `Aethel-*-x64.exe`
3. Optional: run **Aethel desktop release** workflow for GitHub Release + in-app `latest.yml`

## Known gaps (not blocking install)

- Lesson inject into PSM prompt; some harness UI wiring
- Private-repo updater auth; code signing
- Live multi-provider turns still need exact-plan digest