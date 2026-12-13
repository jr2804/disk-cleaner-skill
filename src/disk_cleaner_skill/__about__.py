"""Version information for Disk Cleaner Skill."""

from __future__ import annotations

from importlib.metadata import PackageNotFoundError, version

__title__ = "disk_cleaner_skill"
__description__ = "A safety-first agent skill that reclaims disk space: scan, sort by risk, delete only what is approved."
__author__ = "Jan.Reimes"
__email__ = "github@jan-reimes.de"
__license__ = "MIT"
__copyright__ = "Copyright 2026, Jan.Reimes"

try:
    __version__ = version("disk-cleaner-skill")
except PackageNotFoundError:  # pragma: no cover - installed packages always have metadata
    __version__ = "0.0.0"  # Fallback for development mode
