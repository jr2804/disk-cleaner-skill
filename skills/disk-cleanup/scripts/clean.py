#!/usr/bin/env python3
"""Execute the approved part of a scan plan.

Dry-run by default: without `--execute` nothing is deleted, moved or run.
Every target is re-derived from the rule catalogue and re-checked against the
protected locations immediately before it is touched, so an old or edited plan
cannot widen what gets deleted. Items that need elevation, a system tool or the
owning application are never executed here: the script prints the exact command
for the user to run.

Examples:
    uv run scripts/clean.py --plan ~/.disk-cleanup/scan.json --ids win.user-temp win.uv-cache
    uv run scripts/clean.py --plan plan.json --tier safe --execute
    uv run scripts/clean.py --plan plan.json --ids win.downloads --allow-review --execute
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
import ctypes
import json
import os
import shutil
import stat
import subprocess
import sys
import time
import urllib.parse
from dataclasses import dataclass, field
from fnmatch import fnmatch
from pathlib import Path
from typing import Any

from dclean import rules as catalogue
from dclean import safety, sizes, sysinfo, text

FO_DELETE = 3
FOF_SILENT = 0x0004
FOF_NOCONFIRMATION = 0x0010
FOF_ALLOWUNDO = 0x0040
FOF_NOERRORUI = 0x0400
BOOT_MARGIN_SECONDS = 180
NATIVE_TIMEOUT = 900


def state_dir() -> Path:
    """Directory for plans and logs, outside every cleanup target."""
    return Path(os.environ.get("DISK_CLEANUP_STATE_DIR") or Path.home() / ".disk-cleanup")


@dataclass
class Deletion:
    """What one delete pass did (or would do)."""

    files: int = 0
    bytes: int = 0
    kept_recent: int = 0
    kept_protected: int = 0
    links: int = 0
    locked: int = 0
    denied: int = 0
    dirs_removed: int = 0


@dataclass
class Outcome:
    """Result for one plan item."""

    id: str
    tier: str
    action: str = "-"
    result: str = "-"
    bytes: int = 0
    files: int = 0
    detail: str = ""
    targets: list[str] = field(default_factory=list)


@dataclass
class Context:
    """Shared state for one run."""

    args: argparse.Namespace
    elevated: bool
    boot: float | None
    drives: list[str]
    script: str


def _cutoff(rule: catalogue.Rule, args: argparse.Namespace, ctx: Context) -> float | None:
    now = time.time()
    age = now - args.min_age_days * 86400 if args.min_age_days > 0 else None
    if rule.since_boot and ctx.boot is not None:
        before_boot = ctx.boot - BOOT_MARGIN_SECONDS
        return max(before_boot, age) if age is not None else before_boot
    return age


def resolve_native(argv: tuple[str, ...]) -> list[str] | None:
    """Resolve a native command to an executable argv, or `None` when unavailable.

    A tool that is not on ``PATH`` is still available when mise manages it, so
    mise is the second attempt before the command counts as missing.
    """
    if argv[0] == "{PYTHON}":
        rest = list(argv[3:])
        if subprocess.run([sys.executable, "-m", "pip", "--version"], capture_output=True, check=False).returncode == 0:
            return [sys.executable, "-m", "pip", *rest]
        pip = shutil.which("pip") or shutil.which("pip3")
        return [pip, *rest] if pip else None
    executable = shutil.which(argv[0])
    if executable:
        return [executable, *argv[1:]]
    mise = shutil.which("mise")
    return [mise, "exec", "--", *argv] if mise else None


def run_native(argv: list[str]) -> tuple[int, str]:
    """Run a native maintenance command and return its exit code and last output."""
    try:
        done = subprocess.run(argv, capture_output=True, text=True, timeout=NATIVE_TIMEOUT, check=False)
    except (OSError, subprocess.SubprocessError) as exc:
        return 1, str(exc)
    tail = " ".join((done.stdout + done.stderr).split())[-300:]
    return done.returncode, tail


def _delete_file(path: str, st: os.stat_result, result: Deletion, ctx: Context, cutoff: float | None) -> None:
    name = os.path.basename(path)
    file_glob = ctx.args.file_glob
    if file_glob and not fnmatch(name.lower(), file_glob.lower()):
        return
    if safety.file_blocked(name):
        result.kept_protected += 1
        return
    if cutoff is not None and sizes.last_touch(st) >= cutoff:
        result.kept_recent += 1
        return
    size = sizes.allocated_size(path, st) if not ctx.args.apparent else st.st_size
    if ctx.args.execute:
        try:
            os.unlink(path)
        except PermissionError:
            if not sysinfo.IS_WINDOWS:
                result.locked += 1
                return
            try:
                os.chmod(path, stat.S_IWRITE)
                os.unlink(path)
            except OSError:
                result.locked += 1
                return
        except OSError:
            result.locked += 1
            return
    result.files += 1
    result.bytes += size


def delete_tree(
    root: str,
    *,
    cutoff: float | None,
    ctx: Context,
    file_glob: str = "",
    recursive: bool = True,
    remove_root: bool = False,
) -> Deletion:
    """Delete eligible files below `root`; links and protected names are skipped, empty folders removed.

    The root folder itself is removed only with remove_root.
    """
    result = Deletion()
    stack: list[tuple[str, bool]] = [(root, False)]
    while stack:
        path, post = stack.pop()
        if post:
            if (path != root or remove_root) and ctx.args.execute:
                try:
                    os.rmdir(path)
                    result.dirs_removed += 1
                except OSError:
                    pass
            continue
        try:
            st = os.lstat(path)
        except OSError:
            result.denied += 1
            continue
        if not stat.S_ISDIR(st.st_mode):
            if stat.S_ISREG(st.st_mode):
                _delete_file(path, st, result, ctx, cutoff)
            continue
        stack.append((path, True))
        try:
            with os.scandir(path) as entries:
                for entry in entries:
                    try:
                        entry_st = sizes.entry_stat(entry)
                    except OSError:
                        result.denied += 1
                        continue
                    if sizes.is_link(entry, entry_st):
                        result.links += 1
                        continue
                    if stat.S_ISDIR(entry_st.st_mode):
                        if safety.file_blocked(entry.name):
                            result.kept_protected += 1
                            continue
                        if recursive or path == root:
                            stack.append((entry.path, False))
                        continue
                    if stat.S_ISREG(entry_st.st_mode):
                        _delete_file(entry.path, entry_st, result, ctx, cutoff)
        except OSError:
            result.denied += 1
    return result


def _in_trash(path: str) -> bool:
    key = safety.norm(path)
    if sysinfo.IS_WINDOWS:
        drive = os.path.splitdrive(os.path.abspath(path))[0]
        return key.startswith(safety.norm(os.path.join(drive + os.sep, "$Recycle.Bin")) + os.sep)
    roots = [Path.home() / ".local" / "share" / "Trash", Path.home() / ".Trash"]
    return any(key.startswith(safety.norm(str(root)) + os.sep) for root in roots)


def _trash_windows(path: str) -> str | None:
    drive = os.path.splitdrive(os.path.abspath(path))[0]
    if not os.path.isdir(os.path.join(drive + os.sep, "$Recycle.Bin")):
        return "this volume has no Recycle Bin"

    class FileOp(ctypes.Structure):
        _fields_ = [
            ("hwnd", ctypes.c_void_p),
            ("wFunc", ctypes.c_uint),
            ("pFrom", ctypes.c_wchar_p),
            ("pTo", ctypes.c_wchar_p),
            ("fFlags", ctypes.c_uint16),
            ("fAnyOperationsAborted", ctypes.c_int),
            ("hNameMappings", ctypes.c_void_p),
            ("lpszProgressTitle", ctypes.c_wchar_p),
        ]

    shell32 = ctypes.windll.shell32
    shell32.SHFileOperationW.argtypes = [ctypes.POINTER(FileOp)]
    shell32.SHFileOperationW.restype = ctypes.c_int
    op = FileOp()
    op.wFunc = FO_DELETE
    op.pFrom = os.path.abspath(path) + "\0\0"
    op.fFlags = FOF_ALLOWUNDO | FOF_NOCONFIRMATION | FOF_SILENT | FOF_NOERRORUI
    code = shell32.SHFileOperationW(ctypes.byref(op))
    if code != 0:
        return f"shell error {code}"
    if op.fAnyOperationsAborted:
        return "the shell aborted the operation"
    if os.path.lexists(path):
        return "the shell did not move the item"
    return None


def _trash_macos(path: str) -> str | None:
    escaped = os.path.abspath(path).replace("\\", "\\\\").replace('"', '\\"')
    script = f'tell application "Finder" to delete (POSIX file "{escaped}")'
    done = subprocess.run(["osascript", "-e", script], capture_output=True, text=True, timeout=300, check=False)
    if done.returncode != 0:
        return (done.stderr or "osascript failed").strip()[-200:]
    return None if not os.path.lexists(path) else "Finder did not move the item"


def _trash_xdg(path: str) -> str | None:
    trash_dir = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share") / "Trash"
    files_dir, info_dir = trash_dir / "files", trash_dir / "info"
    try:
        files_dir.mkdir(parents=True, exist_ok=True)
        info_dir.mkdir(parents=True, exist_ok=True)
        if os.stat(path).st_dev != os.stat(files_dir).st_dev:
            return "the Trash is on another volume"
    except OSError as exc:
        return str(exc)
    name = os.path.basename(os.path.abspath(path))
    destination = files_dir / name
    counter = 1
    while destination.exists():
        counter += 1
        destination = files_dir / f"{name}.{counter}"
    info = f"[Trash Info]\nPath={urllib.parse.quote(os.path.abspath(path))}\nDeletionDate={time.strftime('%Y-%m-%dT%H:%M:%S')}\n"
    try:
        (info_dir / f"{destination.name}.trashinfo").write_text(info, encoding="utf-8")
        os.rename(path, destination)
    except OSError as exc:
        return str(exc)
    return None


def trash(path: str) -> str | None:
    """Move `path` to the Recycle Bin / Trash; return why it failed, or `None`."""
    if sysinfo.IS_WINDOWS:
        return _trash_windows(path)
    if sysinfo.IS_MACOS:
        return _trash_macos(path)
    return _trash_xdg(path)


def _size_of(path: str, ctx: Context) -> int:
    return sizes.measure(path, allocated=not ctx.args.apparent).bytes


def _remove_tree(target: str, rule: catalogue.Rule, out: Outcome, ctx: Context) -> None:
    args = ctx.args
    if rule.tier == "review" and not args.permanent:
        if _in_trash(target):
            out.targets.append(f"{target}: skipped, it is the Trash itself (use --permanent to empty it)")
            return
        size = _size_of(target, ctx)
        if not args.execute:
            out.targets.append(f"{target}: would move to the Trash ({text.human(size)})")
            out.bytes += size
            return
        error = trash(target)
        if error:
            out.targets.append(f"{target}: not moved to the Trash: {error}")
            return
        out.bytes += size
        out.targets.append(f"{target}: moved to the Trash ({text.human(size)})")
        return
    deletion = delete_tree(
        target,
        cutoff=_cutoff(rule, args, ctx),
        ctx=ctx,
        file_glob=rule.file_glob,
        recursive=rule.recursive,
    )
    out.bytes += deletion.bytes
    out.files += deletion.files
    out.targets.append(
        f"{target}: {'deleted' if args.execute else 'would delete'} {deletion.files} files, {text.human(deletion.bytes)}"
        + (f"; kept {deletion.kept_recent} recent" if deletion.kept_recent else "")
        + (f"; kept {deletion.kept_protected} protected" if deletion.kept_protected else "")
        + (f"; {deletion.locked} locked" if deletion.locked else "")
        + (f"; {deletion.links} links skipped" if deletion.links else "")
        + (f"; {deletion.denied} unreadable" if deletion.denied else "")
    )


def process_rule(item: dict[str, Any], ctx: Context) -> Outcome:
    """Handle one catalogue item of the plan."""
    args = ctx.args
    out = Outcome(item["id"], item["tier"])
    rule = catalogue.rule_by_id(item["id"])
    if rule is None:
        out.result = "unknown-rule"
        return out
    if rule.tier in ("manual", "system"):
        out.action = "handoff"
        out.result = "handoff"
        out.detail = rule.command or "see the references"
        return out
    if rule.admin and not ctx.elevated:
        out.result = "needs-elevation"
        return out
    if rule.tier == "review" and not args.allow_review:
        out.result = "needs-allow-review"
        return out
    if rule.guards and item.get("guards_running") and rule.tier == "rebuild" and not args.force:
        out.result = "app-running"
        out.detail = "close " + ", ".join(item["guards_running"]) + " first (or pass --force)"
        return out
    if rule.native:
        argv = resolve_native(rule.native)
        out.action = "native"
        if argv is None:
            out.result = "native-unavailable"
            out.detail = f"{rule.native[0]} not found; no file deletion is substituted"
            return out
        out.detail = " ".join(argv)
        if not args.execute:
            out.result = "dry-run"
            return out
        code, tail = run_native(argv)
        out.result = "native-ok" if code == 0 else "native-failed"
        out.detail += f" (exit {code}) {tail}"
        return out
    out.action = "delete" if rule.tier != "review" or args.permanent else "trash"
    for target in catalogue.rule_paths(rule, ctx.drives):
        reason = safety.validate_target(target, rule, ctx.drives)
        if reason:
            out.targets.append(f"{target}: refused: {reason}")
            continue
        if not os.path.lexists(target):
            out.targets.append(f"{target}: already absent")
            continue
        _remove_tree(target, rule, out, ctx)
    out.result = "done" if args.execute else "dry-run"
    if any("refused" in line for line in out.targets):
        out.result += " (with refusals)"
    return out


def process_artifact(item: dict[str, Any], ctx: Context) -> Outcome:
    """Handle one build or dependency directory found by name."""
    args = ctx.args
    out = Outcome(item["id"], item["tier"])
    rule = catalogue.artifact_by_id(item.get("rule", ""))
    path = item.get("path") or (item.get("paths") or [{}])[0].get("path", "")
    if rule is None or not path:
        out.result = "unknown-rule"
        return out
    reason = safety.validate_artifact(path, rule)
    if reason:
        out.result = "refused"
        out.detail = reason
        return out
    has_manifest = catalogue.manifest_present(rule, os.path.dirname(os.path.abspath(path)))
    tier = rule.tier if has_manifest else rule.tier_without_manifest
    out.tier = tier
    if tier == "review" and not args.allow_review:
        out.result = "needs-allow-review"
        out.detail = "no manifest proves it can be rebuilt" if not has_manifest else rule.cost
        return out
    if args.min_age_days > 0:
        newest = sizes.measure(path, allocated=False).newest
        if newest is not None and newest >= time.time() - args.min_age_days * 86400:
            out.result = "recent-activity"
            out.detail = f"touched {text.iso(newest)}; pass --min-age-days 0 to act anyway"
            return out
    if tier == "review" and not args.permanent:
        out.action = "trash"
        size = _size_of(path, ctx)
        if not args.execute:
            out.result = "dry-run"
            out.detail = f"would move to the Trash ({text.human(size)})"
            out.bytes = size
            return out
        error = trash(path)
        out.result = "done" if error is None else "trash-failed"
        out.detail = error or f"moved to the Trash ({text.human(size)})"
        out.bytes = 0 if error else size
        return out
    out.action = "delete"
    deletion = delete_tree(path, cutoff=None, ctx=ctx, remove_root=True)
    out.bytes = deletion.bytes
    out.files = deletion.files
    out.result = "done" if args.execute else "dry-run"
    out.detail = f"{deletion.files} files, {text.human(deletion.bytes)}"
    return out


def select(items: list[dict[str, Any]], args: argparse.Namespace) -> list[dict[str, Any]]:
    """Items the user approved on the command line, in plan order."""
    chosen: list[dict[str, Any]] = []
    seen: set[str] = set()
    for item in items:
        wanted = (args.ids and item["id"] in args.ids) or (args.tier and item["tier"] in args.tier) or (args.all_safe and item["tier"] in ("safe", "rebuild"))
        if wanted and item["id"] not in seen:
            seen.add(item["id"])
            chosen.append(item)
    return chosen


def main(argv: list[str] | None = None) -> int:
    """Entry point."""
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--plan", required=True, help="scan.json written by scan.py")
    parser.add_argument("--ids", nargs="*", default=[], metavar="ID", help="item ids to act on, e.g. win.user-temp art-001")
    parser.add_argument("--tier", nargs="*", default=[], choices=catalogue.TIERS, help="act on every item of these tiers")
    parser.add_argument("--all-safe", action="store_true", help="act on every safe and rebuild item")
    parser.add_argument("--execute", action="store_true", help="really delete, move or run (default is a dry-run)")
    parser.add_argument("--allow-review", action="store_true", help="allow review-tier items (moved to the Trash unless --permanent)")
    parser.add_argument("--permanent", action="store_true", help="delete review-tier items instead of moving them to the Trash")
    parser.add_argument("--force", action="store_true", help="act even when an app that uses the cache is running")
    parser.add_argument("--min-age-days", type=int, default=7, metavar="N", help="keep files touched in the last N days (default 7)")
    parser.add_argument("--apparent", action="store_true", help="count logical instead of on-disk sizes")
    parser.add_argument("--file-glob", default="", metavar="GLOB", help="only delete files matching this glob")
    parser.add_argument("--log", metavar="FILE", help="audit log (default: ~/.disk-cleanup/actions.log.jsonl)")
    parser.add_argument("--json", action="store_true", help="print the outcome as JSON")
    args = parser.parse_args(argv)

    plan = json.loads(Path(args.plan).read_text(encoding="utf-8"))
    chosen = select(plan.get("items", []), args)
    if not chosen:
        print("nothing selected: pass --ids, --tier or --all-safe (see --help)")
        return 3
    drives = [volume["root"] for volume in plan.get("volumes", [])] or None
    ctx = Context(args=args, elevated=sysinfo.is_elevated(), boot=sysinfo.boot_time(), drives=drives or [], script=str(Path(__file__).resolve()))
    before = {volume["root"]: sysinfo.free_bytes(volume["root"]) for volume in plan.get("volumes", [])}

    outcomes: list[Outcome] = []
    for item in chosen:
        outcome = process_artifact(item, ctx) if item.get("kind") == "artifact" else process_rule(item, ctx)
        outcomes.append(outcome)
        if args.execute:
            log_path = Path(args.log) if args.log else state_dir() / "actions.log.jsonl"
            log_path.parent.mkdir(parents=True, exist_ok=True)
            with log_path.open("a", encoding="utf-8") as handle:
                record = {
                    "ts": text.now_iso(),
                    "id": outcome.id,
                    "tier": outcome.tier,
                    "action": outcome.action,
                    "result": outcome.result,
                    "bytes": outcome.bytes,
                    "files": outcome.files,
                    "detail": outcome.detail,
                    "targets": outcome.targets,
                }
                handle.write(json.dumps(record, ensure_ascii=False, default=str) + "\n")
    after = {root: sysinfo.free_bytes(root) for root in before}

    if args.json:
        print(text.dumps({"executed": args.execute, "outcomes": [outcome.__dict__ for outcome in outcomes], "free_before": before, "free_after": after}))
    else:
        mode = "EXECUTED" if args.execute else "DRY-RUN (nothing changed)"
        print(f"disk-cleanup clean  {mode}  elevated: {'yes' if ctx.elevated else 'no'}")
        print()
        print(
            text.md_table(
                ["id", "tier", "action", "result", "files", "size", "detail"],
                [[o.id, o.tier, o.action, o.result, str(o.files) if o.files else "-", text.human(o.bytes), o.detail] for o in outcomes],
            )
        )
        for outcome in outcomes:
            for line in outcome.targets:
                print(f"  {outcome.id}: {line}")
        print()
        rows = []
        for root, free_before in before.items():
            free_after = after.get(root)
            if free_before is None or free_after is None:
                continue
            rows.append([root, text.human(free_before), text.human(free_after), text.human(free_after - free_before)])
        if rows:
            print(text.md_table(["volume", "free before", "free now", "net change"], rows))
        handoffs = [o for o in outcomes if o.result in ("handoff", "needs-elevation", "native-unavailable", "app-running")]
        if handoffs:
            print()
            print("not executed here:")
            for outcome in handoffs:
                print(f"  {outcome.id} ({outcome.result}): {outcome.detail}")
            blocked = [o.id for o in outcomes if o.result == "needs-elevation"]
            if blocked:
                command = f"uv run {ctx.script} --plan {args.plan} --ids {' '.join(blocked)} --execute"
                print(f"  run this in an elevated shell (Windows: right-click > Run as administrator; sudo if enabled): {command}")
    failed = [o for o in outcomes if o.result in ("native-failed", "trash-failed", "unknown-rule")]
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
