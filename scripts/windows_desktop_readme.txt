T3 Code (Beta) Windows desktop

This installer is an unsigned local build of T3 Code at the pinned Aethel ref.
The window title stays T3 Code (Beta). It is not an official T3 Tools release
and it is not code-signed.

Install
1. Download the aethel-windows-desktop artifact.
2. Run the T3-Code-*-x64.exe installer.
3. If Windows SmartScreen appears, choose More info, then Run anyway.
4. Open T3 Code (Beta) from the Start menu.

Use
- Install at least one coding-agent provider and sign in with that provider.
- Settings -> Providers lists the built-in providers.
- Settings -> Sharing & access can select a WSL distro. This installer embeds
  the matching Linux CLI archive for that managed WSL runtime.

Aethel harness
The build includes the Aethel harness patches. The harness stays off unless
AETHEL_HARNESS=1 is set in the environment that launches the app, or the
overlay file .aethel/t3-harness-settings.json has "enabled": true.

No model session starts from this installer.
