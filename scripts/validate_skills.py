#!/usr/bin/env python3
"""Validate every skill in this repository: frontmatter, structure, links."""

from __future__ import annotations

import argparse
from pathlib import Path

from disk_cleaner_skill.skills import ERROR, format_issues, repository_root, validate_repository


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=None, help="repository root (default: this repository)")
    parser.add_argument("--strict", action="store_true", help="treat warnings as errors")
    args = parser.parse_args(argv)

    issues = validate_repository(args.root)
    if issues:
        print(format_issues(issues, args.root or repository_root()))

    errors = sum(1 for issue in issues if issue.level == ERROR)
    failed = errors > 0 or (args.strict and bool(issues))
    if failed:
        print(f"skills-validate: {errors} error(s), {len(issues) - errors} warning(s)")
        return 1

    print(f"skills-validate: ok ({len(issues)} warning(s))")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
