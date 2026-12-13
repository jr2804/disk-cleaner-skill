#!/usr/bin/env python3
"""Example portable script for the example skill.

Skills are copied out of this repository into an agent's skill directory, so
this file must stay self-contained: PEP 723 inline metadata, standard library
only, and no imports of the repository package.
"""

# /// script
# requires-python = ">=3.13"
# dependencies = []
# ///

from __future__ import annotations

import argparse


def main() -> int:
    """Parse arguments and greet the requested name."""
    parser = argparse.ArgumentParser(description="Example portable skill script.")
    parser.add_argument("--name", default="world", help="Who to greet.")
    args = parser.parse_args()
    print(f"Hello, {args.name}!")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
