#!/usr/bin/env python3
"""Inventory Python virtual environments and how their files are linked.

uv installs packages from its cache with a link mode. The Windows default is
``hardlink``: an environment on the same volume as the cache consists mostly of
hard links into the cache and costs almost nothing, so deleting it frees little.
When the cache is on another volume uv copies every file and the environment
costs its full size. An environment can also hold copies on the same volume,
for example because packages were installed while the cache lived elsewhere.

Read-only unless ``--apply ... --execute`` re-links chosen environments with
``uv sync --frozen --link-mode <mode> --reinstall``. A plain re-sync does not
change files that are already installed; the reinstall does. Symlinks are only
used across volumes: uv discourages them because the environment then depends
on the cache and ``uv cache clean`` breaks it.

An environment whose base interpreter no longer exists cannot be re-linked; with
``--recreate`` it is deleted and rebuilt from its lockfile instead.

By default an environment is judged from its largest files that the Everything
index knows and scaled with the index size; ``--full`` walks every file.

Examples:
    uv run scripts/venvs.py
    uv run scripts/venvs.py --root D:\\Projects --min-size 200MB
    uv run scripts/venvs.py --full
    uv run scripts/venvs.py --apply venv-003 --execute
"""

# /// script
# requires-python = ">=3.13"
# dependencies = ["dclean"]
#
# [tool.uv.sources]
# dclean = { path = ".", editable = true }
# ///

from __future__ import annotations

import argparse
import collections
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path

from dclean import everything, sizes, sysinfo, text

EVERYTHING_LIMIT = 400
DEFAULT_SAMPLE = 1000
ENUMERATION_CAP = 20000
MAJORITY = 0.5
MOSTLY_LINKED = 0.8
SKIP_DIRS = {"node_modules", "__pycache__", "site-packages"}
# Hidden folders that never hold an environment; `.venv` and friends are still entered.
HIDDEN_SKIP = {".git", ".svn", ".hg", ".tox", ".nox", ".mypy_cache", ".ruff_cache", ".pytest_cache"}
RESYNC = ["uv", "sync", "--frozen", "--link-mode", "{mode}", "--reinstall"]


def is_link(st: os.stat_result) -> bool:
    """True for symlinks, junctions and other reparse points."""
    return stat.S_ISLNK(st.st_mode) or bool(getattr(st, "st_file_attributes", 0) & 0x400)


def link_kind(path: str, st: os.stat_result, seen: set[tuple[int, int]]) -> str | None:
    """Classify one file as ``copied``, ``hardlinked``, ``linked`` or nothing."""
    if is_link(st):
        return "linked"
    if not stat.S_ISREG(st.st_mode):
        return None
    if st.st_nlink > 1:
        key = (st.st_dev, st.st_ino)
        if key in seen:
            return None
        seen.add(key)
        return "hardlinked"
    return "copied"


def scaled(totals: dict[str, int], total: int, **extra: int) -> dict[str, int]:
    """Split ``total`` the way the sampled bytes split."""
    data = totals["copied"] + totals["hardlinked"]
    share = totals["copied"] / data if data else 0.0
    total = max(total, data)
    copied = int(totals["copied"] + (total - data) * share)
    counts = {"bytes": total, "copied": copied if data else 0, "hardlinked": total - copied if data else 0, "partial": 0}
    return {**counts, **extra}


def index_sample_counts(root: str, index_size: int, sample: int) -> dict[str, int]:
    """Estimate the split of ``index_size`` from the largest files the Everything index knows.

    Files below 64 KiB carry little of the bytes and are assumed to split like
    the rest. Returns ``sampled == 0`` when the index knows no such file.
    """
    entries = everything.files("size:>64kb", limit=sample, path=root)
    seen: set[tuple[int, int]] = set()
    totals = {"copied": 0, "hardlinked": 0}
    links = denied = picked = 0
    for entry in entries:
        try:
            st = os.lstat(entry.path)
        except OSError:
            denied += 1
            continue
        kind = link_kind(entry.path, st, seen)
        if kind in totals:
            totals[kind] += st.st_size
            picked += 1
        elif kind == "linked":
            links += 1
    return scaled(totals, index_size, linked=links, files=len(entries), denied=denied, sampled=picked)


def list_files(root: str, cap: int = ENUMERATION_CAP) -> tuple[list[str], int]:
    """Paths of up to ``cap`` regular files below ``root`` and the number of links.

    Breadth-first and without a per-file stat, so a capped list still spreads
    over every package instead of covering only the first folder walked.
    """
    paths: list[str] = []
    links = 0
    queue: collections.deque[str] = collections.deque([root])
    while queue and len(paths) < cap:
        current = queue.popleft()
        try:
            with os.scandir(current) as entries:
                for entry in entries:
                    if entry.is_symlink():
                        links += 1
                    elif entry.is_dir(follow_symlinks=False):
                        queue.append(entry.path)
                    else:
                        paths.append(entry.path)
                        if len(paths) >= cap:
                            break
        except OSError:
            continue
    return paths, links


def tree_sample_counts(root: str, index_size: int, sample: int) -> dict[str, int]:
    """Estimate the split of ``index_size`` from every n-th file of the environment."""
    paths, links = list_files(root)
    step = max(1, len(paths) // sample)
    seen: set[tuple[int, int]] = set()
    totals = {"copied": 0, "hardlinked": 0}
    picked = denied = 0
    for path in paths[::step]:
        try:
            st = os.lstat(path)
        except OSError:
            denied += 1
            continue
        kind = link_kind(path, st, seen)
        if kind in totals:
            totals[kind] += st.st_size
            picked += 1
    return scaled(totals, index_size, linked=links, files=len(paths), denied=denied, sampled=picked)


def classify(root: str, deadline: float | None = None) -> dict[str, int]:
    """Count the bytes below ``root`` by how each file is linked (every file)."""
    counts = {"bytes": 0, "copied": 0, "hardlinked": 0, "linked": 0, "denied": 0, "partial": 0, "sampled": 0}
    seen: set[tuple[int, int]] = set()
    stack = [root]
    while stack:
        if deadline is not None and time.monotonic() > deadline:
            counts["partial"] = 1
            break
        current = stack.pop()
        try:
            with os.scandir(current) as entries:
                for entry in entries:
                    try:
                        st = sizes.entry_stat(entry)
                    except OSError:
                        counts["denied"] += 1
                        continue
                    if entry.is_symlink():
                        counts["linked"] += 1
                        continue
                    if stat.S_ISDIR(st.st_mode):
                        stack.append(entry.path)
                        continue
                    kind = link_kind(entry.path, st, seen)
                    if kind in ("copied", "hardlinked"):
                        counts["bytes"] += st.st_size
                        counts[kind] += st.st_size
                        counts["sampled"] += 1
        except OSError:
            counts["denied"] += 1
    return {**counts, "files": counts["sampled"]}


def judge(counts: dict[str, int], made_by_uv: bool, *, cache_same_volume: bool | None) -> tuple[str, str]:
    """Return ``(verdict, advice)`` for one environment.

    ``efficient`` and ``symlinked`` need no action; every other verdict names
    the link mode a re-link should use (``hardlink``, ``symlink``) or why there
    is none (``foreign``).
    """
    data = counts["copied"] + counts["hardlinked"] + counts["linked"]
    if data == 0:
        return "empty", "no packages installed"
    if counts["linked"] / data >= MAJORITY:
        return "symlinked", "already symlinked to the cache: never run uv cache clean on this machine"
    if counts["hardlinked"] / data >= MOSTLY_LINKED:
        return "efficient", "mostly hard links into the uv cache: deleting frees only the copied part"
    if not made_by_uv:
        return "foreign", "copies from a non-uv environment: only deleting or recreating with uv frees them"
    if cache_same_volume is False:
        return "symlink", "the cache is on another volume: symlinks would free about the copied amount, uv discourages them"
    return "hardlink", "copies although the cache is on this volume: re-linking to hard links frees about the copied amount"


def interpreter_missing(venv: str) -> bool:
    """True when the base interpreter a ``pyvenv.cfg`` points at no longer exists."""
    try:
        pairs = [line.split("=", 1) for line in Path(venv, "pyvenv.cfg").read_text(encoding="utf-8").splitlines() if "=" in line]
    except OSError:
        return False
    home = next((value.strip() for key, value in pairs if key.strip() == "home"), "")
    return bool(home) and not os.path.isdir(home)


def creator(venv: str) -> str:
    """Who made the environment, from ``pyvenv.cfg``."""
    try:
        pairs = [line.split("=", 1) for line in Path(venv, "pyvenv.cfg").read_text(encoding="utf-8").splitlines() if "=" in line]
    except OSError:
        return "unknown"
    config = {key.strip(): value.strip() for key, value in pairs}
    if "uv" in config:
        return f"uv {config['uv']}"
    if "virtualenv" in config:
        return f"virtualenv {config['virtualenv']}"
    return f"{config.get('implementation', 'Python')} venv {config.get('version_info', '')}".strip()


def uv_cache_dir() -> str | None:
    """Cache directory uv reports, or ``None`` when uv is not installed."""
    if not shutil.which("uv"):
        return None
    try:
        done = subprocess.run(["uv", "cache", "dir"], capture_output=True, text=True, timeout=60, check=False)
    except (OSError, subprocess.SubprocessError):
        return None
    return done.stdout.strip() if done.returncode == 0 and done.stdout.strip() else None


def same_volume(first: str, second: str) -> bool | None:
    """True when both paths live on one volume; ``None`` when a path is missing."""
    try:
        return os.stat(first).st_dev == os.stat(second).st_dev
    except OSError:
        return None


def symlink_possible() -> bool:
    """True when this user may create symbolic links (Developer Mode or elevation on Windows)."""
    with tempfile.TemporaryDirectory() as folder:
        target = os.path.join(folder, "target")
        Path(target).write_text("x", encoding="utf-8")
        try:
            os.symlink(target, os.path.join(folder, "link"))
        except (OSError, NotImplementedError):
            return False
    return True


@dataclass
class Env:
    """One virtual environment."""

    id: str
    path: str
    project: str
    made_by: str
    counts: dict[str, int] = field(default_factory=dict)
    cache_same_volume: bool | None = None
    verdict: str = "-"
    advice: str = ""
    sampled: bool = False
    broken: bool = False
    recreate: bool = False

    @property
    def made_by_uv(self) -> bool:
        return self.made_by.startswith("uv")

    @property
    def has_lock(self) -> bool:
        return os.path.isfile(os.path.join(self.project, "uv.lock"))

    @property
    def command(self) -> str:
        mode = "symlink" if self.verdict == "symlink" else "hardlink"
        return " ".join(part.format(mode=mode) for part in RESYNC)


def find_environments(root: str | None, use_everything: bool) -> list[tuple[str, int | None]]:
    """Directories that hold a ``pyvenv.cfg``, with the size the index reports (or ``None``)."""
    found: list[tuple[str, int | None]] = []
    if use_everything and sysinfo.IS_WINDOWS:
        for name in (".venv", "venv"):
            found += [(entry.path, entry.size) for entry in everything.folders(f"exact:{name}", limit=EVERYTHING_LIMIT, path=root)]
    else:
        for start in [root] if root else [str(Path.home())]:
            for dirpath, dirnames, _ in os.walk(start):
                if "pyvenv.cfg" in os.listdir(dirpath):
                    found.append((dirpath, None))
                    dirnames[:] = []
                    continue
                dirnames[:] = [name for name in dirnames if name not in SKIP_DIRS | HIDDEN_SKIP]
    seen: set[str] = set()
    unique: list[tuple[str, int | None]] = []
    for path, size in found:
        key = os.path.normcase(os.path.abspath(path))
        if key not in seen and os.path.isfile(os.path.join(path, "pyvenv.cfg")):
            seen.add(key)
            unique.append((os.path.abspath(path), size))
    return unique


def inspect(path: str, index_size: int | None, cache: str | None, *, full: bool, sample: int, deadline: float | None) -> Env:
    """Measure one environment and judge it.

    With an index size the split is estimated and the result marked as sampled:
    from the largest indexed files, or from a spread of files when the index
    knows none. A full walk that hits its time budget is scaled the same way.
    """
    env = Env("-", path, os.path.dirname(path), creator(path), broken=interpreter_missing(path))
    if index_size and not full:
        env.counts = index_sample_counts(path, index_size, sample)
        if env.counts["sampled"] == 0:
            env.counts = tree_sample_counts(path, index_size, sample)
        env.sampled = True
    else:
        env.counts = classify(path, deadline)
        if env.counts["partial"] and index_size and env.counts["bytes"]:
            env.counts = scaled(env.counts, index_size, linked=env.counts["linked"], denied=env.counts["denied"])
            env.sampled = True
    if cache:
        env.cache_same_volume = same_volume(path, cache)
    env.verdict, env.advice = judge(env.counts, env.made_by_uv, cache_same_volume=env.cache_same_volume)
    return env


def apply(env: Env, execute: bool) -> str:
    """Re-link one environment; returns what happened.

    An environment whose base interpreter no longer exists cannot be re-linked:
    it is recreated from its lockfile when ``--recreate`` was given, and only
    then. The environment directory is the only thing removed.
    """
    if not shutil.which("uv"):
        return "skipped: uv is not installed"
    if not env.made_by_uv:
        return "skipped: not made by uv"
    if not env.has_lock:
        return "skipped: no uv.lock next to the environment (recreating needs one)"
    if env.broken:
        if not env.recreate:
            return "skipped: its interpreter is gone (pass --recreate to rebuild it)"
        if not execute:
            return "would delete the environment and run uv sync --frozen --link-mode hardlink"
        try:
            shutil.rmtree(env.path, onexc=_on_rm_error)
        except OSError as exc:
            return f"failed: cannot remove the dead environment: {exc}"
        return _run_sync(env, "hardlink", recreate=True)
    if env.verdict not in ("hardlink", "symlink"):
        return "skipped: nothing to re-link"
    if env.verdict == "symlink" and not symlink_possible():
        return "skipped: this user may not create symlinks (enable Developer Mode or run elevated)"
    return _run_sync(env, "symlink" if env.verdict == "symlink" else "hardlink", recreate=False)


def _on_rm_error(func: object, path: str, exc_info: object) -> None:
    """Retry a read-only file removal with its write bit set (Windows)."""
    try:
        os.chmod(path, stat.S_IWRITE)
        Path(path).unlink()
    except OSError:
        pass


def _run_sync(env: Env, mode: str, *, recreate: bool) -> str:
    """Run ``uv sync`` for one environment and report the copied bytes after it."""
    command = ["uv", "sync", "--frozen", "--link-mode", mode, *([] if recreate else ["--reinstall"])]
    try:
        done = subprocess.run(command, cwd=env.project, capture_output=True, text=True, timeout=1800, check=False)
    except (OSError, subprocess.SubprocessError) as exc:
        return f"failed: {exc}"
    tail = " ".join((done.stdout + done.stderr).split())[-200:]
    if done.returncode != 0:
        return f"failed (exit {done.returncode}): {tail}"
    after = classify(env.path)
    freed = env.counts["copied"] - after["copied"]
    verb = "recreated" if recreate else "re-linked"
    return f"{verb}: copied {text.human(env.counts['copied'])} -> {text.human(after['copied'])}, about {text.human(freed)} no longer duplicated"


def _select(envs: list[Env], wanted: list[str]) -> set[str]:
    """Resolve ``--apply`` values: ids, or the states ``broken`` and ``copies``.

    Selecting by state keeps an approval stable while ids, which follow the
    size order, move between runs.
    """
    chosen: set[str] = set()
    for value in wanted:
        if value == "broken":
            chosen.update(env.id for env in envs if env.broken)
        elif value == "copies":
            chosen.update(env.id for env in envs if not env.broken and env.verdict in ("hardlink", "symlink"))
        else:
            chosen.add(value)
    return chosen


def main(argv: list[str] | None = None) -> int:
    """Entry point."""
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--root", metavar="PATH", help="look only below this folder (default: everywhere the index knows, else the home folder)")
    parser.add_argument("--no-everything", action="store_true", help="walk the folders instead of using the Everything index")
    parser.add_argument("--full", action="store_true", help="walk every file instead of sampling (slow on large environments)")
    parser.add_argument("--sample", type=int, default=DEFAULT_SAMPLE, metavar="N", help=f"largest files to stat per environment (default {DEFAULT_SAMPLE})")
    parser.add_argument("--min-size", type=text.parse_size, default=50 * 1000 * 1000, metavar="SIZE", help="hide and skip smaller environments (default 50MB)")
    parser.add_argument("--limit", type=int, default=40, metavar="N", help="rows in the table (default 40)")
    parser.add_argument("--max-seconds", type=int, default=120, metavar="N", help="time budget per environment for --full (default 120, 0 = unlimited)")
    parser.add_argument(
        "--apply", nargs="*", default=[], metavar="ID", help="re-link these environments: ids, or 'broken' / 'copies' (dry-run unless --execute)"
    )
    parser.add_argument("--recreate", action="store_true", help="rebuild applied environments whose interpreter is gone")
    parser.add_argument("--execute", action="store_true", help="really run uv sync --reinstall")
    parser.add_argument("--json", action="store_true", help="print JSON instead of tables")
    args = parser.parse_args(argv)

    use_everything = not args.no_everything and everything.version() is not None
    cache = uv_cache_dir()
    found = find_environments(args.root, use_everything)
    found.sort(key=lambda item: -(item[1] or 0))
    envs: list[Env] = []
    for path, index_size in found:
        if index_size is not None and index_size < args.min_size:
            continue  # the index already says this environment is too small to matter
        deadline = time.monotonic() + args.max_seconds if args.max_seconds > 0 else None
        try:
            envs.append(inspect(path, index_size, cache, full=args.full, sample=args.sample, deadline=deadline))
        except OSError:
            continue
    envs.sort(key=lambda env: -env.counts["copied"])
    for index, env in enumerate(envs, start=1):
        env.id = f"venv-{index:03d}"
        env.recreate = args.recreate
    selected = _select(envs, args.apply)
    results = {env.id: apply(env, args.execute) for env in envs if env.id in selected}

    if args.json:
        records = [{**env.__dict__, "has_lock": env.has_lock, "command": env.command} for env in envs]
        print(text.dumps({"uv_cache": cache, "results": results, "environments": records}))
        return 0
    print(f"disk-cleanup venvs  {sysinfo.os_description()}   uv cache: {cache or 'uv not installed'}")
    print("size = bytes in the environment; copied = what deleting it really frees; hard-linked = shared with the uv cache")
    print()
    rows = [
        [env.id, env.project, text.human(env.counts["bytes"]), text.human(env.counts["copied"]), text.human(env.counts["hardlinked"]), env.made_by, env.verdict]
        for env in envs
        if env.counts["bytes"] >= args.min_size
    ]
    print(text.md_table(["id", "project", "size", "copied", "hard-linked", "made by", "verdict"], rows[: args.limit]))
    print()
    for env in envs[: args.limit]:
        if env.verdict in ("hardlink", "symlink", "foreign"):
            print(f"  {env.id}: {env.advice}")
            print(f"      after approval: {env.command}{'' if env.has_lock else '  (no uv.lock next to it)'}")
    total_copied = sum(env.counts["copied"] for env in envs)
    relinkable = sum(env.counts["copied"] for env in envs if env.verdict in ("hardlink", "symlink"))
    print()
    print(f"deleting every environment would free about {text.human(total_copied)}; re-linking the uv copies could free about {text.human(relinkable)}")
    if any(env.verdict == "symlink" for env in envs):
        print("uv discourages symlinks: the environment then depends on the cache and 'uv cache clean' breaks it.")
    broken = [env for env in envs if env.broken]
    if broken:
        copied = sum(env.counts["copied"] for env in broken)
        print(
            f"note: {len(broken)} environment(s) point at an interpreter that is gone ({text.human(copied)} of copies); "
            "--apply <id> --recreate recreates them from their lockfile"
        )
    if any(env.sampled for env in envs):
        print(f"note: numbers are estimated from up to {args.sample} large files per environment and the index size; --full walks every file")
    for env in envs:
        if env.id in results:
            print(f"  {env.id}: {results[env.id]}")
    if args.apply:
        print(f"applied {len(results)} of {len(envs)} environment(s)")
    if args.apply and not args.execute:
        print("dry-run only; repeat with --execute to re-link the approved environments")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
