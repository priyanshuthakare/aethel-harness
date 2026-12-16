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


def drop_unused_wordmark_import(path: Path) -> None:
    text = path.read_text(encoding="utf-8")
    if "T3Wordmark" not in text.replace('import { T3Wordmark } from "../T3Wordmark";', ""):
        text = text.replace('import { T3Wordmark } from "../T3Wordmark";\n', "")
        path.write_text(text, encoding="utf-8")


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

    public = tree / "apps/web/public"
    public.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(logo_png, public / "aethel-logo.png")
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
    }
    for path, (needed, forbidden) in checks.items():
        text = path.read_text(encoding="utf-8")
        if needed not in text:
            raise SystemExit(f"{path} is missing {needed}")
        if forbidden and forbidden in text:
            raise SystemExit(f"{path} still contains {forbidden}")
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
