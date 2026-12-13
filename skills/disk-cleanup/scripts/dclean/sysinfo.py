"""Host facts: operating system, elevation, boot time, volumes, processes.

Everything here is standard library only and never raises on an unknown host:
callers get `None` or an empty collection when a fact cannot be established.
"""

from __future__ import annotations

import contextlib
import ctypes
import os
import platform
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass

IS_WINDOWS = sys.platform == "win32"
IS_MACOS = sys.platform == "darwin"
IS_LINUX = sys.platform.startswith("linux")
DRIVE_FIXED = 3


def os_name() -> str:
    """Return `"windows"`, `"macos"`, `"linux"` or `"other"`."""
    if IS_WINDOWS:
        return "windows"
    if IS_MACOS:
        return "macos"
    if IS_LINUX:
        return "linux"
    return "other"


def os_description() -> str:
    """Human-readable OS string, for example `windows 11 (10.0.26100)`."""
    if IS_WINDOWS:
        try:
            return f"windows {platform.win32_ver()[0]} ({platform.win32_ver()[1]})"
        except (IndexError, OSError):
            return "windows"
    return f"{os_name()} {platform.release()}"


def is_elevated() -> bool:
    """True when the current process has administrator / root rights."""
    if IS_WINDOWS:
        try:
            return bool(ctypes.windll.shell32.IsUserAnAdmin())
        except (AttributeError, OSError):
            return False
    geteuid = getattr(os, "geteuid", None)
    return bool(geteuid and geteuid() == 0)


def boot_time() -> float | None:
    """Epoch seconds of the last system boot, or `None` when unknown.

    Files untouched since before this moment are leftovers of earlier sessions
    (idea from MyHelperTools `clean_temp_files.py`).
    """
    if IS_WINDOWS:
        try:
            uptime_ms = ctypes.windll.kernel32.GetTickCount64()
        except (AttributeError, OSError):
            return None
        return time.time() - uptime_ms / 1000.0
    if IS_LINUX:
        try:
            with open("/proc/uptime", encoding="ascii") as handle:
                return time.time() - float(handle.read().split()[0])
        except (OSError, ValueError, IndexError):
            return None
    if IS_MACOS:
        try:
            out = subprocess.run(
                ["sysctl", "-n", "kern.boottime"],
                capture_output=True,
                text=True,
                timeout=10,
                check=False,
            ).stdout
            return float(int(out.split("sec =")[1].split(",")[0]))
        except (OSError, ValueError, IndexError, subprocess.SubprocessError):
            return None
    return None


@dataclass(frozen=True)
class Volume:
    """One local fixed volume."""

    root: str
    label: str
    total: int
    free: int
    filesystem: str


def _windows_volumes() -> list[Volume]:
    kernel32 = ctypes.windll.kernel32
    kernel32.GetDriveTypeW.restype = ctypes.c_uint
    mask = kernel32.GetLogicalDrives()
    found: list[Volume] = []
    for index in range(26):
        if not mask & (1 << index):
            continue
        root = f"{chr(65 + index)}:\\"
        if kernel32.GetDriveTypeW(root) != DRIVE_FIXED:
            continue
        free = ctypes.c_ulonglong(0)
        total = ctypes.c_ulonglong(0)
        total_free = ctypes.c_ulonglong(0)
        if not kernel32.GetDiskFreeSpaceExW(root, ctypes.byref(free), ctypes.byref(total), ctypes.byref(total_free)):
            continue
        label = ctypes.create_unicode_buffer(261)
        filesystem = ctypes.create_unicode_buffer(261)
        kernel32.GetVolumeInformationW(root, label, 261, None, None, None, filesystem, 261)
        found.append(Volume(root, label.value, int(total.value), int(free.value), filesystem.value))
    return found


def _posix_volumes() -> list[Volume]:
    roots: list[str] = [os.sep]
    if IS_MACOS:
        with contextlib.suppress(OSError):
            roots += [os.path.join("/Volumes", name) for name in os.listdir("/Volumes")]
    seen: set[str] = set()
    found: list[Volume] = []
    for root in roots:
        if root in seen:
            continue
        seen.add(root)
        try:
            usage = shutil.disk_usage(root)
        except OSError:
            continue
        found.append(Volume(root, "", usage.total, usage.free, ""))
    return found


def volumes() -> list[Volume]:
    """Local fixed volumes with total and free bytes."""
    return _windows_volumes() if IS_WINDOWS else _posix_volumes()


def free_bytes(path: str) -> int | None:
    """Free bytes on the volume that holds `path` (`None` when unknown)."""
    try:
        return shutil.disk_usage(path).free
    except OSError:
        return None


_process_cache: set[str] | None = None


def _windows_processes() -> set[str]:
    out = subprocess.run(
        ["tasklist", "/FO", "CSV", "/NH"],
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    ).stdout
    names: set[str] = set()
    for line in out.splitlines():
        if line.startswith('"'):
            names.add(line.split('","')[0].strip('"').lower())
    return names


def _linux_processes() -> set[str]:
    names: set[str] = set()
    for pid in os.listdir("/proc"):
        if not pid.isdigit():
            continue
        try:
            with open(f"/proc/{pid}/comm", encoding="utf-8", errors="replace") as handle:
                names.add(handle.read().strip().lower())
        except OSError:
            continue
    return names


def _macos_processes() -> set[str]:
    out = subprocess.run(
        ["ps", "-A", "-o", "comm="],
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    ).stdout
    return {os.path.basename(line.strip()).lower() for line in out.splitlines() if line.strip()}


def running_processes() -> set[str]:
    """Lower-cased executable names of the running processes (cached)."""
    global _process_cache
    if _process_cache is None:
        try:
            if IS_WINDOWS:
                _process_cache = _windows_processes()
            elif IS_LINUX:
                _process_cache = _linux_processes()
            elif IS_MACOS:
                _process_cache = _macos_processes()
            else:
                _process_cache = set()
        except (OSError, subprocess.SubprocessError):
            _process_cache = set()
    return _process_cache


def process_running(names: tuple[str, ...]) -> list[str]:
    """Return the subset of `names` that is currently running."""
    running = running_processes()
    return [name for name in names if name.lower() in running]
