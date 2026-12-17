# Windows desktop verification for Fenix

Use a green [Windows desktop app run on main](https://github.com/priyanshuthakare/aethel-harness/actions/workflows/windows-desktop.yml?query=branch%3Amain) containing `8ff2190`. Quit Aethel completely, extract `aethel-windows-desktop` and run `Aethel-*-x64.exe`. Preserve the existing profile and server home. [Run 88](https://github.com/priyanshuthakare/aethel-harness/actions/runs/50057806912) built `341c4d2` before the fixes. [Run 90](https://github.com/priyanshuthakare/aethel-harness/actions/runs/50071302778) failed during web bundling. File modification times cannot identify the installer.

## What changed

The harness HTTP routes applied a client permission check to a server session without the client's authenticated flag. Even authorized sessions could be denied. The connected client now imports T3's public registry, uses the supervisor's current credentials and handles the Effect JSON operations on both sides. The server uses the same scope checks as T3's raw routes and accepts PUT preflights. A bare request returning 401 is expected.

The turn worker called a removed Effect API before opening any provider, even with the harness off. T3 retries unsettled starting runs, so a shared failure there can leave multiple providers on Starting. The worker now uses the worktree or project folder, settles harness failures against the original attempt and releases admission on exit. A 90-second timeout covers opening a provider session. Sign-in, workspace and CLI errors remain separate from environment authentication.

## Check project isolation

- With the harness disabled, T3 starts the turn without opening harness databases, polling the thread, retrieving lessons or running project checks. An explicit server override still applies.
- Enable it in one checkout and leave it off in another. The shield, Tools and provider tool policy should follow the selected folder. Switch threads during a review and verify the previous review disappears.
- Protect still blocks a denied turn. An unavailable activity file or search index should leave provider startup intact. Remember controls lesson reads and writes. Check runs after successful completion and leaves the server available to other threads while it runs.

## Check locally

1. Confirm Fenix reports Windows and desktop management. The server on port 4783 uses `%USERPROFILE%\.aethel`. Electron uses `%APPDATA%\aethel`. WSL diagnostics do not describe this server.
2. Select a project in Fenix, wait for connection, then open the shield or project Settings → Tools. With orchestration read access, the settings should load without a persistent toast. If Developer Tools is available, filter Network by `/api/aethel/harness/settings`. Check the GET status is 200 and the JSON contains `overlay` and `resolved`. Inspect only status and response. Never share request headers, cookies or a HAR. A writer can save and reopen the same project to verify persistence.
3. Check Settings → Providers for the selected Windows instance. Reconnect only if it reports missing or expired credentials. For Codex use the existing ChatGPT login. If Fenix reports that the legacy Grok provider was retired, select the current Grok Build integration for a new thread. Check missing executables separately. Do not copy tokens from WSL.
4. Only with fresh exact-plan approval, send one `hi` in a new thread using the approved provider. Expect a reply or an actionable error. Do not retry automatically. CI uses stubs and never sends this message.

```powershell
$base = Join-Path $env:USERPROFILE '.aethel'
(Invoke-RestMethod 'http://127.0.0.1:4783/.well-known/t3/environment').platform.os
Get-ChildItem (Join-Path $base 'userdata\logs') -Recurse -File -ErrorAction SilentlyContinue |
  Select-Object FullName, LastWriteTime
$pattern = 'Provider turn settled|Harness turn start blocked|Provider session open timed out|Orchestration effect execution failed|Last run start attempt failed|catchAll|requiresSignIn|missing_credential|insufficient_scope|ENOENT|EACCES'
Get-ChildItem $base -Recurse -File -Include *.log,*.ndjson -ErrorAction SilentlyContinue |
  Sort-Object LastWriteTime -Descending | Select-Object -First 12 |
  ForEach-Object {
    $file = $_.FullName
    Get-Content -LiteralPath $file -Tail 1000 | Select-String -Pattern $pattern |
      ForEach-Object { [pscustomobject]@{ File = $file; Marker = $_.Matches[0].Value } }
  }
```

Check the latest timestamps locally. With the harness enabled, `Provider turn settled` with `status=completed` confirms completion. A failed status means the attempt ended with an error. Check the thread's error message. `Harness turn start blocked` precedes dispatch. `Provider session open timed out` points to startup. Repeated `Orchestration effect execution failed` for the same start with `catchAll` suggests the old server is still running. Trace and provider event logging can be disabled. Missing lines alone prove nothing. Keep raw logs local.

## Earlier desktop changes

- **#23** — full desktop/harness stack (`f166df5`)
- **#24** — harness HTTP `:threadId` routes (fixes `server could not start code=1` / wildcard route error); merge `317a9d8`
- **#25** — boot splash branding: `index.html` boot shell uses `/aethel-logo.png`, Aethel migration hint, branded `favicon.ico` and public icon PNGs via `aethel_desktop_identity.py`; merge **`36d53eb`**
