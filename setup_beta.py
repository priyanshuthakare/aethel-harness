"""Install the Windows beta from a private checkout. No elevated access needed."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import tempfile

if sys.version_info < (3, 12):
    sys.exit("Run setup with Windows Python 3.12 or later.")

from src.aethel.beta import ARCHIVE_SHA, BINARIES, VENDOR, linux_info, release_ok, sha
from src.aethel.context import ROOT
from src.aethel.credential_check import NATIVE_RUNTIME
from src.aethel.hermit_backend import image_status, pins
from src.aethel.installer import install, uninstall, windows_launcher_path, windows_launcher_script
from src.aethel.wsl_codex import check_isolation
from src.aethel.wsl_target import CONFIG, target, validated


def run(args, cwd=ROOT, timeout=600):
    exe = shutil.which(args[0])
    if not exe:
        raise ValueError(f"Install {args[0]} and reopen PowerShell.")
    subprocess.run([exe, *args[1:]], cwd=cwd, timeout=timeout, check=True,
                   env={**os.environ, "GIT_TERMINAL_PROMPT": "0", "UV_PROJECT_ENVIRONMENT": str(ROOT / ".venv")})


def stage_codex(archive, scratch):
    if release_ok():
        return
    if archive is None:
        run(["npm.cmd", "pack", "--ignore-scripts", "@openai/codex@0.177.1-linux-x64"], scratch)
        archive = scratch / "openai-codex-0.177.1-linux-x64.tgz"
    if sha(archive) != ARCHIVE_SHA:
        raise ValueError("Codex archive SHA-256 mismatch. Obtain the pinned Linux x64 npm package.")
    with tarfile.open(archive, "r:gz") as package:
        for key, expected in BINARIES.items():
            dest = ROOT / VENDOR / key
            if not dest.resolve().is_relative_to(ROOT) or dest.is_symlink():
                raise ValueError("Invalid executable destination")
            member = package.getmember((VENDOR.relative_to("upstream/codex-linux-0.177.1") / key).as_posix())
            if not member.isfile():
                raise ValueError("Invalid Codex archive member")
            dest.parent.mkdir(parents=True, exist_ok=True)
            with package.extractfile(member) as data, tempfile.NamedTemporaryFile(dir=dest.parent, delete=False) as out:
                shutil.copyfileobj(data, out)
            staged = Path(out.name)
            if sha(staged) != expected:
                raise ValueError(f"Codex file hash mismatch for {key}")
            staged.replace(dest)
    if not release_ok():
        raise ValueError("Codex staging failed integrity checks")


def stage_runtime(scratch):
    meta = image_status()
    if meta["status"] != "available":
        if meta["status"] != "image_unavailable":
            raise ValueError("Start Docker Desktop in Linux mode and check the Hermit image pins.")
        run(["docker", "info", "--format", "{{.OSType}}"], timeout=20)
        print("Building the pinned Hermit image. This may take several minutes.", flush=True)
        source = scratch / "hermit"
        run(["git", "init", "--quiet", str(source)])
        run(["git", "fetch", "--depth=1", pins()["hermit"]["url"], meta["hermit"]], source)
        run(["git", "checkout", "--detach", meta["hermit"]], source)
        run(["docker", "build", "--build-context", "hermit=" + str(source),
             "--build-arg", "PYTHON_IMAGE=" + pins()["offline_image"]["base"],
             "--label", "org.opencontainers.image.revision=" + meta["hermit"],
             "--label", "org.aethel.harness2.revision=" + meta["harness2"],
             "-t", meta["image"], "integrations/hermit"], timeout=1800)
        meta = image_status()
    if meta["status"] != "available":
        raise ValueError("No matching pinned Linux image. See docs/HERMIT.md.")
    dest = ROOT / NATIVE_RUNTIME
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        run(["docker", "run", "--rm", "--pull", "never", "--network", "none", "--read-only",
             "--cap-drop", "ALL", "--security-opt", "no-new-privileges", "--mount",
             f"type=bind,source={tmp},target=/out", "--entrypoint", "/bin/tar", meta["image_id"],
             "-cf", "/out/runtime.tar", "-C", "/", "usr/local/lib/python3.12/site-packages", "opt/hermit/hermit"])
        runtime = Path(tmp) / "runtime.tar"
        if dest.exists() and sha(dest) != sha(runtime):
            raise ValueError("Existing Hermit archive differs. Use a separate clean checkout.")
        if not dest.exists():
            runtime.replace(dest)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["install", "uninstall"])
    parser.add_argument("--distro")
    parser.add_argument("--user")
    parser.add_argument("--codex-archive", type=Path)
    opts = parser.parse_args()
    if os.name != "nt":
        raise ValueError("Run setup in Windows PowerShell.")
    launcher = windows_launcher_path()
    if launcher.exists() and launcher.read_text(encoding="utf8") != windows_launcher_script():
        raise ValueError("Launcher belongs to another installation. Uninstall from that checkout first.")
    if opts.action == "uninstall":
        uninstall()
        print("Managed Windows launcher removed. Checkout, history, WSL login and Docker images retained.")
        return
    cfg = validated(opts.distro, opts.user or "") if opts.distro else target()
    if opts.user:
        cfg = validated(cfg["distro"], opts.user)
    print("Checking WSL2 and the selected Linux account...", flush=True)
    info = linux_info(cfg)
    cfg = validated(cfg["distro"], info["user"])
    print("Installing locked terminal dependencies...", flush=True)
    run(["uv", "sync", "--frozen", "--no-install-project", "--python", sys.executable])
    with tempfile.TemporaryDirectory() as scratch:
        print("Staging and verifying Codex for Linux x64...", flush=True)
        stage_codex(opts.codex_archive, Path(scratch))
        print("Checking the Docker image and exporting Hermit...", flush=True)
        stage_runtime(Path(scratch))
    CONFIG.parent.mkdir(exist_ok=True)
    CONFIG.write_text(json.dumps(cfg), encoding="utf8")
    print("Verifying the read-only WSL sandbox...", flush=True)
    result = check_isolation()
    if result.get("identity") != {k: info[k] for k in ("uid", "user", "home", "kernel")}:
        raise ValueError("WSL identity changed during setup.")
    install()
    print("Isolation verified", result["fingerprint"])
    print("Launcher", launcher)
    print("Add its directory to PATH, then run aethel providers connect codex --wsl and aethel doctor.")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, tarfile.TarError, subprocess.SubprocessError) as exc:
        print("Setup stopped.", str(exc).splitlines()[0][:220], file=sys.stderr)
        sys.exit(1)
