"""Optional Everything (voidtools) integration: index-based discovery.

Everything answers "which folders named X exist and how big are they" in
milliseconds because it reads the NTFS index instead of walking the disk. Its
answers are hints: logical sizes, indexed volumes only, no hard-link or sparse
awareness. The scripts use it to find candidates and always measure a target
directly before deleting it.

`es.exe` talks to the running Everything instance over window messages, so it
does not work from WSL, containers or Session 0; there the Everything HTTP
server is the alternative (see references/tools.md).
"""

from __future__ import annotations

import csv
import io
import os
import shutil
import subprocess
from dataclasses import dataclass

from . import sysinfo

_TIMEOUT = 60


@dataclass(frozen=True)
class Entry:
    """One Everything result."""

    path: str
    size: int
    modified: str = ""


def find_es() -> str | None:
    """Locate `es.exe` on PATH or in the usual install locations."""
    if not sysinfo.IS_WINDOWS:
        return None
    found = shutil.which("es") or shutil.which("es.exe")
    if found:
        return found
    local = os.environ.get("LOCALAPPDATA", "")
    candidates = [
        os.path.join(local, "Microsoft", "WinGet", "Links", "es.exe"),
        os.path.join(local, "Everything", "es.exe"),
        r"C:\Program Files\Everything\es.exe",
        r"C:\Program Files (x86)\Everything\es.exe",
        r"C:\Program Files\Everything 1.5a\es.exe",
    ]
    return next((path for path in candidates if os.path.isfile(path)), None)


def _run(args: list[str], timeout: int = _TIMEOUT) -> str | None:
    executable = find_es()
    if not executable:
        return None
    try:
        done = subprocess.run(
            [executable, *args],
            capture_output=True,
            timeout=timeout,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if done.returncode != 0:
        return None
    return done.stdout.decode("utf-8", errors="replace")


def version() -> str | None:
    """Version of the running Everything instance, or `None`."""
    out = _run(["-get-everything-version"], timeout=15)
    return out.strip() if out and out.strip() else None


def _query(search: str, *, folders: bool, limit: int, path: str | None) -> list[Entry]:
    args = [
        "-csv",
        "-no-header",
        "-full-path-and-name",
        "-size",
        "-size-format",
        "1",
        "-date-modified",
        "-date-format",
        "1",
        "-no-digit-grouping",
        "-n",
        str(limit),
        "/ad" if folders else "/a-d",
        "-sort",
        "size-descending",
    ]
    if path:
        args += ["-path", path]
    out = _run([*args, search])
    if not out:
        return []
    entries: list[Entry] = []
    for row in csv.reader(io.StringIO(out, newline="")):
        if len(row) < 2:
            continue
        name = row[0]
        if folders and len(name) > 3:
            name = name.rstrip("\\/")
        try:
            size = int(row[1])
        except ValueError:
            continue
        entries.append(Entry(name, size, row[2] if len(row) > 2 else ""))
    return entries


def folders(search: str, *, limit: int = 100, path: str | None = None) -> list[Entry]:
    """Folders matching `search`, largest first."""
    return _query(search, folders=True, limit=limit, path=path)


def files(search: str, *, limit: int = 100, path: str | None = None) -> list[Entry]:
    """Files matching `search`, largest first."""
    return _query(search, folders=False, limit=limit, path=path)


def newest_file(path: str) -> str | None:
    """ISO-8601 modification time of the newest file below `path`, or `None`."""
    out = _run(
        [
            "-csv",
            "-no-header",
            "-full-path-and-name",
            "-date-modified",
            "-date-format",
            "1",
            "-no-digit-grouping",
            "-n",
            "1",
            "/a-d",
            "-sort",
            "date-modified-descending",
            "-path",
            path,
        ]
    )
    if not out:
        return None
    for row in csv.reader(io.StringIO(out, newline="")):
        if len(row) >= 2 and row[1]:
            return row[1]
    return None


def drop_nested(entries: list[Entry]) -> list[Entry]:
    """Remove entries that live inside another entry (no double counting)."""
    keys = sorted((os.path.normcase(os.path.abspath(entry.path)) for entry in entries), key=len)
    kept: list[str] = []
    for key in keys:
        if not any(key.startswith(parent + os.sep) for parent in kept):
            kept.append(key)
    kept_set = set(kept)
    return [entry for entry in entries if os.path.normcase(os.path.abspath(entry.path)) in kept_set]
