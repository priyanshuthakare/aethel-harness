"""Build the relocatable Windows launcher zip used by GitHub Actions."""

from __future__ import annotations

from pathlib import Path
import shutil
import zipfile

from . import __version__
from .context import ROOT

PACKAGE_LAUNCHER_MARKER = "REM AETHEL-PACKAGED-LAUNCHER"
PACKAGE_DIR_NAME = f"aethel-windows-launcher-{__version__}"

TOP_LEVEL_FILES = (
    "aethel.py",
    "setup_beta.py",
    "pyproject.toml",
    "uv.lock",
    "README.md",
    "CHANGELOG.md",
    "THIRD_PARTY.md",
    "AGENTS.md",
)
TOP_LEVEL_DIRS = (
    "src",
    "harness",
    "bin",
    "benchmarks",
    "integrations",
    "packages",
    "scripts",
    "docs",
)
EXTRA_PATHS = (
    Path("tests") / "fixtures" / "aethel_on_t3",
)
SKIP_DIR_NAMES = {
    "__pycache__",
    ".git",
    ".venv",
    ".venv-linux",
    ".aethel",
    "site",
    "node_modules",
    "vendor",
    ".worktrees",
}
SKIP_SUFFIXES = {".pyc", ".pyo", ".log"}


def zip_name(version: str = __version__) -> str:
    return f"aethel-windows-launcher-{version}.zip"


def packaged_launcher_script() -> str:
    return (
        "@echo off\r\n"
        f"{PACKAGE_LAUNCHER_MARKER}\r\n"
        "set \"AETHEL_HOME=%~dp0\"\r\n"
        "if exist \"%AETHEL_HOME%.venv\\Scripts\\python.exe\" (\r\n"
        "    \"%AETHEL_HOME%.venv\\Scripts\\python.exe\" \"%AETHEL_HOME%aethel.py\" %*\r\n"
        ") else (\r\n"
        "    python \"%AETHEL_HOME%aethel.py\" %*\r\n"
        ")\r\n"
        "exit /b %errorlevel%\r\n"
    )


def install_ps1() -> str:
    return r'''# Install the packaged Aethel Windows launcher from this extracted folder.
# Creates .venv with the locked terminal dependencies and writes the managed
# user launcher under %LOCALAPPDATA%\Aethel\bin. PATH is not modified.
# Daily Codex still needs: python setup_beta.py install --distro <WSL-distro>
$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $Root

function Get-Python312 {
    $candidates = @(
        @{ Exe = 'py'; Args = @('-3') },
        @{ Exe = 'python'; Args = @() },
        @{ Exe = 'python3'; Args = @() }
    )
    foreach ($candidate in $candidates) {
        $cmd = Get-Command $candidate.Exe -ErrorAction SilentlyContinue
        if (-not $cmd) { continue }
        $probe = & $cmd.Source @($candidate.Args + @('-c', 'import sys; print(sys.executable); raise SystemExit(0 if sys.version_info >= (3, 12) else 2)'))
        if ($LASTEXITCODE -eq 0 -and $probe) { return $probe.Trim() }
    }
    throw 'Install Windows Python 3.12 or later and reopen PowerShell.'
}

if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
    throw 'Install uv and reopen PowerShell.'
}

$python = Get-Python312
& uv sync --frozen --no-install-project --python $python
if ($LASTEXITCODE -ne 0) { throw 'uv sync failed.' }

$venvPy = Join-Path $Root '.venv\Scripts\python.exe'
if (-not (Test-Path $venvPy)) { throw 'uv sync did not create .venv\Scripts\python.exe' }

& $venvPy -c "from src.aethel.installer import install; report = install(); print(report['status']['windows']['target'])"
if ($LASTEXITCODE -ne 0) { throw 'Launcher install failed.' }

Write-Host 'Packaged launcher installed.'
Write-Host 'Add %LOCALAPPDATA%\Aethel\bin to your user PATH, then run aethel --version.'
Write-Host 'Daily Codex setup still uses: python setup_beta.py install --distro Ubuntu-24.04'
'''


def readme_windows() -> str:
    return (
        f"Aethel Windows packaged launcher {__version__}\n"
        "\n"
        "This zip is the GitHub Actions Windows package. It contains the checkout\n"
        "launcher and an install script. It does not include a Python runtime,\n"
        "WSL, Docker images, Codex binaries, or account logins.\n"
        "\n"
        "On Windows x64 with Python 3.12+ and uv:\n"
        "\n"
        "  powershell -ExecutionPolicy Bypass -File .\\install.ps1\n"
        "\n"
        "Then add %LOCALAPPDATA%\\Aethel\\bin to PATH and run:\n"
        "\n"
        "  aethel --version\n"
        "\n"
        "Keep this folder in place after install. The managed launcher points at it.\n"
        "Daily Codex isolation, Docker, and WSL setup remain:\n"
        "\n"
        "  python setup_beta.py install --distro Ubuntu-24.04\n"
        "\n"
        "Uninstall the managed launcher with:\n"
        "\n"
        "  aethel launcher uninstall\n"
    )


def _should_skip(path: Path, root: Path) -> bool:
    try:
        relative = path.resolve().relative_to(root.resolve())
    except ValueError:
        relative = path
    if any(part in SKIP_DIR_NAMES for part in relative.parts):
        return True
    return path.suffix.lower() in SKIP_SUFFIXES


def _copy_tree(source: Path, dest: Path, root: Path | None = None) -> None:
    root = source if root is None else root
    dest.mkdir(parents=True, exist_ok=True)
    for item in source.iterdir():
        if item.name in SKIP_DIR_NAMES:
            continue
        target = dest / item.name
        if item.is_dir():
            _copy_tree(item, target, root=root)
        elif item.is_file() and not _should_skip(item, root):
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(item, target)


def stage_package(stage_dir: Path, source: Path = ROOT) -> Path:
    source = Path(source).resolve()
    stage_dir = Path(stage_dir)
    if stage_dir.exists():
        shutil.rmtree(stage_dir)
    payload = stage_dir / PACKAGE_DIR_NAME
    payload.mkdir(parents=True)

    for name in TOP_LEVEL_FILES:
        src = source / name
        if src.is_file():
            shutil.copy2(src, payload / name)
    for name in TOP_LEVEL_DIRS:
        src = source / name
        if src.is_dir():
            _copy_tree(src, payload / name, root=src)
    for relative in EXTRA_PATHS:
        src = source / relative
        if src.is_dir():
            _copy_tree(src, payload / relative, root=src)
        elif src.is_file():
            dest = payload / relative
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dest)

    (payload / "aethel.cmd").write_bytes(packaged_launcher_script().encode("utf-8"))
    (payload / "install.ps1").write_text(install_ps1(), encoding="utf-8", newline="\n")
    (payload / "README-WINDOWS.txt").write_text(readme_windows(), encoding="utf-8", newline="\n")

    required = ("aethel.py", "aethel.cmd", "install.ps1", "src/aethel/cli.py", "uv.lock")
    missing = [name for name in required if not (payload / name).is_file()]
    if missing:
        raise FileNotFoundError(f"Windows package is missing {missing}")
    return payload


def package_windows_launcher(output_dir: Path, source: Path = ROOT) -> Path:
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    staging = output_dir / ".stage"
    payload = stage_package(staging, source=source)
    archive = output_dir / zip_name()
    if archive.exists():
        archive.unlink()
    with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for path in sorted(payload.rglob("*")):
            if path.is_file():
                zf.write(path, path.relative_to(staging).as_posix())
    shutil.rmtree(staging)
    return archive
