"""CLI command implementations for Disk Cleaner Skill.

Commands are plain functions (no ``@app.command`` decorators, no import of
``app``) — ``app.py`` registers them. Add your own commands next to them.
"""

from __future__ import annotations

from pathlib import Path

from disk_cleaner_skill.bundling import bundle_all
from disk_cleaner_skill.cli import args
from disk_cleaner_skill.skills import ERROR, discover_skills, format_issues, repository_root, validate_repository


def list_skills(*, root: args.Root = None) -> None:
    """List the skills published by this repository."""
    skills = discover_skills(root)
    if not skills:
        print("No skills found under skills/.")
        return
    for skill in skills:
        description = skill.description.splitlines()[0] if skill.description else ""
        print(f"{skill.name}\t{description}")


def validate_skills(*, root: args.Root = None, strict: args.Strict = False) -> None:
    """Validate SKILL.md frontmatter, body structure and local links."""
    issues = validate_repository(root)
    base = root or repository_root()
    if issues:
        print(format_issues(issues, base))

    failed = any(issue.level == ERROR for issue in issues) or (strict and bool(issues))
    if failed:
        raise SystemExit(1)
    print("All skills are valid.")


def bundle_skills(*, destination_dir: args.DestinationDir = Path("dist"), root: args.Root = None) -> None:
    """Bundle every skill into distributable zip archives."""
    bundles = bundle_all(Path(destination_dir), root)
    if not bundles:
        print("No skills found under skills/; nothing to bundle.")
        raise SystemExit(1)
    for bundle in bundles:
        print(f"{bundle.path} ({bundle.entries} files: {', '.join(bundle.skills)})")
