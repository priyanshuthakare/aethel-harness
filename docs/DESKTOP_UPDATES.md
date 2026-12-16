# Aethel desktop in-app updates

The Aethel Windows desktop uses the same **electron-updater** flow as T3 Code: after install, the app checks for a newer build (about 15 seconds after launch, then on a timer). When a release is available, the **sidebar update pill** offers download; after download, a toast prompts **restart to install**. You do not need to uninstall and reinstall from a new `.exe` for each build once the update feed is configured.

## What we publish

Each **desktop release** uploads to [GitHub Releases](https://github.com/priyanshuthakare/aethel-harness/releases) (tag `desktop/v<semver>`):

| Asset | Purpose |
|-------|---------|
| `Aethel-<version>-x64.exe` | NSIS installer (used for first install and in-place update) |
| `Aethel-<version>-x64.exe.blockmap` | Delta-friendly download |
| `latest.yml` | electron-updater manifest (version, URL, SHA-512) |
| `*.sha256` | Manual integrity check |

The build embeds `T3CODE_DESKTOP_UPDATE_REPOSITORY=priyanshuthakare/aethel-harness` so the installed app's `app-update.yml` and the web UI release links point at this repo, not upstream T3.

## Bumping a version

1. Edit `assets/aethel-desktop-version.json` — set `"version"` to the new semver (no `v` prefix in JSON; the release tag adds `desktop/v`).
2. Run the **Aethel desktop release** workflow (see below) or push tag `desktop/v0.1.1`.

Installed clients with a **lower** `apps/desktop` version see the update on the next check.

## CI workflows

| Workflow | Output | Update feed |
|----------|--------|-------------|
| **Windows desktop app** | 14-day artifact only | No — for CI smoke / dev download |
| **Aethel desktop release** | GitHub Release + `latest.yml` | Yes — use for testers and production |

Release workflow: `.github/workflows/aethel-desktop-release.yml`

- **Tag push:** `desktop/v*` (example: `desktop/v0.1.1`)
- **Manual:** Actions → *Aethel desktop release* → *Run workflow* → enter version (overrides JSON for that run only)

## First install vs updates

1. **First install:** download `Aethel-*-x64.exe` from the latest **Release** (or the CI artifact for a one-off smoke test).
2. **Later builds:** leave the app installed; open Aethel when online; use the update pill when it appears.

Unsigned builds may still trigger SmartScreen; in-app update install uses the same NSIS path as manual install.

## Private repository note

GitHub Releases on a **private** repo require the updater to reach release assets with appropriate credentials. For a small tester group, prefer publishing releases on this repo with collaborator access, or a **public** releases-only mirror. Upstream T3 documents token-based publish; Aethel release CI uses `GITHUB_TOKEN` at build time to generate manifests, not inside the shipped app.

## Harness / server-only changes

Changing **harness server adapters** without Electron or web UI changes may be testable by restarting the embedded backend in dev. Anything that changes **renderer** or **desktop shell** code still needs a new desktop build and a release (or a CI artifact reinstall) until hot-reload dev mode is in use.