Aethel Windows desktop

This installer is an unsigned local build of the Aethel desktop.
The window title is Aethel. It is not code-signed.

Install
1. Download the aethel-windows-desktop artifact.
2. Run the Aethel-*-x64.exe installer.
3. If Windows SmartScreen appears, choose More info, then Run anyway.
4. Open Aethel from the Start menu.

Aethel installs to %LOCALAPPDATA%\Programs\Aethel.
It keeps its own profile in %APPDATA%\aethel and its own backend home in %USERPROFILE%\.aethel.
WSL and SSH state stay under $HOME/.aethel. The desktop command is aethel, and the backend starts at port 4783.
That install can stay beside the other desktop app.
An earlier Aethel installer could write into %LOCALAPPDATA%\Programs\t3code.
If that happened, reinstall the desktop app that already lived in that folder after removing Aethel.exe from it.
Do not delete %APPDATA%\t3code-v2 or %USERPROFILE%\.t3 if that other app's history should stay.

Use
- Install at least one coding-agent provider and sign in with that provider.
- Settings -> Providers lists the built-in providers.
- Settings -> Sharing & access can select a WSL distro. This installer embeds
  the matching Linux runtime archive for that managed WSL runtime.

Context Mode
The build includes the local context-mode package. Every desktop session
starts that MCP server. The first session also runs context-mode setup for
the coding agents it finds, which installs that plugin's hooks. This is the
local plugin, not the context-mode gateway.

Aethel harness
The build includes the Aethel harness patches. The harness stays off unless
AETHEL_HARNESS=1 is set in the environment that launches the app, or the
overlay file .aethel/t3-harness-settings.json has "enabled": true.
Context Mode stays on when the harness is off.

No model session starts from this installer.
