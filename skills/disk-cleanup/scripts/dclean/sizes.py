"""Size measurement that respects links, hard links, sparse files and budgets.

Rules the measurements follow (each one is a way numbers usually lie):

- Reparse points and symbolic links are counted, never followed.
- A hard-linked file is counted once per measurement.
- `allocated` reports the bytes occupied on disk, so sparse and compressed
  files (VHDX, Docker images, NTFS compression) do not inflate the result.
- `eligible_*` counts only files that pass an age cutoff, computed from the
  newest of access, creation/status-change and modification time.
- A deadline turns a long walk into a partial result instead of a hang.
"""

from __future__ import annotations

import ctypes
import os
import stat
import sys
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from fnmatch import fnmatch

IS_WINDOWS = sys.platform == "win32"
_REPARSE_POINT = 0x400
_INVALID_SIZE = 0xFFFFFFFF
_FILE_ATTRIBUTE_COMPRESSED = 0x800
_FILE_ATTRIBUTE_SPARSE_FILE = 0x200
# Virtual-disk and image formats that are often sparse or compressed.
_SPARSE_PRONE = frozenset({".vhdx", ".avhdx", ".vhd", ".vmdk", ".qcow2", ".vdi", ".dmg", ".img", ".iso", ".wim", ".esd"})
_kernel32 = None


def _kernel() -> object | None:
    """Return a kernel32 handle that keeps the last error for `get_last_error`."""
    global _kernel32
    if _kernel32 is None and IS_WINDOWS:
        handle = ctypes.WinDLL("kernel32", use_last_error=True)
        handle.GetCompressedFileSizeW.argtypes = [ctypes.c_wchar_p, ctypes.POINTER(ctypes.c_ulong)]
        handle.GetCompressedFileSizeW.restype = ctypes.c_ulong
        _kernel32 = handle
    return _kernel32


def allocated_size(path: str, st: os.stat_result) -> int:
    """Bytes occupied on disk; falls back to the logical size."""
    if IS_WINDOWS:
        kernel = _kernel()
        if kernel is not None:
            high = ctypes.c_ulong(0)
            low = kernel.GetCompressedFileSizeW(path, ctypes.byref(high))
            if not (low == _INVALID_SIZE and ctypes.get_last_error() != 0):
                return (high.value << 32) | low
        return st.st_size
    blocks = getattr(st, "st_blocks", None)
    return blocks * 512 if blocks is not None else st.st_size


def file_size(path: str, st: os.stat_result, allocated: bool) -> int:
    """Bytes on disk, or the logical size where the two are known to be equal.

    On Windows the exact on-disk size costs one extra open per file (about four
    times the walk time). It is only asked for when the file is compressed or
    sparse or has a format that often is; every other file is taken at its
    logical size.
    """
    if not allocated:
        return st.st_size
    if not IS_WINDOWS:
        return allocated_size(path, st)
    attributes = getattr(st, "st_file_attributes", 0)
    if attributes & (_FILE_ATTRIBUTE_COMPRESSED | _FILE_ATTRIBUTE_SPARSE_FILE) or os.path.splitext(path)[1].lower() in _SPARSE_PRONE:
        return allocated_size(path, st)
    return st.st_size


def is_link(entry: os.DirEntry[str], st: os.stat_result) -> bool:
    """True for symlinks, junctions, mount points and cloud placeholders."""
    if entry.is_symlink():
        return True
    if IS_WINDOWS:
        return bool(getattr(st, "st_file_attributes", 0) & _REPARSE_POINT)
    return False


def entry_stat(entry: os.DirEntry[str]) -> os.stat_result:
    """Stat without following links, with a real hard-link count.

    On Windows ``DirEntry.stat()`` reports ``st_nlink``, ``st_ino`` and ``st_dev``
    as zero, which would hide every hard link; ``os.lstat`` is both correct and
    faster there. On POSIX the directory entry already carries the truth.
    """
    return os.lstat(entry.path) if IS_WINDOWS else entry_stat(entry)


def last_touch(st: os.stat_result) -> float:
    """Newest of access, status-change/creation and modification time."""
    return max(st.st_atime, st.st_ctime, st.st_mtime)


@dataclass
class Measure:
    """Result of measuring one path."""

    bytes: int = 0
    files: int = 0
    eligible_bytes: int = 0
    eligible_files: int = 0
    oldest: float | None = None
    newest: float | None = None
    denied: int = 0
    links: int = 0
    hardlinks: int = 0
    shared_bytes: int = 0
    partial: bool = False

    @property
    def exclusive_bytes(self) -> int:
        """Bytes deleting the tree really frees: files that no other name shares."""
        return self.bytes - self.shared_bytes

    def track(self, mtime: float) -> None:
        """Record a file modification time in the oldest/newest window."""
        if self.oldest is None or mtime < self.oldest:
            self.oldest = mtime
        if self.newest is None or mtime > self.newest:
            self.newest = mtime


def _add_file(
    result: Measure,
    path: str,
    st: os.stat_result,
    *,
    cutoff: float | None,
    allocated: bool,
    file_glob: str,
    seen: set[tuple[int, int]],
) -> None:
    if file_glob and not fnmatch(os.path.basename(path).lower(), file_glob.lower()):
        return
    if st.st_nlink > 1:
        key = (st.st_dev, st.st_ino)
        if key in seen:
            result.hardlinks += 1
            return
        seen.add(key)
    size = file_size(path, st, allocated)
    result.files += 1
    result.bytes += size
    if st.st_nlink > 1:
        result.shared_bytes += size
    result.track(st.st_mtime)
    if cutoff is None or last_touch(st) < cutoff:
        result.eligible_files += 1
        result.eligible_bytes += size


def measure(
    path: str,
    *,
    cutoff: float | None = None,
    deadline: float | None = None,
    allocated: bool = True,
    file_glob: str = "",
    recursive: bool = True,
) -> Measure:
    """Measure one file or directory tree.

    Args:
        path: File or directory to measure.
        cutoff: Epoch seconds; only files last touched before it are eligible.
        deadline: `time.monotonic()` value after which the walk stops.
        allocated: Report bytes on disk instead of logical sizes.
        file_glob: Only count files whose name matches this glob.
        recursive: Descend into subdirectories.
    """
    result = Measure()
    seen: set[tuple[int, int]] = set()
    try:
        st = os.lstat(path)
    except OSError:
        result.denied += 1
        return result
    if stat.S_ISREG(st.st_mode):
        _add_file(result, path, st, cutoff=cutoff, allocated=allocated, file_glob=file_glob, seen=seen)
        return result
    if not stat.S_ISDIR(st.st_mode):
        return result
    stack: list[tuple[str, int]] = [(path, 0)]
    while stack:
        if deadline is not None and time.monotonic() > deadline:
            result.partial = True
            break
        current, depth = stack.pop()
        try:
            with os.scandir(current) as entries:
                for entry in entries:
                    try:
                        entry_st = entry_stat(entry)
                    except OSError:
                        result.denied += 1
                        continue
                    if is_link(entry, entry_st):
                        result.links += 1
                        continue
                    if stat.S_ISDIR(entry_st.st_mode):
                        if recursive or depth == 0:
                            stack.append((entry.path, depth + 1))
                        continue
                    if stat.S_ISREG(entry_st.st_mode):
                        _add_file(
                            result,
                            entry.path,
                            entry_st,
                            cutoff=cutoff,
                            allocated=allocated,
                            file_glob=file_glob,
                            seen=seen,
                        )
        except OSError:
            result.denied += 1
    return result


def _entries(path: str) -> Iterator[os.DirEntry[str]]:
    with os.scandir(path) as entries:
        yield from entries


@dataclass
class TreeDir:
    """One directory of a top-down walk."""

    path: str
    depth: int
    bytes: int
    files: int


@dataclass
class TreeFile:
    """One large file of a top-down walk."""

    path: str
    bytes: int
    mtime: float


@dataclass
class Tree:
    """Result of a top-down walk."""

    dirs: list[TreeDir] = field(default_factory=list)
    big_files: list[TreeFile] = field(default_factory=list)
    denied: int = 0
    links: int = 0
    partial: bool = False


def _new_frame(path: str, depth: int) -> list[object]:
    return [path, depth, 0, 0, _entries(path)]


def walk_tree(
    root: str,
    *,
    max_depth: int = 2,
    min_size: int = 1 << 30,
    big_file_size: int = 1 << 30,
    deadline: float | None = None,
    allocated: bool = True,
    on_dir: Callable[[str, str, int], bool] | None = None,
) -> Tree:
    """Walk `root` once and report the large directories and files below it.

    Args:
        root: Directory to walk.
        max_depth: Deepest directory level that is reported (1 = children).
        min_size: Minimum bytes for a directory to be reported.
        big_file_size: Minimum bytes for a file to be reported.
        deadline: `time.monotonic()` value after which the walk stops.
        allocated: Report bytes on disk instead of logical sizes.
        on_dir: Called for every directory below the root with
            `(name, path, depth)`; return True to treat it as a leaf that the
            caller handles itself (its subtree is measured, not descended).
    """
    tree = Tree()
    seen: set[tuple[int, int]] = set()
    frames: list[list[object]] = [_new_frame(root, 0)]
    while frames:
        if deadline is not None and time.monotonic() > deadline:
            tree.partial = True
            break
        frame = frames[-1]
        try:
            entry = next(frame[4])  # type: ignore[arg-type]
        except StopIteration:
            frames.pop()
            if frames:
                parent = frames[-1]
                parent[2] = int(parent[2]) + int(frame[2])  # type: ignore[arg-type]
                parent[3] = int(parent[3]) + int(frame[3])  # type: ignore[arg-type]
            depth = int(frame[1])  # type: ignore[arg-type]
            if 0 < depth <= max_depth and int(frame[2]) >= min_size:  # type: ignore[arg-type]
                tree.dirs.append(TreeDir(str(frame[0]), depth, int(frame[2]), int(frame[3])))  # type: ignore[arg-type]
            continue
        except OSError:
            tree.denied += 1
            frame[4] = iter(())
            continue
        try:
            st = entry_stat(entry)
        except OSError:
            tree.denied += 1
            continue
        if is_link(entry, st):
            tree.links += 1
            continue
        if stat.S_ISDIR(st.st_mode):
            depth = int(frame[1]) + 1  # type: ignore[arg-type]
            if on_dir is not None and on_dir(entry.name, entry.path, depth):
                leaf = measure(entry.path, deadline=deadline, allocated=allocated)
                frame[2] = int(frame[2]) + leaf.bytes  # type: ignore[arg-type]
                frame[3] = int(frame[3]) + leaf.files  # type: ignore[arg-type]
                continue
            frames.append(_new_frame(entry.path, depth))
            continue
        if not stat.S_ISREG(st.st_mode):
            continue
        if st.st_nlink > 1:
            key = (st.st_dev, st.st_ino)
            if key in seen:
                continue
            seen.add(key)
        size = file_size(entry.path, st, allocated)
        frame[2] = int(frame[2]) + size  # type: ignore[arg-type]
        frame[3] = int(frame[3]) + 1  # type: ignore[arg-type]
        if size >= big_file_size:
            tree.big_files.append(TreeFile(entry.path, size, st.st_mtime))
    tree.dirs.sort(key=lambda item: (-item.bytes, item.path))
    tree.big_files.sort(key=lambda item: (-item.bytes, item.path))
    return tree
