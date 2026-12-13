"""Shared helpers for the disk-cleanup scripts.

The package is intentionally dependency-free (standard library only) so every
script in `scripts/` runs with `uv run` on a fresh machine. It never imports
the repository package: a skill directory is copied into an agent's home.
"""
