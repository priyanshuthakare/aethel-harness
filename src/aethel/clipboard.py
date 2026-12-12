"""Cross-platform operating-system clipboard helpers for Windows and WSL/Linux.

Uses Win32 user32/kernel32 CF_UNICODETEXT directly on Windows for zero-subprocess,
Unicode-safe, multiline clipboard access without extra dependencies. On Linux/WSL
falls back cleanly through Wayland/X11 tools and Windows interop binaries when present.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import time

CF_UNICODETEXT = 13
GMEM_MOVEABLE = 0x0002

if os.name == "nt":
    import ctypes
    from ctypes import wintypes

    _user32 = ctypes.WinDLL("user32", use_last_error=True)
    _kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

    _user32.OpenClipboard.argtypes = [wintypes.HWND]
    _user32.OpenClipboard.restype = wintypes.BOOL
    _user32.CloseClipboard.argtypes = []
    _user32.CloseClipboard.restype = wintypes.BOOL
    _user32.EmptyClipboard.argtypes = []
    _user32.EmptyClipboard.restype = wintypes.BOOL
    _user32.IsClipboardFormatAvailable.argtypes = [wintypes.UINT]
    _user32.IsClipboardFormatAvailable.restype = wintypes.BOOL
    _user32.GetClipboardData.argtypes = [wintypes.UINT]
    _user32.GetClipboardData.restype = wintypes.HANDLE
    _user32.SetClipboardData.argtypes = [wintypes.UINT, wintypes.HANDLE]
    _user32.SetClipboardData.restype = wintypes.HANDLE

    _kernel32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
    _kernel32.GlobalAlloc.restype = wintypes.HGLOBAL
    _kernel32.GlobalLock.argtypes = [wintypes.HGLOBAL]
    _kernel32.GlobalLock.restype = wintypes.LPVOID
    _kernel32.GlobalUnlock.argtypes = [wintypes.HGLOBAL]
    _kernel32.GlobalUnlock.restype = wintypes.BOOL
    _kernel32.GlobalFree.argtypes = [wintypes.HGLOBAL]
    _kernel32.GlobalFree.restype = wintypes.HGLOBAL


def _normalize_for_paste(text: str) -> str:
    return text.replace("\r\n", "\n").replace("\r", "\n")


def _normalize_for_windows(text: str) -> str:
    return _normalize_for_paste(text).replace("\n", "\r\n")


def _win32_read() -> str | None:
    if not _user32.IsClipboardFormatAvailable(CF_UNICODETEXT):
        return "" if _user32.OpenClipboard(None) and _user32.CloseClipboard() else None
    for _ in range(5):
        if _user32.OpenClipboard(None):
            try:
                handle = _user32.GetClipboardData(CF_UNICODETEXT)
                if not handle:
                    return ""
                ptr = _kernel32.GlobalLock(handle)
                if not ptr:
                    return None
                try:
                    raw = ctypes.wstring_at(ptr)
                finally:
                    _kernel32.GlobalUnlock(handle)
                return _normalize_for_paste(raw)
            finally:
                _user32.CloseClipboard()
        time.sleep(0.01)
    return None


def _win32_write(text: str) -> bool:
    payload = (_normalize_for_windows(text) + "\x00").encode("utf-16-le")
    for _ in range(5):
        if _user32.OpenClipboard(None):
            hmem = None
            try:
                if not _user32.EmptyClipboard():
                    return False
                hmem = _kernel32.GlobalAlloc(GMEM_MOVEABLE, len(payload))
                if not hmem:
                    return False
                ptr = _kernel32.GlobalLock(hmem)
                if not ptr:
                    _kernel32.GlobalFree(hmem)
                    hmem = None
                    return False
                try:
                    ctypes.memmove(ptr, payload, len(payload))
                finally:
                    _kernel32.GlobalUnlock(hmem)
                if not _user32.SetClipboardData(CF_UNICODETEXT, hmem):
                    _kernel32.GlobalFree(hmem)
                    hmem = None
                    return False
                hmem = None  # System now owns the clipboard memory handle.
                return True
            finally:
                if hmem:
                    _kernel32.GlobalFree(hmem)
                _user32.CloseClipboard()
        time.sleep(0.01)
    return False


def _run_clip_cmd(args: list[str], *, input_bytes: bytes | None = None, timeout: float = 1.5) -> bytes | None:
    try:
        proc = subprocess.run(
            args,
            input=input_bytes,
            stdin=subprocess.DEVNULL if input_bytes is None else None,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=timeout,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    if proc.returncode != 0:
        return None
    return proc.stdout


def write_text(text: str) -> bool:
    """Write Unicode text cleanly to the OS clipboard. Returns True on success."""
    if os.name == "nt":
        if _win32_write(text):
            return True
        if shutil.which("clip.exe"):
            return _run_clip_cmd(["clip.exe"], input_bytes=_normalize_for_windows(text).encode("utf-16-le")) is not None
        return False

    raw = text.encode("utf-8")
    for tool in (["wl-copy"], ["xclip", "-selection", "clipboard"], ["xsel", "--clipboard", "--input"]):
        if shutil.which(tool[0]) and _run_clip_cmd(tool, input_bytes=raw) is not None:
            return True
    ps_wsl = shutil.which("powershell.exe") or (
        "/mnt/c/Windows/System32/WindowsPowerShell/v1.0/powershell.exe"
        if os.path.exists("/mnt/c/Windows/System32/WindowsPowerShell/v1.0/powershell.exe")
        else None
    )
    if ps_wsl:
        encoded = _normalize_for_windows(text).encode("utf-16-le")
        cmd = [ps_wsl, "-NoProfile", "-Command", "$input | Set-Clipboard"]
        if _run_clip_cmd(cmd, input_bytes=_normalize_for_paste(text).encode("utf-8"), timeout=2.5) is not None:
            return True
        del encoded
    clip_wsl = shutil.which("clip.exe") or ("/mnt/c/Windows/System32/clip.exe" if os.path.exists("/mnt/c/Windows/System32/clip.exe") else None)
    if clip_wsl:
        return _run_clip_cmd([clip_wsl], input_bytes=_normalize_for_windows(text).encode("utf-16-le")) is not None
    return False


def read_text() -> str | None:
    """Read Unicode text from the OS clipboard, normalized with LF line endings."""
    if os.name == "nt":
        return _win32_read()

    for tool in (["wl-paste", "--no-newline"], ["xclip", "-selection", "clipboard", "-o"], ["xsel", "--clipboard", "--output"]):
        if shutil.which(tool[0]):
            out = _run_clip_cmd(tool)
            if out is not None:
                return _normalize_for_paste(out.decode("utf-8", errors="replace"))
    ps_wsl = shutil.which("powershell.exe") or (
        "/mnt/c/Windows/System32/WindowsPowerShell/v1.0/powershell.exe"
        if os.path.exists("/mnt/c/Windows/System32/WindowsPowerShell/v1.0/powershell.exe")
        else None
    )
    if ps_wsl:
        out = _run_clip_cmd(
            [ps_wsl, "-NoProfile", "-Command", "[Console]::OutputEncoding = [Text.Encoding]::UTF8; Get-Clipboard -Raw"],
            timeout=2.5,
        )
        if out is not None:
            text = _normalize_for_paste(out.decode("utf-8", errors="replace"))
            return text[:-1] if text.endswith("\n") else text
    return None
