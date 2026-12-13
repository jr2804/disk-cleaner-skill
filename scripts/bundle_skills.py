#!/usr/bin/env python3
"""Bundle every skill into a zip archive that can be installed by an agent."""

from __future__ import annotations

import argparse
from pathlib import Path

from disk_cleaner_skill.bundling import bundle_all


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--destination", "-d", type=Path, default=Path("dist"), help="output directory")
    parser.add_argument("--root", type=Path, default=None, help="repository root (default: this repository)")
    args = parser.parse_args(argv)

    bundles = bundle_all(args.destination, args.root)
    if not bundles:
        print("bundle-skills: no skills found under skills/")
        return 1

    for bundle in bundles:
        print(f"{bundle.path}  ({bundle.entries} files: {', '.join(bundle.skills)})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
