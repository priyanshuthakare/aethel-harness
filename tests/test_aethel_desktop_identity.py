"""Aethel desktop identity stays separate from an existing desktop install."""

from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
IDENTITY = ROOT / "scripts" / "aethel_desktop_identity.py"


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


class AethelDesktopIdentity(unittest.TestCase):
    def test_identity_script_separates_install_profile_and_logo(self):
        self.assertTrue(IDENTITY.is_file(), IDENTITY)
        with tempfile.TemporaryDirectory() as raw:
            tree = Path(raw)
            write(
                tree / "apps/desktop/src/app/DesktopUserData.ts",
                'const names = input.isDevelopment\n'
                '  ? { current: "t3code-dev", legacy: "Aethel" }\n'
                '  : { current: "t3code-v2", legacy: "Aethel" };\n'
                'const source = path.join(input.appDataDirectory, "t3code", "Local State");\n',
            )
            write(
                tree / "apps/desktop/src/app/DesktopStatePaths.ts",
                'return input.joinPath(input.homeDirectory, ".t3");\n',
            )
            write(
                tree / "apps/desktop/src/app/DesktopLegacyLocalStorage.ts",
                'const V1_PROFILE_NAMES = ["Aethel", "t3code"];\n',
            )
            write(
                tree / "apps/desktop/src/electron/ElectronProtocol.ts",
                'const DESKTOP_PRODUCTION_SCHEME = "t3code";\n'
                'const DESKTOP_DEVELOPMENT_SCHEME = "t3code-dev";\n',
            )
            write(
                tree / "apps/desktop/src/compileCache.ts",
                'const directory = NodePath.join(cacheRoot, "t3code", "compile-cache");\n',
            )
            write(
                tree / "apps/desktop/src/app/DesktopApp.ts",
                "const DEFAULT_DESKTOP_BACKEND_PORT = 3773;\n",
            )
            write(
                tree / "apps/desktop/src/app/DesktopConfig.ts",
                't3Home: trimmedString("T3CODE_HOME"),\n'
                'configuredBackendPort: Config.Port("T3CODE_PORT").pipe(Config.option),\n',
            )
            write(
                tree / "apps/desktop/src/backend/DesktopBackendConfiguration.ts",
                'const DESKTOP_BACKEND_ENV_NAMES = [\n  "T3CODE_PORT",\n  "T3CODE_MODE",\n] as const;\n',
            )
            write(
                tree / "apps/desktop/src/app/DesktopCliShim.ts",
                'environment.platform === "win32" ? "t3.cmd" : "t3",\n'
                '`if not defined T3CODE_HOME set "T3CODE_HOME=${cmdText(input.t3Home)}"`,\n'
                '\'export T3CODE_HOME="${T3CODE_HOME:-$home}"\',\n',
            )
            write(
                tree / "apps/desktop/src/app/DesktopCliCommand.ts",
                'const candidate = path.join(directory, "t3");\n'
                'const link = path.join(directory, "t3");\n'
                'for (const name of windows ? ["t3.cmd", "t3.exe"] : ["t3"]) {\n',
            )
            write(
                tree / "apps/desktop/src/wsl/DesktopWslEnvironment.ts",
                'runtime_parent="$HOME/.t3/wsl-runtime"\n'
                'const T3_HOME_LINE = `printf \'t3Home:%s\\\\n\' "\\${T3CODE_HOME:-}"`;\n',
            )
            write(
                tree / "apps/server/src/os-jank.ts",
                'return join(yield* HostProcess.HomeDirectory, ".t3");\n',
            )
            write(
                tree / "apps/server/src/config.ts",
                "export const DEFAULT_PORT = 3773;\n",
            )
            write(
                tree / "apps/server/src/cli/config.ts",
                'port: Config.Port("T3CODE_PORT").pipe(Config.option, Config.map(Option.getOrUndefined)),\n'
                't3Home: Config.String("T3CODE_HOME").pipe(Config.option, Config.map(Option.getOrUndefined)),\n'
                "  const explicitBaseDir = resolveOptionPrecedence(\n"
                "    normalizedFlags.baseDir,\n"
                "    Option.fromUndefinedOr(env.t3Home),\n"
                "  ).pipe(Option.filter((value) => value.trim().length > 0));\n"
                "  const baseDir = yield* resolveBaseDir(\n"
                "    Option.getOrUndefined(\n"
                "      resolveOptionPrecedence(explicitBaseDir, Option.fromUndefinedOr(bootstrap?.t3Home)),\n"
                "    ),\n"
                "  );\n",
            )
            write(
                tree / "apps/server/src/cli/browser.ts",
                'return home ? path.join(home, ".t3") : yield* resolveBaseDir(undefined);\n',
            )
            write(
                tree / "packages/ssh/src/tunnel.ts",
                'T3_RUNTIME_DIR="$HOME/.t3/runtime/versions/$T3_ARCHIVE_VERSION"\n'
                'DEFAULT_SERVER_HOME="$HOME/.t3"\n'
                'mkdir -p "$(readlink .t3)"\n',
            )
            write(
                tree / "packages/shared/src/desktopAppControl.ts",
                "address: `\\\\.\\pipe\\t3code-app-${stateHash}`,\n"
                "directory = input.joinPath(input.tempDir, `t3code-${userKey}`);\n",
            )
            write(tree / "apps/desktop/resources/installer.nsh", "!macro customInstall\n!macroend\n")
            write(
                tree / "scripts/build-desktop-artifact.ts",
                'const stagePackageJson = {\n'
                '  name: "t3code",\n'
                '  author: "T3 Tools",\n'
                '  homepage: "https://t3.codes",\n'
                '  maintainer: "T3 Tools <hello@t3.codes>",\n'
                "};\n",
            )
            write(
                tree / "apps/web/src/components/sidebar/SidebarChrome.tsx",
                'import { T3Wordmark } from "../T3Wordmark";\n'
                "function SidebarBrandMark({ onBackdrop }: { onBackdrop: boolean }) {\n"
                "  return (\n"
                '    <span className="inline-flex min-w-0 items-baseline gap-1 text-sm font-medium tracking-tight">\n'
                '      <T3Wordmark aria-label="T3" className="h-[1cap] w-auto shrink-0" />\n'
                "      <span\n"
                "        className={cn(\n"
                '          "truncate [text-box:trim-both_cap_alphabetic] supports-[text-box:trim-both_cap_alphabetic]:py-1",\n'
                '          onBackdrop ? "text-white/70" : "text-muted-foreground",\n'
                "        )}\n"
                "      >\n"
                '        {/* oxlint-disable-next-line t3code/no-untranslated-copy -- product wordmark */}\n'
                '        {"Code"}\n'
                "      </span>\n"
                "    </span>\n"
                "  );\n"
                "}\n",
            )
            write(
                tree / "apps/web/index.html",
                '<link rel="apple-touch-icon" href="/apple-touch-icon.png" />\n'
                '<div id="boot-shell-card" aria-label="T3 Code splash screen">\n'
                '  <img id="boot-shell-logo" src="/apple-touch-icon.png" alt="T3 Code" />\n'
                '  <p id="boot-shell-progress-hint">T3 Code opens when it\'s done.</p>\n'
                "</div>\n",
            )
            write(
                tree / "apps/web/public/manifest.webmanifest",
                '{"icons":[{"src": "/apple-touch-icon.png", "sizes": "180x180"}]}\n',
            )
            write(
                tree / "apps/web/src/components/ui/standalone-page.tsx",
                'import { T3Wordmark } from "../T3Wordmark";\n'
                '        <span className="flex items-baseline gap-1.5" role="img" aria-label="T3 Code">\n'
                '          <T3Wordmark className="h-3 w-auto shrink-0 text-foreground" aria-hidden />\n'
                "          {/* oxlint-disable-next-line t3code/no-untranslated-copy -- product wordmark */}\n"
                '          <span className="text-lg font-medium tracking-tight">Code</span>\n'
                "        </span>\n",
            )
            logo = ROOT / "assets" / "aethel-logo.jpg"
            self.assertTrue(logo.is_file(), logo)
            completed = subprocess.run(
                [sys.executable, str(IDENTITY), str(tree), str(logo)],
                check=False,
                capture_output=True,
                text=True,
            )
            self.assertEqual(completed.returncode, 0, completed.stderr)
            user_data = (tree / "apps/desktop/src/app/DesktopUserData.ts").read_text(encoding="utf-8")
            self.assertIn('current: "aethel"', user_data)
            self.assertIn('current: "aethel-dev"', user_data)
            self.assertNotIn("t3code-v2", user_data)
            self.assertNotIn('"t3code"', user_data)
            state = (tree / "apps/desktop/src/app/DesktopStatePaths.ts").read_text(encoding="utf-8")
            self.assertIn('".aethel"', state)
            self.assertNotIn('".t3"', state)
            legacy = (tree / "apps/desktop/src/app/DesktopLegacyLocalStorage.ts").read_text(encoding="utf-8")
            self.assertNotIn('"t3code"', legacy)
            protocol = (tree / "apps/desktop/src/electron/ElectronProtocol.ts").read_text(encoding="utf-8")
            self.assertIn('DESKTOP_PRODUCTION_SCHEME = "aethel"', protocol)
            self.assertIn('DESKTOP_DEVELOPMENT_SCHEME = "aethel-dev"', protocol)
            cache = (tree / "apps/desktop/src/compileCache.ts").read_text(encoding="utf-8")
            self.assertIn('"aethel"', cache)
            self.assertNotIn('"t3code"', cache)
            installer = (tree / "apps/desktop/resources/installer.nsh").read_text(encoding="utf-8")
            self.assertIn("Programs\\Aethel", installer)
            self.assertIn("!macro preInit", installer)
            artifact = (tree / "scripts/build-desktop-artifact.ts").read_text(encoding="utf-8")
            self.assertIn('name: "aethel"', artifact)
            self.assertIn('author: "Aethel"', artifact)
            self.assertNotIn("t3.codes", artifact)
            self.assertNotIn("T3 Tools", artifact)
            self.assertIn('maintainer: "Aethel"', artifact)
            sidebar = (tree / "apps/web/src/components/sidebar/SidebarChrome.tsx").read_text(encoding="utf-8")
            self.assertIn("aethel-logo.png", sidebar)
            self.assertIn("Aethel", sidebar)
            self.assertNotIn("T3Wordmark", sidebar)
            header = (tree / "apps/web/src/components/ui/standalone-page.tsx").read_text(encoding="utf-8")
            self.assertIn("aethel-logo.png", header)
            self.assertIn('aria-label="Aethel"', header)
            self.assertNotIn("T3 Code", header)
            self.assertTrue((tree / "apps/web/public/aethel-logo.png").is_file())
            self.assertTrue((tree / "apps/web/public/apple-touch-icon.png").is_file())
            boot_index = (tree / "apps/web/index.html").read_text(encoding="utf-8")
            self.assertIn('src="/aethel-logo.png"', boot_index)
            self.assertIn("Aethel opens when it's done.", boot_index)
            self.assertNotIn("T3 Code opens", boot_index)
            self.assertTrue((tree / "apps/web/public/favicon.ico").is_file())
            manifest = (tree / "apps/web/public/manifest.webmanifest").read_text(encoding="utf-8")
            self.assertIn("/aethel-logo.png", manifest)
            self.assertTrue((tree / "assets/prod/t3-black-windows.ico").is_file())
            ico = (tree / "assets/prod/t3-black-windows.ico").read_bytes()
            self.assertGreater(len(ico), 1000)
            self.assertEqual(ico[:4], b"\x00\x00\x01\x00")
            port = (tree / "apps/desktop/src/app/DesktopApp.ts").read_text(encoding="utf-8")
            self.assertIn("DEFAULT_DESKTOP_BACKEND_PORT = 4783", port)
            self.assertNotIn("3773", port)
            shim = (tree / "apps/desktop/src/app/DesktopCliShim.ts").read_text(encoding="utf-8")
            self.assertIn('"aethel.cmd"', shim)
            self.assertNotIn('"t3.cmd"', shim)
            self.assertIn('set "AETHEL_HOME=', shim)
            self.assertIn('export AETHEL_HOME="$home"', shim)
            self.assertNotIn("T3CODE_HOME", shim)
            desktop_config = (tree / "apps/desktop/src/app/DesktopConfig.ts").read_text(encoding="utf-8")
            self.assertIn('trimmedString("AETHEL_HOME")', desktop_config)
            self.assertIn('Config.Port("AETHEL_PORT")', desktop_config)
            self.assertNotIn("T3CODE_HOME", desktop_config)
            self.assertNotIn("T3CODE_PORT", desktop_config)
            backend = (tree / "apps/desktop/src/backend/DesktopBackendConfiguration.ts").read_text(encoding="utf-8")
            self.assertIn('"T3CODE_HOME"', backend)
            cli = (tree / "apps/desktop/src/app/DesktopCliCommand.ts").read_text(encoding="utf-8")
            self.assertIn('"aethel"', cli)
            self.assertIn('"aethel.cmd"', cli)
            self.assertNotIn('"t3.cmd"', cli)
            wsl = (tree / "apps/desktop/src/wsl/DesktopWslEnvironment.ts").read_text(encoding="utf-8")
            self.assertIn("$HOME/.aethel/wsl-runtime", wsl)
            self.assertIn("$HOME/.aethel", wsl)
            self.assertNotIn("$HOME/.t3", wsl)
            self.assertNotIn("T3CODE_HOME:-", wsl)
            server = (tree / "apps/server/src/os-jank.ts").read_text(encoding="utf-8")
            self.assertIn('".aethel"', server)
            self.assertNotIn('".t3"', server)
            browser = (tree / "apps/server/src/cli/browser.ts").read_text(encoding="utf-8")
            self.assertIn('".aethel"', browser)
            server_config = (tree / "apps/server/src/config.ts").read_text(encoding="utf-8")
            self.assertIn("DEFAULT_PORT = 4783", server_config)
            self.assertNotIn("3773", server_config)
            cli_config = (tree / "apps/server/src/cli/config.ts").read_text(encoding="utf-8")
            self.assertIn('Config.Port("AETHEL_PORT")', cli_config)
            self.assertIn('Config.String("AETHEL_HOME")', cli_config)
            self.assertNotIn("T3CODE_HOME", cli_config)
            self.assertNotIn("T3CODE_PORT", cli_config)
            self.assertIn("bootstrap?.t3Home", cli_config)
            bootstrap_at = cli_config.index("bootstrap?.t3Home")
            env_at = cli_config.index("Option.fromUndefinedOr(env.t3Home)", bootstrap_at)
            self.assertLess(bootstrap_at, env_at)
            ssh = (tree / "packages/ssh/src/tunnel.ts").read_text(encoding="utf-8")
            self.assertIn("$HOME/.aethel", ssh)
            self.assertIn("readlink .aethel", ssh)
            self.assertNotIn("$HOME/.t3", ssh)
            self.assertNotIn("readlink .t3", ssh)
            control = (tree / "packages/shared/src/desktopAppControl.ts").read_text(encoding="utf-8")
            self.assertIn("aethel-app-", control)
            self.assertIn("aethel-${userKey}", control)
            self.assertNotIn("t3code-app-", control)
