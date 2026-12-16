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
            self.assertTrue((tree / "assets/prod/t3-black-windows.ico").is_file())
            ico = (tree / "assets/prod/t3-black-windows.ico").read_bytes()
            self.assertGreater(len(ico), 1000)
            self.assertEqual(ico[:4], b"\x00\x00\x01\x00")
