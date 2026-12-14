#!/usr/bin/env python3
"""Scan the machine for reclaimable space and write an approvable plan.

Default (no arguments): a full scan of every local fixed volume. It measures
the known locations of the rule catalogue, finds build and dependency
directories by name, lists the largest folders and files, and writes a JSON
plan that `clean.py` and `report.py` read. Nothing is deleted or changed.

Examples:
    uv run scripts/scan.py
    uv run scripts/scan.py --drives C: --min-size 200MB --out plan.json
    uv run scripts/scan.py --tree C:\\Users\\me\\Downloads --depth 2
    uv run scripts/scan.py --big-files D:\\ --min-size 2GB
    uv run scripts/scan.py --rules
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
import os
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any

from dclean import everything, safety, sizes, sysinfo, text
from dclean import rules as catalogue

BOOT_MARGIN_SECONDS = 180
DEFAULT_MAX_SECONDS = 300
TREE_MIN_SIZE = 1 << 30
BIG_FILE_SIZE = 1 << 30
EVERYTHING_LIMIT = 40
TREE_CANDIDATES = 200


def state_dir() -> Path:
    """Directory for plans and logs, outside every cleanup target."""
    return Path(os.environ.get("DISK_CLEANUP_STATE_DIR") or Path.home() / ".disk-cleanup")


def _cutoff(rule: catalogue.Rule, min_age_days: int, boot: float | None) -> float | None:
    """Age cutoff for a rule: files last touched before it are eligible."""
    now = time.time()
    age = now - min_age_days * 86400 if min_age_days > 0 else None
    if rule.since_boot and boot is not None:
        before_boot = boot - BOOT_MARGIN_SECONDS
        return max(before_boot, age) if age is not None else before_boot
    return age


def _path_entry(path: str, result: sizes.Measure) -> dict[str, Any]:
    return {
        "path": path,
        "bytes": result.bytes,
        "files": result.files,
        "eligible_bytes": result.eligible_bytes,
        "eligible_files": result.eligible_files,
        "oldest": text.iso(result.oldest),
        "newest": text.iso(result.newest),
        "denied": result.denied,
        "links": result.links,
        "hardlinks": result.hardlinks,
        "partial": result.partial,
    }


def _measure_rule(
    rule: catalogue.Rule,
    drives: list[str],
    *,
    cutoff: float | None,
    deadline: float | None,
    allocated: bool,
    elevated: bool,
) -> dict[str, Any] | None:
    entries: list[dict[str, Any]] = []
    if not rule.measure:
        entries = [
            {
                "path": path,
                "bytes": None,
                "files": None,
                "eligible_bytes": None,
                "eligible_files": None,
                "oldest": None,
                "newest": None,
                "denied": 0,
                "links": 0,
                "hardlinks": 0,
                "partial": False,
            }
            for path in catalogue.rule_paths(rule, drives)
            if os.path.lexists(path)
        ]
        if not entries:
            return None
        return {
            "id": rule.id,
            "kind": "rule",
            "title": rule.title,
            "tier": rule.tier,
            "admin": rule.admin,
            "what": rule.what,
            "cost": rule.cost,
            "native": list(rule.native),
            "command": rule.command,
            "relocate": rule.relocate,
            "since_boot": rule.since_boot,
            "guards_running": sysinfo.process_running(rule.guards),
            "bytes": None,
            "files": None,
            "eligible_bytes": None,
            "eligible_files": None,
            "oldest": None,
            "newest": None,
            "denied": 0,
            "partial": False,
            "needs_elevation": rule.admin and not elevated,
            "source": "not-measured",
            "paths": entries,
        }
    for path in catalogue.rule_paths(rule, drives):
        if not os.path.lexists(path):
            continue
        result = sizes.measure(
            path,
            cutoff=cutoff,
            deadline=None,
            allocated=allocated,
            file_glob=rule.file_glob,
            recursive=rule.recursive,
        )
        entries.append(_path_entry(path, result))
    if not entries:
        return None
    total = sum(entry["bytes"] for entry in entries)
    eligible = sum(entry["eligible_bytes"] for entry in entries)
    denied = sum(entry["denied"] for entry in entries)
    return {
        "id": rule.id,
        "kind": "rule",
        "title": rule.title,
        "tier": rule.tier,
        "admin": rule.admin,
        "what": rule.what,
        "cost": rule.cost,
        "native": list(rule.native),
        "command": rule.command,
        "relocate": rule.relocate,
        "since_boot": rule.since_boot,
        "guards_running": sysinfo.process_running(rule.guards),
        "bytes": total,
        "files": sum(entry["files"] for entry in entries),
        "eligible_bytes": eligible,
        "eligible_files": sum(entry["eligible_files"] for entry in entries),
        "oldest": min((entry["oldest"] for entry in entries if entry["oldest"]), default=None),
        "newest": max((entry["newest"] for entry in entries if entry["newest"]), default=None),
        "denied": denied,
        "partial": any(entry["partial"] for entry in entries),
        "needs_elevation": rule.admin and not elevated and denied > 0,
        "source": "walk",
        "paths": entries,
    }


def _artifact_item(
    rule: catalogue.ArtifactRule,
    path: str,
    size: int,
    *,
    source: str,
    index: int,
    cutoff: float | None,
    newest: str | None = None,
    files: int | None = None,
) -> dict[str, Any]:
    parent = os.path.dirname(os.path.abspath(path))
    has_manifest = catalogue.manifest_present(rule, parent)
    tier = rule.tier if has_manifest else rule.tier_without_manifest
    newest_ts = _epoch(newest)
    eligible = None if newest_ts is None else (size if cutoff is None or newest_ts < cutoff else 0)
    return {
        "id": f"art-{index:03d}",
        "kind": "artifact",
        "rule": rule.id,
        "path": path,
        "title": f"{rule.title}: {path}",
        "tier": tier,
        "admin": False,
        "what": rule.what,
        "cost": rule.cost if has_manifest else f"{rule.cost}; no manifest found next to it, so recovery is unproven",
        "rebuild": rule.rebuild,
        "manifest": has_manifest,
        "guards_running": sysinfo.process_running(rule.guards),
        "bytes": size,
        "files": files,
        "eligible_bytes": eligible,
        "eligible_files": files if eligible else 0,
        "oldest": None,
        "newest": newest,
        "denied": 0,
        "partial": False,
        "needs_elevation": False,
        "source": source,
        "paths": [
            {
                "path": path,
                "bytes": size,
                "files": files,
                "eligible_bytes": eligible,
                "eligible_files": None,
                "oldest": None,
                "newest": newest,
                "denied": 0,
                "links": 0,
                "hardlinks": 0,
                "partial": False,
            }
        ],
    }


def _epoch(value: str | None) -> float | None:
    """Parse an ISO-8601 timestamp; `None` when it is missing or unusable."""
    if not value:
        return None
    try:
        return datetime.fromisoformat(value).timestamp()
    except ValueError:
        return None


def _covered_by_rules(path: str, rule_paths: set[str]) -> bool:
    """True when a catalogue rule already measures this path, or lives inside it."""
    key = safety.norm(path)
    return any(key == covered or key.startswith(covered + os.sep) or covered.startswith(key + os.sep) for covered in rule_paths)


def _artifacts_from_everything(rule_paths: set[str], drives: list[str], cutoff: float | None) -> list[dict[str, Any]]:
    found: list[tuple[catalogue.ArtifactRule, str, int]] = []
    for rule in catalogue.ARTIFACT_RULES:
        for name in rule.names:
            search = name if name.endswith("*") else f"exact:{name}"
            for entry in everything.folders(search, limit=200):
                path = entry.path
                if drives and not any(os.path.normcase(path).startswith(os.path.normcase(root)) for root in drives):
                    continue
                if not os.path.isdir(path) or safety.protected_reason(path) or _covered_by_rules(path, rule_paths):
                    continue
                found.append((rule, path, entry.size))
    unique: dict[str, tuple[catalogue.ArtifactRule, str, int]] = {}
    for rule, path, size in found:
        unique.setdefault(safety.norm(path), (rule, path, size))
    entries = everything.drop_nested([everything.Entry(path, size) for _, path, size in unique.values()])
    kept = {safety.norm(entry.path) for entry in entries}
    ordered = sorted((value for key, value in unique.items() if key in kept), key=lambda value: -value[2])
    return [
        _artifact_item(rule, path, size, source="everything", index=index + 1, cutoff=cutoff, newest=everything.newest_file(path))
        for index, (rule, path, size) in enumerate(ordered)
    ]


def _walk_volume(root: str, *, deadline: float | None, allocated: bool) -> tuple[sizes.Tree, list[tuple[catalogue.ArtifactRule, str, sizes.Measure]]]:
    artifacts: list[tuple[catalogue.ArtifactRule, str, sizes.Measure]] = []

    def on_dir(name: str, path: str, depth: int) -> bool:
        rule = catalogue.artifact_for_name(name)
        if rule is None or safety.protected_reason(path):
            return False
        artifacts.append((rule, path, sizes.measure(path, deadline=deadline, allocated=allocated)))
        return True

    tree = sizes.walk_tree(
        root,
        max_depth=2,
        min_size=TREE_MIN_SIZE,
        big_file_size=BIG_FILE_SIZE,
        deadline=deadline,
        allocated=allocated,
        on_dir=on_dir,
    )
    return tree, artifacts


def _print_rules(os_name: str) -> None:
    rows = [[rule.id, rule.tier, "yes" if rule.admin else "no", rule.title, rule.what, rule.cost] for rule in catalogue.rules_for(os_name)]
    print(f"rules for {os_name} ({len(rows)}); native commands and system commands are in the JSON plan")
    print(text.md_table(["id", "tier", "admin", "title", "what", "cost"], rows))
    print()
    print(
        text.md_table(
            ["id", "tier", "names", "needs manifest", "what"],
            [[rule.id, rule.tier, ", ".join(rule.names), ", ".join(rule.manifests) or "-", rule.what] for rule in catalogue.ARTIFACT_RULES],
        )
    )


def _table(items: list[dict[str, Any]], min_size: int, rows_per_tier: int) -> tuple[str, int]:
    order = {tier: index for index, tier in enumerate(catalogue.TIERS)}
    shown = [item for item in items if (item["eligible_bytes"] or item["bytes"] or 0) >= min_size or item["tier"] in ("system", "manual")]
    shown.sort(key=lambda item: (order.get(item["tier"], 9), -(item["eligible_bytes"] or item["bytes"] or 0)))
    limited: list[dict[str, Any]] = []
    hidden = 0
    for tier in catalogue.TIERS:
        group = [item for item in shown if item["tier"] == tier]
        limited.extend(group[:rows_per_tier])
        hidden += max(0, len(group) - rows_per_tier)
    rows = []
    for item in limited:
        notes = []
        if item["admin"]:
            notes.append("admin")
        if item.get("needs_elevation"):
            notes.append("size unknown without elevation")
        if item["guards_running"]:
            notes.append("close " + ", ".join(item["guards_running"]))
        if item["denied"]:
            notes.append(f"{item['denied']} unreadable")
        if item["partial"]:
            notes.append("partial")
        if item.get("rule") == "dev.python-venv":
            notes.append("size may be hard links into the uv cache: venvs.py shows the real share")
        if item.get("manifest") is False:
            notes.append("no manifest")
        unmeasured = item["partial"] and not item["files"]
        rows.append(
            [
                item["id"],
                item["tier"],
                "not measured" if unmeasured else text.human(item["bytes"]),
                "-" if unmeasured or item["eligible_bytes"] is None else text.human(item["eligible_bytes"]),
                item["title"],
                "; ".join(notes),
            ]
        )
    return text.md_table(["id", "tier", "size", "eligible", "item", "notes"], rows), hidden


def _totals(items: list[dict[str, Any]]) -> dict[str, int]:
    totals = dict.fromkeys(catalogue.TIERS, 0)
    for item in items:
        if item["tier"] in totals:
            totals[item["tier"]] += item["eligible_bytes"] or 0
    return totals


def cmd_scan(args: argparse.Namespace) -> int:
    """Full scan: volumes, catalogue rules, artifacts, largest folders and files."""
    started = time.time()
    os_name = sysinfo.os_name()
    elevated = sysinfo.is_elevated()
    boot = sysinfo.boot_time()
    deadline = time.monotonic() + args.max_seconds if args.max_seconds > 0 else None
    all_volumes = sysinfo.volumes()
    wanted = [os.path.normcase(root.rstrip("\\/")) for root in args.drives] if args.drives else None
    volumes = [v for v in all_volumes if wanted is None or os.path.normcase(v.root.rstrip("\\/")) in wanted]
    drives = [volume.root for volume in volumes] or [catalogue.env_map().get("SYSTEMDRIVE", "C:")]

    items: list[dict[str, Any]] = []
    for rule in catalogue.rules_for(os_name):
        item = _measure_rule(
            rule,
            drives,
            cutoff=_cutoff(rule, args.min_age_days, boot),
            deadline=deadline,
            allocated=not args.apparent,
            elevated=elevated,
        )
        if item:
            items.append(item)
    rule_paths = {safety.norm(path) for rule in catalogue.rules_for(os_name) for path in catalogue.rule_paths(rule, drives)}

    trees: list[dict[str, Any]] = []
    big_files: list[dict[str, Any]] = []
    warnings: list[str] = []
    everything_version = None if args.no_everything else everything.version()
    artifact_cutoff = time.time() - args.min_age_days * 86400 if args.min_age_days > 0 else None
    if everything_version:
        items.extend(_artifacts_from_everything(rule_paths, drives, artifact_cutoff))
        for volume in volumes:
            biggest = everything.folders("", limit=TREE_CANDIDATES, path=volume.root)
            trees.extend({"path": entry.path, "bytes": entry.size, "source": "everything"} for entry in everything.drop_nested(biggest))
            big_files.extend(
                {"path": entry.path, "bytes": entry.size, "modified": entry.modified}
                for entry in everything.files("size:>1gb", limit=EVERYTHING_LIMIT, path=volume.root)
            )
        warnings.append(f"Everything {everything_version}: folder and file sizes come from the index (logical size, indexed volumes only)")
    elif not args.no_tree:
        discovered: list[tuple[catalogue.ArtifactRule, str, sizes.Measure]] = []
        for volume in volumes:
            tree, artifacts = _walk_volume(volume.root, deadline=deadline, allocated=not args.apparent)
            discovered.extend(artifacts)
            trees.extend({"path": item.path, "bytes": item.bytes, "files": item.files, "source": "walk"} for item in tree.dirs)
            big_files.extend({"path": item.path, "bytes": item.bytes, "modified": text.iso(item.mtime)} for item in tree.big_files)
            if tree.partial:
                warnings.append(f"{volume.root}: time budget reached, folder list is partial")
            if tree.denied:
                warnings.append(f"{volume.root}: {tree.denied} folders unreadable (run elevated for a complete picture)")
        discovered.sort(key=lambda value: -value[2].bytes)
        items.extend(
            _artifact_item(rule, path, result.bytes, source="walk", index=index + 1, cutoff=artifact_cutoff, newest=text.iso(result.newest), files=result.files)
            for index, (rule, path, result) in enumerate(discovered)
        )

    plan = {
        "schema": 1,
        "generated_at": text.now_iso(),
        "host": {
            "os": os_name,
            "description": sysinfo.os_description(),
            "elevated": elevated,
            "boot_time": text.iso(boot),
            "user": os.environ.get("USERNAME") or os.environ.get("USER") or "",
        },
        "options": {"min_age_days": args.min_age_days, "allocated": not args.apparent, "max_seconds": args.max_seconds, "everything": everything_version},
        "volumes": [{"root": v.root, "label": v.label, "total": v.total, "free": v.free, "filesystem": v.filesystem} for v in volumes],
        "items": items,
        "trees": sorted(trees, key=lambda entry: -entry["bytes"]),
        "big_files": sorted(big_files, key=lambda entry: -entry["bytes"]),
        "totals": _totals(items),
        "warnings": warnings,
        "elapsed_seconds": round(time.time() - started, 1),
    }
    out_file = Path(args.out) if args.out else state_dir() / "scan.json"
    out_file.parent.mkdir(parents=True, exist_ok=True)
    out_file.write_text(text.dumps(plan), encoding="utf-8")

    if args.json:
        print(text.dumps(plan))
        return 0
    print(f"disk-cleanup scan  {plan['generated_at']}  {sysinfo.os_description()}  elevated: {'yes' if elevated else 'no'}")
    print(f"boot: {plan['host']['boot_time'] or 'unknown'}   min age: {args.min_age_days} d   sizes: {'on disk' if not args.apparent else 'logical'}")
    print()
    print(
        text.md_table(
            ["volume", "label", "fs", "total", "free", "free %"],
            [
                [v.root, v.label or "-", v.filesystem or "-", text.human(v.total), text.human(v.free), f"{100 * v.free / v.total:.1f}%" if v.total else "-"]
                for v in volumes
            ],
        )
    )
    print()
    table, hidden = _table(items, args.min_size, args.rows)
    print(table)
    totals = plan["totals"]
    print()
    print("eligible totals: " + "   ".join(f"{tier} {text.human(totals[tier])}" for tier in catalogue.TIERS))
    if hidden:
        print(f"({hidden} smaller or lower-ranked items are in the plan file but not in this table; raise --rows to see them)")
    if plan["trees"]:
        print()
        print("largest folders (nested sizes overlap; drill down with --tree)")
        print(text.md_table(["size", "folder"], [[text.human(entry["bytes"]), entry["path"]] for entry in plan["trees"][:25]]))
    if plan["big_files"]:
        print()
        print("largest files")
        print(
            text.md_table(
                ["size", "modified", "file"], [[text.human(entry["bytes"]), entry.get("modified") or "-", entry["path"]] for entry in plan["big_files"][:25]]
            )
        )
    for warning in warnings:
        print(f"note: {warning}")
    if args.max_seconds > 0 and any(item["partial"] for item in items if item["kind"] == "rule"):
        print("note: a rule walk hit the time budget; its size is a lower bound")
    print("note: --max-seconds limits the folder walk; rule measurements always run to completion")
    blocked = [item["id"] for item in items if item.get("needs_elevation")]
    if blocked:
        print(f"note: {len(blocked)} item(s) need an elevated scan for real sizes: {', '.join(blocked)}")
    print(f"plan written to {out_file}")
    return 0


def cmd_tree(args: argparse.Namespace) -> int:
    """Top-down listing of one path."""
    deadline = time.monotonic() + args.max_seconds if args.max_seconds > 0 else None
    tree = sizes.walk_tree(
        args.tree,
        max_depth=args.depth,
        min_size=args.min_size,
        big_file_size=args.min_size,
        deadline=deadline,
        allocated=not args.apparent,
    )
    print(f"{args.tree}: {len(tree.dirs)} folders, {len(tree.big_files)} files >= {text.human(args.min_size)}{' (partial)' if tree.partial else ''}")
    print(
        text.md_table(
            ["size", "files", "depth", "folder"], [[text.human(item.bytes), str(item.files), str(item.depth), item.path] for item in tree.dirs[: args.limit]]
        )
    )
    if tree.big_files:
        print()
        print(
            text.md_table(
                ["size", "modified", "file"], [[text.human(item.bytes), text.iso(item.mtime) or "-", item.path] for item in tree.big_files[: args.limit]]
            )
        )
    if tree.denied:
        print(f"note: {tree.denied} folders unreadable")
    return 0


def cmd_big_files(args: argparse.Namespace) -> int:
    """Largest files under one path."""
    deadline = time.monotonic() + args.max_seconds if args.max_seconds > 0 else None
    tree = sizes.walk_tree(
        args.big_files,
        max_depth=0,
        min_size=1 << 62,
        big_file_size=args.min_size,
        deadline=deadline,
        allocated=not args.apparent,
    )
    print(
        text.md_table(["size", "modified", "file"], [[text.human(item.bytes), text.iso(item.mtime) or "-", item.path] for item in tree.big_files[: args.limit]])
    )
    if tree.partial:
        print("note: time budget reached, list is partial")
    return 0


def build_parser() -> argparse.ArgumentParser:
    """Command-line interface."""
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--drives", nargs="*", metavar="ROOT", help="volumes to scan, e.g. C: D: (default: all local fixed volumes)")
    parser.add_argument("--out", metavar="FILE", help="where to write the JSON plan (default: ~/.disk-cleanup/scan.json)")
    parser.add_argument("--min-age-days", type=int, default=7, metavar="N", help="only files untouched for N days count as eligible (default 7)")
    parser.add_argument("--min-size", type=text.parse_size, default=100 * 1000 * 1000, metavar="SIZE", help="hide smaller items in the table (default 100MB)")
    parser.add_argument("--max-seconds", type=int, default=DEFAULT_MAX_SECONDS, metavar="N", help="time budget for measuring (default 300, 0 = unlimited)")
    parser.add_argument("--no-tree", action="store_true", help="skip the largest-folder walk (rules only)")
    parser.add_argument("--no-everything", action="store_true", help="do not use the Everything index even when it is available")
    parser.add_argument("--apparent", action="store_true", help="report logical instead of on-disk sizes")
    parser.add_argument("--json", action="store_true", help="print the plan as JSON instead of tables")
    parser.add_argument("--rules", action="store_true", help="print the rule catalogue for this operating system and exit")
    parser.add_argument("--tree", metavar="PATH", help="only list the largest folders below PATH")
    parser.add_argument("--big-files", metavar="PATH", help="only list the largest files below PATH")
    parser.add_argument("--depth", type=int, default=2, metavar="N", help="folder depth for --tree (default 2)")
    parser.add_argument("--limit", type=int, default=50, metavar="N", help="rows for --tree and --big-files (default 50)")
    parser.add_argument("--rows", type=int, default=30, metavar="N", help="rows per tier in the item table (default 30)")
    return parser


def main(argv: list[str] | None = None) -> int:
    """Entry point."""
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    args = build_parser().parse_args(argv)
    if args.rules:
        _print_rules(sysinfo.os_name())
        return 0
    if args.tree:
        return cmd_tree(args)
    if args.big_files:
        return cmd_big_files(args)
    return cmd_scan(args)


if __name__ == "__main__":
    raise SystemExit(main())
