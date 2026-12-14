"""CLI arguments, options, and flags for Disk Cleaner Skill."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

from cyclopts import Parameter

APP_NAME_UPPERCASE = "DISK_CLEANER_SKILL"

Root = Annotated[
    Path | None,
    Parameter(
        name="--root",
        help="Repository root to inspect (defaults to the project containing this package)",
        env_var=f"{APP_NAME_UPPERCASE}_ROOT",
    ),
]

Strict = Annotated[
    bool,
    Parameter(
        name="--strict",
        help="Treat validation warnings as errors",
        env_var=f"{APP_NAME_UPPERCASE}_STRICT",
    ),
]

DestinationDir = Annotated[
    Path,
    Parameter(
        name="--destination",
        alias="-d",
        help="Directory that receives the archives",
        env_var=f"{APP_NAME_UPPERCASE}_DESTINATION",
    ),
]
