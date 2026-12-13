"""Validate every authored skill directory in this repository.

The example skill and any hand-authored skills under ``skills/`` are checked
with the same engine CI and ``mise run skills-validate`` use, so regressions in
the reference skill are caught without dedicated tests.
"""

from __future__ import annotations

from disk_cleaner_skill.skills import discover_skills, format_issues, validate_repository


def test_repository_validates_cleanly() -> None:
    """Every skill directory validates without errors."""
    issues = validate_repository()
    errors = [issue for issue in issues if issue.level == "error"]
    assert not errors, format_issues(errors)


def test_example_skill_is_present() -> None:
    """The example skill ships as the authoring reference."""
    names = [skill.name for skill in discover_skills()]
    assert "example" in names, names


def test_skills_carry_no_version_metadata() -> None:
    """Frontmatter stays minimal: no version fields, per template decision."""
    for skill in discover_skills():
        assert "version" not in skill.frontmatter, skill.name
