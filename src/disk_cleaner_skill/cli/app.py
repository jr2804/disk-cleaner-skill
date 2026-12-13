"""Cyclopts CLI app for Disk Cleaner Skill."""

from __future__ import annotations

from importlib.metadata import PackageNotFoundError, version

from cyclopts import App

from disk_cleaner_skill.cli import commands


def _get_version() -> str:
    """Return the installed package version (fallback for source checkouts)."""
    try:
        return version("disk-cleaner-skill")
    except PackageNotFoundError:
        return "0.0.0"


def _version_banner() -> str:
    """Return ``disk-cleaner-skill <version>`` for ``--version``."""
    return f"disk-cleaner-skill {_get_version()}"


app = App(
    name="disk-cleaner-skill",
    help="A generic agent skill to keep disk clean of garbage, temp file, obsolete cache data, etc. on Windows ",
    version=_version_banner,
    version_flags=["--version", "-v"],
)

# Register commands. Commands are plain functions in commands.py — no
# @app.command decorators there, no import of `app`: this avoids the
# circular import (commands.py <-> app.py) and keeps pyreorder from
# re-sorting this file into a broken state. Add your own commands with
# `app.command(commands.your_command)`.
app.command(commands.list_skills, name="list-skills")
app.command(commands.validate_skills, name="validate-skills")
app.command(commands.bundle_skills, name="bundle-skills")

# Enable `disk-cleaner-skill --install-completion`.
app.register_install_completion_command()


def main() -> None:
    """Entry point for the CLI application."""
    app()
