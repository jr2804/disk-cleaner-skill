#!/usr/bin/env python3
"""Remove build artifacts, coverage output and caches from this repository.

Cross-platform replacement for ``rm -rf build dist ...`` in the ``mise clean``
task. Only generated paths are touched, and nothing outside the repository.
"""

from __future__ import annotations

import argparse
import shutil
from pathlib import Path

from disk_cleaner_skill.skills import repository_root

DIRECTORIES = ("build", "dist", "htmlcov", ".pytest_cache", ".ruff_cache", ".rumdl_cache", "docs/_build")
FILES = (".coverage", "coverage.xml")
PATTERNS = ("*.egg-info",)


def remove(root: Path) -> list[Path]:
    """Delete the generated paths below ``root`` and return what was removed."""
    removed: list[Path] = []
    targets = [root / name for name in DIRECTORIES] + [root / name for name in FILES]
    for pattern in PATTERNS:
        targets.extend(root.glob(pattern))
    for target in targets:
        if target.is_dir():
            shutil.rmtree(target, ignore_errors=True)
            removed.append(target)
        elif target.exists():
            target.unlink(missing_ok=True)
            removed.append(target)
    return removed


def main(argv: list[str] | None = None) -> int:
    """Entry point."""
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--root", type=Path, default=None, help="repository root (default: this repository)")
    args = parser.parse_args(argv)

    root = args.root or repository_root()
    removed = remove(root)
    for path in removed:
        print(f"removed {path.relative_to(root).as_posix()}")
    print(f"clean: {len(removed)} path(s) removed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
