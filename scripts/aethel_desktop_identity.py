#!/usr/bin/env python3
"""Give the packaged Aethel desktop its own install folder, profile, and logo.

The pinned desktop scaffold still defaults to the other app's program folder,
profile, and backend home. Those shared paths stop both apps from starting.
This script rewrites only the packaging checkout. It does not start a model.
"""

from __future__ import annotations

import shutil
import sys
from pathlib import Path


PREINIT = """!macro preInit
  !ifndef BUILD_UNINSTALLER
    SetRegView 64
    WriteRegExpandStr HKCU "Software\\${APP_GUID}" InstallLocation "$LOCALAPPDATA\\Programs\\Aethel"
    SetRegView 32
    WriteRegExpandStr HKCU "Software\\${APP_GUID}" InstallLocation "$LOCALAPPDATA\\Programs\\Aethel"
  !endif
!macroend

"""

SIDEBAR_OLD = """function SidebarBrandMark({ onBackdrop }: { onBackdrop: boolean }) {
  return (
    <span className="inline-flex min-w-0 items-baseline gap-1 text-sm font-medium tracking-tight">
      <T3Wordmark aria-label="T3" className="h-[1cap] w-auto shrink-0" />
      <span
        className={cn(
          "truncate [text-box:trim-both_cap_alphabetic] supports-[text-box:trim-both_cap_alphabetic]:py-1",
          onBackdrop ? "text-white/70" : "text-muted-foreground",
        )}
      >
        {/* oxlint-disable-next-line t3code/no-untranslated-copy -- product wordmark */}
        {"Code"}
      </span>
    </span>
  );
}"""

SIDEBAR_NEW = """function SidebarBrandMark({ onBackdrop }: { onBackdrop: boolean }) {
  return (
    <span className="inline-flex min-w-0 items-center gap-1.5 text-sm font-medium tracking-tight">
      <img src="/aethel-logo.png" alt="" className="size-5 shrink-0 rounded-md" />
      <span className={onBackdrop ? "text-white" : "text-foreground"}>Aethel</span>
    </span>
  );
}"""

HEADER_BLOCKS = (
    (
        """<span className="flex items-baseline gap-1.5" role="img" aria-label="T3 Code">
          <T3Wordmark className="h-3 w-auto shrink-0 text-foreground" aria-hidden />
          {/* oxlint-disable-next-line t3code/no-untranslated-copy -- product wordmark */}
          <span className="text-lg font-medium tracking-tight">Code</span>
        </span>""",
        """<span className="flex items-center gap-1.5" role="img" aria-label="Aethel">
          <img src="/aethel-logo.png" alt="" className="size-6 shrink-0 rounded-md" />
          <span className="text-lg font-medium tracking-tight">Aethel</span>
        </span>""",
    ),
    (
        """<span className="flex items-baseline gap-1.5" role="img" aria-label="Aethel">
          <T3Wordmark className="h-3 w-auto shrink-0 text-foreground" aria-hidden />
          {/* oxlint-disable-next-line t3code/no-untranslated-copy -- product wordmark */}
          <span className="text-lg font-medium tracking-tight">Code</span>
        </span>""",
        """<span className="flex items-center gap-1.5" role="img" aria-label="Aethel">
          <img src="/aethel-logo.png" alt="" className="size-6 shrink-0 rounded-md" />
          <span className="text-lg font-medium tracking-tight">Aethel</span>
        </span>""",
    ),
)


def replace_once(path: Path, old: str, new: str) -> None:
    text = path.read_text(encoding="utf-8")
    if new in text and old not in text:
        return
    if old not in text:
        raise SystemExit(f"expected text missing in {path}: {old[:80]}")
    path.write_text(text.replace(old, new, 1), encoding="utf-8")


def replace_all(path: Path, old: str, new: str) -> None:
    text = path.read_text(encoding="utf-8")
    if old not in text:
        if new in text:
            return
        raise SystemExit(f"expected text missing in {path}: {old[:80]}")
    path.write_text(text.replace(old, new), encoding="utf-8")


def rewrite_server_env(tree: Path) -> None:
    server_src = tree / "apps/server/src"
    if not server_src.is_dir():
        raise SystemExit(f"server source missing at {server_src}")
    for path in server_src.rglob("*.ts"):
        if path.name.endswith(".test.ts") or "testUtils" in path.parts:
            continue
        text = path.read_text(encoding="utf-8")
        updated = (
            text.replace('Config.String("T3CODE_HOME")', 'Config.String("AETHEL_HOME")')
            .replace('Config.Port("T3CODE_PORT")', 'Config.Port("AETHEL_PORT")')
            .replace("env.T3CODE_HOME", "env.AETHEL_HOME")
            .replace("process.env.T3CODE_HOME", "process.env.AETHEL_HOME")
        )
        if updated != text:
            path.write_text(updated, encoding="utf-8")


def drop_unused_wordmark_import(path: Path) -> None:
    text = path.read_text(encoding="utf-8")
    if "T3Wordmark" not in text.replace('import { T3Wordmark } from "../T3Wordmark";', ""):
        text = text.replace('import { T3Wordmark } from "../T3Wordmark";\n', "")
        path.write_text(text, encoding="utf-8")


BOOT_PUBLIC_ICON_NAMES = (
    "apple-touch-icon.png",
    "favicon-16x16.png",
    "favicon-32x32.png",
    "icon-192x192.png",
    "icon-512x512.png",
)


def apply_boot_and_favicon_branding(tree: Path, logo_png: Path, logo_ico: Path) -> None:
    """Static boot splash and favicons load before React; replace T3 marks there."""
    index = tree / "apps/web/index.html"
    if index.is_file():
        index_text = index.read_text(encoding="utf-8")
        for old, new in (
            (
                '<img id="boot-shell-logo" src="/apple-touch-icon.png" alt="T3 Code" />',
                '<img id="boot-shell-logo" src="/aethel-logo.png" alt="Aethel" />',
            ),
            (
                '<img id="boot-shell-logo" src="/apple-touch-icon.png" alt="Aethel" />',
                '<img id="boot-shell-logo" src="/aethel-logo.png" alt="Aethel" />',
            ),
        ):
            if old in index_text:
                index_text = index_text.replace(old, new, 1)
                break
        index_text = index_text.replace(
            'aria-label="T3 Code splash screen"', 'aria-label="Aethel splash screen"'
        )
        index_text = index_text.replace(
            "T3 Code opens when it's done.", "Aethel opens when it's done."
        )
        index_text = index_text.replace('href="/apple-touch-icon.png"', 'href="/aethel-logo.png"')
        index_text = index_text.replace('src="/apple-touch-icon.png"', 'src="/aethel-logo.png"')
        if 'id="boot-shell-logo" src="/aethel-logo.png"' not in index_text:
            raise SystemExit(f"boot-shell logo was not pointed at aethel-logo.png in {index}")
        if "T3 Code opens when it's done." in index_text:
            raise SystemExit(f"boot migration hint still names T3 Code in {index}")
        index.write_text(index_text, encoding="utf-8")

    public = tree / "apps/web/public"
    public.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(logo_png, public / "aethel-logo.png")
    for name in BOOT_PUBLIC_ICON_NAMES:
        shutil.copyfile(logo_png, public / name)
    shutil.copyfile(logo_ico, public / "favicon.ico")

    manifest = public / "manifest.webmanifest"
    if manifest.is_file():
        manifest_text = manifest.read_text(encoding="utf-8")
        updated = manifest_text.replace('"src": "/apple-touch-icon.png"', '"src": "/aethel-logo.png"')
        if updated != manifest_text:
            manifest.write_text(updated, encoding="utf-8")


def apply_identity(tree: Path, logo_png: Path, logo_ico: Path) -> None:
    user_data = tree / "apps/desktop/src/app/DesktopUserData.ts"
    replace_once(user_data, 'current: "t3code-dev"', 'current: "aethel-dev"')
    replace_once(user_data, 'current: "t3code-v2"', 'current: "aethel"')
    replace_once(
        user_data,
        'path.join(input.appDataDirectory, "t3code", "Local State")',
        'path.join(input.appDataDirectory, "aethel-unused-profile", "Local State")',
    )

    replace_once(
        tree / "apps/desktop/src/app/DesktopStatePaths.ts",
        'input.joinPath(input.homeDirectory, ".t3")',
        'input.joinPath(input.homeDirectory, ".aethel")',
    )
    replace_once(
        tree / "apps/desktop/src/app/DesktopLegacyLocalStorage.ts",
        'const V1_PROFILE_NAMES = ["Aethel", "t3code"];',
        'const V1_PROFILE_NAMES = ["aethel-unused-profile"];',
    )
    # Branding may not have renamed the legacy profile label yet.
    legacy = tree / "apps/desktop/src/app/DesktopLegacyLocalStorage.ts"
    legacy_text = legacy.read_text(encoding="utf-8")
    if '"t3code"' in legacy_text:
        legacy.write_text(
            legacy_text.replace(
                'const V1_PROFILE_NAMES = ["T3 Code (Alpha)", "t3code"];',
                'const V1_PROFILE_NAMES = ["aethel-unused-profile"];',
            ),
            encoding="utf-8",
        )

    protocol = tree / "apps/desktop/src/electron/ElectronProtocol.ts"
    replace_once(protocol, 'DESKTOP_PRODUCTION_SCHEME = "t3code"', 'DESKTOP_PRODUCTION_SCHEME = "aethel"')
    replace_once(protocol, 'DESKTOP_DEVELOPMENT_SCHEME = "t3code-dev"', 'DESKTOP_DEVELOPMENT_SCHEME = "aethel-dev"')
    replace_once(
        tree / "apps/desktop/src/compileCache.ts",
        'NodePath.join(cacheRoot, "t3code", "compile-cache")',
        'NodePath.join(cacheRoot, "aethel", "compile-cache")',
    )
    replace_once(
        tree / "apps/desktop/src/app/DesktopApp.ts",
        "const DEFAULT_DESKTOP_BACKEND_PORT = 3773;",
        "const DEFAULT_DESKTOP_BACKEND_PORT = 4783;",
    )
    desktop_config = tree / "apps/desktop/src/app/DesktopConfig.ts"
    replace_once(desktop_config, 'trimmedString("T3CODE_HOME")', 'trimmedString("AETHEL_HOME")')
    replace_once(desktop_config, 'Config.Port("T3CODE_PORT")', 'Config.Port("AETHEL_PORT")')
    backend = tree / "apps/desktop/src/backend/DesktopBackendConfiguration.ts"
    backend_text = backend.read_text(encoding="utf-8")
    if '"T3CODE_HOME"' not in backend_text:
        replace_once(
            backend,
            'const DESKTOP_BACKEND_ENV_NAMES = [\n  "T3CODE_PORT",',
            'const DESKTOP_BACKEND_ENV_NAMES = [\n  "T3CODE_HOME",\n  "T3CODE_PORT",',
        )

    shim = tree / "apps/desktop/src/app/DesktopCliShim.ts"
    replace_once(
        shim,
        'environment.platform === "win32" ? "t3.cmd" : "t3"',
        'environment.platform === "win32" ? "aethel.cmd" : "aethel"',
    )
    replace_once(
        shim,
        '`if not defined T3CODE_HOME set "T3CODE_HOME=${cmdText(input.t3Home)}"`',
        '`set "AETHEL_HOME=${cmdText(input.t3Home)}"`',
    )
    replace_once(
        shim,
        '\'export T3CODE_HOME="${T3CODE_HOME:-$home}"\'',
        '\'export AETHEL_HOME="$home"\'',
    )

    cli = tree / "apps/desktop/src/app/DesktopCliCommand.ts"
    replace_all(cli, '"t3.cmd"', '"aethel.cmd"')
    replace_all(cli, '"t3.exe"', '"aethel.exe"')
    replace_all(cli, 'path.join(directory, "t3")', 'path.join(directory, "aethel")')

    wsl = tree / "apps/desktop/src/wsl/DesktopWslEnvironment.ts"
    replace_once(
        wsl,
        'runtime_parent="$HOME/.t3/wsl-runtime"',
        'runtime_parent="$HOME/.aethel/wsl-runtime"',
    )
    replace_once(
        wsl,
        'const T3_HOME_LINE = `printf \'t3Home:%s\\\\n\' "\\${T3CODE_HOME:-}"`;',
        'const T3_HOME_LINE = `printf \'t3Home:%s\\\\n\' "$HOME/.aethel"`;',
    )

    replace_once(
        tree / "apps/server/src/os-jank.ts",
        'join(yield* HostProcess.HomeDirectory, ".t3")',
        'join(yield* HostProcess.HomeDirectory, ".aethel")',
    )
    replace_once(
        tree / "apps/server/src/cli/browser.ts",
        'path.join(home, ".t3")',
        'path.join(home, ".aethel")',
    )
    replace_once(
        tree / "apps/server/src/config.ts",
        "export const DEFAULT_PORT = 3773;",
        "export const DEFAULT_PORT = 4783;",
    )
    server_config = tree / "apps/server/src/cli/config.ts"
    replace_once(
        server_config,
        """  const explicitBaseDir = resolveOptionPrecedence(
    normalizedFlags.baseDir,
    Option.fromUndefinedOr(env.t3Home),
  ).pipe(Option.filter((value) => value.trim().length > 0));
  const baseDir = yield* resolveBaseDir(
    Option.getOrUndefined(
      resolveOptionPrecedence(explicitBaseDir, Option.fromUndefinedOr(bootstrap?.t3Home)),
    ),
  );""",
        """  const explicitBaseDir = resolveOptionPrecedence(
    normalizedFlags.baseDir,
    Option.fromUndefinedOr(env.t3Home),
  ).pipe(Option.filter((value) => value.trim().length > 0));
  const baseDir = yield* resolveBaseDir(
    Option.getOrUndefined(
      resolveOptionPrecedence(
        normalizedFlags.baseDir,
        Option.fromUndefinedOr(bootstrap?.t3Home),
        Option.fromUndefinedOr(env.t3Home),
      ),
    ),
  );""",
    )
    rewrite_server_env(tree)

    ssh = tree / "packages/ssh/src/tunnel.ts"
    replace_all(ssh, "$HOME/.t3", "$HOME/.aethel")
    replace_all(ssh, "readlink .t3", "readlink .aethel")

    control = tree / "packages/shared/src/desktopAppControl.ts"
    replace_once(control, "t3code-app-", "aethel-app-")
    replace_all(control, "`t3code-${userKey}`", "`aethel-${userKey}`")
    server_config_text = server_config.read_text(encoding="utf-8")
    server_config.write_text(server_config_text.replace("T3CODE_HOME", "AETHEL_HOME"), encoding="utf-8")

    installer = tree / "apps/desktop/resources/installer.nsh"
    installer_text = installer.read_text(encoding="utf-8")
    if "!macro preInit" not in installer_text:
        installer.write_text(PREINIT + installer_text, encoding="utf-8")

    artifact = tree / "scripts/build-desktop-artifact.ts"
    replace_once(artifact, 'name: "t3code"', 'name: "aethel"')
    replace_once(artifact, 'author: "T3 Tools"', 'author: "Aethel"')
    replace_once(artifact, 'homepage: "https://t3.codes"', 'homepage: "https://github.com/priyanshuthakare/aethel-harness"')
    replace_once(artifact, 'maintainer: "T3 Tools <hello@t3.codes>"', 'maintainer: "Aethel"')
    artifact_text = artifact.read_text(encoding="utf-8")
    artifact.write_text(
        artifact_text.replace('schemes: ["t3code", "t3code-dev"]', 'schemes: ["aethel", "aethel-dev"]'),
        encoding="utf-8",
    )

    sidebar = tree / "apps/web/src/components/sidebar/SidebarChrome.tsx"
    replace_once(sidebar, SIDEBAR_OLD, SIDEBAR_NEW)
    drop_unused_wordmark_import(sidebar)

    header = tree / "apps/web/src/components/ui/standalone-page.tsx"
    header_text = header.read_text(encoding="utf-8")
    replaced = False
    for old, new in HEADER_BLOCKS:
        if old in header_text:
            header.write_text(header_text.replace(old, new, 1), encoding="utf-8")
            replaced = True
            break
        if new in header_text:
            replaced = True
            break
    if not replaced:
        raise SystemExit(f"standalone header logo block missing in {header}")
    drop_unused_wordmark_import(header)

    apply_boot_and_favicon_branding(tree, logo_png, logo_ico)

    prod = tree / "assets/prod"
    prod.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(logo_ico, prod / "t3-black-windows.ico")
    shutil.copyfile(logo_png, prod / "black-universal-1024.png")

    checks = {
        user_data: ('current: "aethel"', "t3code-v2"),
        tree / "apps/desktop/src/app/DesktopStatePaths.ts": ('".aethel"', '".t3"'),
        installer: ("Programs\\Aethel", None),
        artifact: ('name: "aethel"', 'author: "T3 Tools"'),
        sidebar: ("aethel-logo.png", "T3Wordmark"),
        header: ('aria-label="Aethel"', "T3Wordmark"),
        tree / "apps/web/index.html": (
            'id="boot-shell-logo" src="/aethel-logo.png"',
            "/apple-touch-icon.png",
        ),
        tree / "apps/desktop/src/app/DesktopApp.ts": ("DEFAULT_DESKTOP_BACKEND_PORT = 4783", "3773"),
        desktop_config: ('trimmedString("AETHEL_HOME")', "T3CODE_HOME"),
        shim: ('"aethel.cmd"', '"t3.cmd"'),
        cli: ('"aethel.cmd"', '"t3.cmd"'),
        wsl: ("$HOME/.aethel", "$HOME/.t3"),
        tree / "apps/server/src/os-jank.ts": ('".aethel"', '".t3"'),
        tree / "apps/server/src/config.ts": ("DEFAULT_PORT = 4783", "3773"),
        server_config: ('Config.String("AETHEL_HOME")', 'Config.String("T3CODE_HOME")'),
        ssh: ("$HOME/.aethel", "$HOME/.t3"),
        control: ("aethel-app-", "t3code-app-"),
    }
    for path, (needed, forbidden) in checks.items():
        text = path.read_text(encoding="utf-8")
        if needed not in text:
            raise SystemExit(f"{path} is missing {needed}")
        if forbidden and forbidden in text:
            raise SystemExit(f"{path} still contains {forbidden}")
    index_html = tree / "apps/web/index.html"
    if index_html.is_file():
        index_text = index_html.read_text(encoding="utf-8")
        if "Aethel opens when it's done." not in index_text:
            raise SystemExit(f"{index_html} is missing Aethel boot migration hint")
    favicon_ico = tree / "apps/web/public/favicon.ico"
    if not favicon_ico.is_file():
        raise SystemExit(f"missing branded favicon at {favicon_ico}")
    if favicon_ico.read_bytes()[:4] != b"\x00\x00\x01\x00":
        raise SystemExit(f"{favicon_ico} is not a Windows icon file")
    print("Aethel desktop identity applied")


def main() -> None:
    if len(sys.argv) != 3:
        raise SystemExit("usage: aethel_desktop_identity.py TREE LOGO")
    tree = Path(sys.argv[1])
    logo = Path(sys.argv[2])
    logo_png = logo.with_suffix(".png") if logo.suffix.lower() != ".png" else logo
    logo_ico = logo_png.with_suffix(".ico")
    if not logo_png.is_file() or not logo_ico.is_file():
        raise SystemExit(f"logo assets missing beside {logo}")
    apply_identity(tree, logo_png, logo_ico)


if __name__ == "__main__":
    main()
