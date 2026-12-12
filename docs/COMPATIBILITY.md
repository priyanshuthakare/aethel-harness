# Compatibility

Verified native environment is Windows 11 build 26300 on AMD64 with Python 3.13.7, SQLite 3.50.4, Git 2.47.0.windows.2, Node 24.8.0, uv 0.13.13 and Codex CLI 0.177.1. Python 3.12 and 3.11 executables were enumerated. The Aethel suite ran under Python 3.13.7.

The installed CLI exposes `exec --json`, read-only sandbox, noninteractive approval configuration and ephemeral sessions. Native npm packaging resolves to the active win32-x64 executable. The app-server `model/list` metadata response reported `gpt-6.2-sol` as the default and included low, medium, high, xhigh, max and ultra reasoning settings. The live smoke used the provider default. Explicit model pinning and the subsequent connector disable flags were checked locally without a second model task.

The original Ubuntu WSL2 distro fails VHDX attachment with `HCS/ERROR_PATH_NOT_FOUND`. A separate Ubuntu-24.04 distro was installed and launched, and non-root bubblewrap passed a filesystem and network isolation check. Docker Desktop client and Linux server are both 29.2.1. The pinned Docker image uses Python 3.12.16, Hermit 0.2.0 and Harness² 0.1.0. Hermit requires Python 3.12+ and the Harness² dependency restricts it to 3.12 and 3.13. Both native Windows demos fail on the POSIX fcntl module.
