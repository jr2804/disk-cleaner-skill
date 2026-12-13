"""Tests for disk_cleaner_skill.skillsets."""

from __future__ import annotations

from pathlib import Path

import pytest

from disk_cleaner_skill.skills import ERROR, WARNING
from disk_cleaner_skill.skillsets import (
    SKILLSETS_FILENAME,
    is_remote_source,
    skillsets_path,
    validate_skillsets,
)


def test_repository_skillsets_validate_cleanly() -> None:
    issues = validate_skillsets()
    errors = [issue for issue in issues if issue.level == ERROR]
    assert not errors, [issue.message for issue in errors]


def test_skillsets_path_defaults_to_the_repository_root(tmp_path: Path) -> None:
    assert skillsets_path().name == SKILLSETS_FILENAME
    assert skillsets_path(tmp_path) == tmp_path / SKILLSETS_FILENAME


def test_missing_file_is_an_error(tmp_path: Path) -> None:
    issues = validate_skillsets(tmp_path)
    assert [issue.level for issue in issues] == [ERROR]
    assert "no skillsets.toml" in issues[0].message


def test_invalid_toml_is_an_error(tmp_path: Path) -> None:
    write_skillsets(tmp_path, "[skillsets\n")
    assert "invalid TOML" in messages(tmp_path)


def test_unknown_top_level_key_is_an_error(tmp_path: Path) -> None:
    write_skillsets(tmp_path, '[skillsets.all]\nsources = ["./skills"]\n\n[other]\nx = 1\n')
    assert "unknown top-level key(s): other" in messages(tmp_path)


def test_skillsets_must_be_a_table(tmp_path: Path) -> None:
    write_skillsets(tmp_path, "skillsets = 1\n")
    assert "'skillsets' must be a table" in messages(tmp_path)


def test_empty_table_is_an_error(tmp_path: Path) -> None:
    write_skillsets(tmp_path, "[skillsets]\n")
    assert "no [skillsets.<name>] table declared" in messages(tmp_path)


def test_skillset_must_be_a_table(tmp_path: Path) -> None:
    write_skillsets(tmp_path, "[skillsets]\nall = 1\n")
    assert "skillset 'all' must be a table" in messages(tmp_path)


def test_unknown_skillset_key_is_an_error(tmp_path: Path) -> None:
    write_skillsets(tmp_path, '[skillsets.all]\nsources = ["./skills"]\ngroups = ["x"]\n')
    assert "unknown key(s): groups" in messages(tmp_path)


def test_skillset_needs_sources_or_include(tmp_path: Path) -> None:
    write_skillsets(tmp_path, '[skillsets.all]\ntitle = "All"\n')
    assert "needs 'sources', 'include', or both" in messages(tmp_path)


@pytest.mark.parametrize("value", ["[]", '"./skills"'])
def test_sources_must_be_a_non_empty_list(tmp_path: Path, value: str) -> None:
    write_skillsets(tmp_path, f"[skillsets.all]\nsources = {value}\n")
    assert "'sources' must be a non-empty list" in messages(tmp_path)


@pytest.mark.parametrize("value", ["[]", '"all"'])
def test_include_must_be_a_non_empty_list(tmp_path: Path, value: str) -> None:
    write_skillsets(tmp_path, f"[skillsets.all]\ninclude = {value}\n")
    assert "'include' must be a non-empty list" in messages(tmp_path)


def test_include_entries_must_be_names(tmp_path: Path) -> None:
    write_skillsets(tmp_path, "[skillsets.all]\ninclude = [1]\n")
    assert "every 'include' entry must be a skillset name" in messages(tmp_path)


def test_include_twice_is_an_error(tmp_path: Path) -> None:
    write_skillsets(
        tmp_path,
        '[skillsets.base]\nsources = ["./skills"]\n\n[skillsets.all]\ninclude = ["base", "base"]\n',
    )
    assert "includes 'base' twice" in messages(tmp_path)


def test_include_of_an_unknown_skillset_is_an_error(tmp_path: Path) -> None:
    write_skillsets(tmp_path, '[skillsets.all]\ninclude = ["missing"]\n')
    assert "includes unknown skillset 'missing'" in messages(tmp_path)


def test_title_and_description_must_be_non_empty_strings(tmp_path: Path) -> None:
    write_skillsets(tmp_path, '[skillsets.all]\nsources = ["./skills"]\ntitle = ""\ndescription = 1\n')
    text = messages(tmp_path)
    assert "'title' must be a non-empty string" in text
    assert "'description' must be a non-empty string" in text


def test_remote_sources_are_accepted(tmp_path: Path) -> None:
    write_skillsets(
        tmp_path,
        "[skillsets.all]\n"
        'sources = ["acme/skill-library", "acme/skill-library/skills/shared@v1.2.0", '
        '"https://github.com/acme/lib.git", "git@github.com:acme/lib.git"]\n'
        "\n[skillsets.pinned]\n"
        'sources = [{ path = "acme/skill-library", ref = "v1", optional = true }]\n',
    )
    assert validate_skillsets(tmp_path) == []


def test_local_source_cannot_pin_a_ref(tmp_path: Path) -> None:
    write_skillsets(tmp_path, '[skillsets.all]\nsources = [{ path = "./skills", ref = "v1" }]\n')
    assert "is a local path and cannot pin a ref" in messages(tmp_path)


def test_source_table_rejects_unknown_keys(tmp_path: Path) -> None:
    write_skillsets(tmp_path, '[skillsets.all]\nsources = [{ path = "./skills", depth = 2 }]\n')
    assert "unknown source key(s): depth" in messages(tmp_path)


def test_source_table_requires_a_path(tmp_path: Path) -> None:
    write_skillsets(tmp_path, '[skillsets.all]\nsources = [{ ref = "v1" }]\n')
    assert "a source table needs a non-empty 'path'" in messages(tmp_path)


def test_source_table_ref_must_be_a_string(tmp_path: Path) -> None:
    write_skillsets(tmp_path, '[skillsets.all]\nsources = [{ path = "acme/lib", ref = 1 }]\n')
    assert "'ref' must be a string" in messages(tmp_path)


def test_source_table_optional_must_be_a_bool(tmp_path: Path) -> None:
    write_skillsets(tmp_path, '[skillsets.all]\nsources = [{ path = "./skills", optional = "yes" }]\n')
    assert "'optional' must be true or false" in messages(tmp_path)


def test_source_must_be_a_string_or_a_table(tmp_path: Path) -> None:
    write_skillsets(tmp_path, "[skillsets.all]\nsources = [1]\n")
    assert "a source must be a string or a table" in messages(tmp_path)


def test_source_outside_the_repository_is_refused(tmp_path: Path) -> None:
    write_skillsets(tmp_path, '[skillsets.all]\nsources = ["../../elsewhere"]\n')
    assert "is outside the repository" in messages(tmp_path)


def test_missing_source_is_an_error(tmp_path: Path) -> None:
    write_skillsets(tmp_path, '[skillsets.all]\nsources = ["./absent"]\n')
    assert "source './absent' does not exist" in messages(tmp_path)


def test_missing_optional_source_is_accepted(tmp_path: Path) -> None:
    write_skillsets(tmp_path, '[skillsets.all]\nsources = [{ path = "./absent", optional = true }]\n')
    assert validate_skillsets(tmp_path) == []


def test_source_without_skills_warns(tmp_path: Path) -> None:
    (tmp_path / "skills").mkdir()
    write_skillsets(tmp_path, '[skillsets.all]\nsources = ["./skills"]\n')
    issues = validate_skillsets(tmp_path)
    assert [issue.level for issue in issues] == [WARNING]
    assert "holds no SKILL.md" in issues[0].message


def test_source_that_is_a_file_is_accepted(tmp_path: Path) -> None:
    (tmp_path / "notes.md").write_text("x", encoding="utf-8")
    write_skillsets(tmp_path, '[skillsets.all]\nsources = ["./notes.md"]\n')
    assert validate_skillsets(tmp_path) == []


def test_absolute_source_inside_the_repository_is_accepted(tmp_path: Path) -> None:
    write_skill(tmp_path, "example")
    source = (tmp_path / "skills").as_posix()
    write_skillsets(tmp_path, f'[skillsets.all]\nsources = ["{source}"]\n')
    assert validate_skillsets(tmp_path) == []


def test_category_source_resolves_to_nested_skills(tmp_path: Path) -> None:
    write_skill(tmp_path, "writing", "essay")
    write_skillsets(tmp_path, '[skillsets.writing]\nsources = ["./skills/writing"]\n')
    assert validate_skillsets(tmp_path) == []


def test_include_cycle_is_reported(tmp_path: Path) -> None:
    write_skillsets(tmp_path, '[skillsets.a]\ninclude = ["b"]\n\n[skillsets.b]\ninclude = ["a"]\n')
    assert "skillsets form a cycle: a -> b -> a" in messages(tmp_path)


def test_diamond_include_is_accepted(tmp_path: Path) -> None:
    write_skill(tmp_path, "example")
    write_skillsets(
        tmp_path,
        '[skillsets.base]\nsources = ["./skills"]\n'
        '\n[skillsets.left]\ninclude = ["base"]\n'
        '\n[skillsets.right]\ninclude = ["base"]\n'
        '\n[skillsets.top]\ninclude = ["left", "right"]\n',
    )
    assert validate_skillsets(tmp_path) == []


@pytest.mark.parametrize(
    ("locator", "expected"),
    [
        ("acme/lib", True),
        ("acme/lib/skills/shared@v1", True),
        ("https://github.com/acme/lib", True),
        ("git@github.com:acme/lib.git", True),
        ("./skills", False),
        ("../skills", False),
        ("/abs/skills", False),
    ],
)
def test_is_remote_source(locator: str, expected: bool) -> None:
    assert is_remote_source(locator) is expected


def test_overlapping_closure_is_reported(tmp_path: Path) -> None:
    write_skill(tmp_path, "writing", "essay")
    write_skillsets(
        tmp_path,
        '[skillsets.all]\nsources = ["./skills"]\n'
        '\n[skillsets.writing]\nsources = ["./skills/writing"]\n'
        '\n[skillsets.everything]\ninclude = ["all", "writing"]\n',
    )
    text = messages(tmp_path)
    assert "skillset 'everything' would serve skill 'essay' twice" in text
    assert "skillset 'all' would serve skill 'essay' twice" not in text


def test_disjoint_categories_compose(tmp_path: Path) -> None:
    write_skill(tmp_path, "writing", "essay")
    write_skill(tmp_path, "coding", "refactor")
    write_skillsets(
        tmp_path,
        '[skillsets.writing]\nsources = ["./skills/writing"]\n'
        '\n[skillsets.coding]\nsources = ["./skills/coding"]\n'
        '\n[skillsets.everything]\ninclude = ["writing", "coding"]\n',
    )
    assert validate_skillsets(tmp_path) == []


def test_closure_ignores_remote_and_missing_sources(tmp_path: Path) -> None:
    write_skill(tmp_path, "example")
    write_skillsets(
        tmp_path,
        '[skillsets.all]\nsources = ["./skills"]\n'
        '\n[skillsets.extra]\nsources = ["acme/lib", 1, { path = "./absent" }]\n'
        '\n[skillsets.both]\ninclude = ["all", "extra"]\n',
    )
    text = messages(tmp_path)
    assert "would serve" not in text
    assert "a source must be a string or a table" in text


def test_advertisement_is_accepted(tmp_path: Path) -> None:
    write_skill(tmp_path, "example")
    write_skillsets(tmp_path, '[skillsets.all]\nsources = ["./skills"]\n')
    write_pyproject(tmp_path, '[tool.skillsets]\nconfigs = ["skillsets.toml"]\n')
    assert validate_skillsets(tmp_path) == []


def test_advertisement_without_a_pyproject_is_ignored(tmp_path: Path) -> None:
    write_skill(tmp_path, "example")
    write_skillsets(tmp_path, '[skillsets.all]\nsources = ["./skills"]\n')
    assert validate_skillsets(tmp_path) == []


def test_advertisement_without_a_table_is_ignored(tmp_path: Path) -> None:
    write_skill(tmp_path, "example")
    write_skillsets(tmp_path, '[skillsets.all]\nsources = ["./skills"]\n')
    write_pyproject(tmp_path, "[tool.other]\nx = 1\n\n[tool]\n")
    assert validate_skillsets(tmp_path) == []


def test_advertisement_without_configs_is_ignored(tmp_path: Path) -> None:
    write_skill(tmp_path, "example")
    write_skillsets(tmp_path, '[skillsets.all]\nsources = ["./skills"]\n')
    write_pyproject(tmp_path, "[tool.skillsets]\n")
    assert validate_skillsets(tmp_path) == []


def write_skill(root: Path, *parts: str) -> Path:
    """Create a skill directory below skills/ and return it."""
    directory = root.joinpath("skills", *parts)
    directory.mkdir(parents=True, exist_ok=True)
    name = parts[-1]
    (directory / "SKILL.md").write_text(
        f"---\nname: {name}\ndescription: Example. Use when testing.\n---\n\n## H\n\nbody\n",
        encoding="utf-8",
    )
    return directory


def test_advertisement_with_invalid_pyproject_is_an_error(tmp_path: Path) -> None:
    write_skillsets(tmp_path, '[skillsets.all]\nsources = ["./skills"]\n')
    write_pyproject(tmp_path, "[tool\n")
    assert "invalid TOML" in messages(tmp_path)


def test_advertisement_configs_must_be_a_list_of_paths(tmp_path: Path) -> None:
    write_skillsets(tmp_path, '[skillsets.all]\nsources = ["./skills"]\n')
    write_pyproject(tmp_path, "[tool.skillsets]\nconfigs = 1\n")
    assert "needs a list of paths in 'configs'" in messages(tmp_path)


def test_advertisement_names_a_missing_file(tmp_path: Path) -> None:
    write_skillsets(tmp_path, '[skillsets.all]\nsources = ["./skills"]\n')
    write_pyproject(tmp_path, '[tool.skillsets]\nconfigs = ["skillsets/absent.toml"]\n')
    assert "names a missing file: skillsets/absent.toml" in messages(tmp_path)


def test_advertisement_may_not_leave_the_repository(tmp_path: Path) -> None:
    write_skillsets(tmp_path, '[skillsets.all]\nsources = ["./skills"]\n')
    write_pyproject(tmp_path, '[tool.skillsets]\nconfigs = ["../elsewhere.toml"]\n')
    assert "names ../elsewhere.toml outside the repository" in messages(tmp_path)


def write_skillsets(root: Path, text: str) -> Path:
    """Write a skillsets.toml and return its path."""
    path = root / SKILLSETS_FILENAME
    path.write_text(text, encoding="utf-8")
    return path


def messages(root: Path) -> str:
    """Join every finding for a repository."""
    return " | ".join(issue.message for issue in validate_skillsets(root))


def write_pyproject(root: Path, text: str) -> Path:
    """Write a pyproject.toml and return its path."""
    path = root / "pyproject.toml"
    path.write_text(text, encoding="utf-8")
    return path
