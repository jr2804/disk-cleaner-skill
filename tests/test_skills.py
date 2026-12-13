"""Tests for disk_cleaner_skill.skills."""

from __future__ import annotations

from pathlib import Path

import pytest

from disk_cleaner_skill import skills as skills_module
from disk_cleaner_skill.skills import (
    DESCRIPTION_MAX_LENGTH,
    ERROR,
    MAX_SKILL_DEPTH,
    NAME_MAX_LENGTH,
    WARNING,
    Skill,
    SkillError,
    discover_skills,
    format_issues,
    load_skill,
    local_link_targets,
    repository_root,
    scan_skill_tree,
    skills_dir,
    split_frontmatter,
    validate_repository,
    validate_skill,
)

VALID_BODY = """# Example

## When to use this skill

Use it when you need an example.

## Instructions

1. Do the thing.
"""


def write_skill(root: Path, name: str = "example", frontmatter: str | None = None, body: str = VALID_BODY) -> Path:
    """Create a skill directory with a SKILL.md and return it."""
    directory = root / "skills" / name
    directory.mkdir(parents=True, exist_ok=True)
    header = frontmatter if frontmatter is not None else f"name: {name}\ndescription: Example skill. Use when you need an example."
    (directory / "SKILL.md").write_text(f"---\n{header}\n---\n\n{body}", encoding="utf-8")
    return directory


def write_nested_skill(root: Path, category: str, name: str) -> Path:
    """Create a skill inside a category directory and return it."""
    directory = root / "skills" / category / name
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "SKILL.md").write_text(
        f"---\nname: {name}\ndescription: Nested skill. Use when testing.\n---\n\n{VALID_BODY}",
        encoding="utf-8",
    )
    return directory


def messages(skill: Skill) -> str:
    """Join the rendered messages of all issues for a skill."""
    return " | ".join(issue.message for issue in validate_skill(skill))


def test_repository_root_is_project_root() -> None:
    root = repository_root()
    assert (root / "pyproject.toml").is_file()
    assert skills_dir(root) == root / "skills"


def test_repository_root_walks_up_to_pyproject(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (tmp_path / "pyproject.toml").write_text("", encoding="utf-8")
    nested = tmp_path / "src" / "package"
    nested.mkdir(parents=True)
    monkeypatch.setattr(skills_module, "__file__", str(nested / "skills.py"))
    assert repository_root() == tmp_path


def test_repository_root_falls_back_without_pyproject(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    package = tmp_path / "installed" / "package"
    package.mkdir(parents=True)
    monkeypatch.setattr(skills_module, "__file__", str(package / "skills.py"))
    assert repository_root() == package


def test_repository_root_accepts_explicit_root(tmp_path: Path) -> None:
    assert repository_root(tmp_path) == tmp_path
    assert skills_dir(tmp_path) == tmp_path / "skills"


def test_split_frontmatter_returns_mapping_and_body() -> None:
    frontmatter, body = split_frontmatter("---\nname: x\n---\n\nBody\n", "memory")
    assert frontmatter == {"name": "x"}
    assert body.strip() == "Body"


def test_split_frontmatter_requires_opening_delimiter() -> None:
    with pytest.raises(SkillError, match="missing YAML frontmatter"):
        split_frontmatter("name: x\n", "memory")


def test_split_frontmatter_requires_closing_delimiter() -> None:
    with pytest.raises(SkillError, match="unterminated YAML frontmatter"):
        split_frontmatter("---\nname: x\n", "memory")


def test_split_frontmatter_rejects_invalid_yaml() -> None:
    with pytest.raises(SkillError, match="invalid YAML frontmatter"):
        split_frontmatter("---\nname: [\n---\n", "memory")


def test_split_frontmatter_rejects_non_mapping() -> None:
    with pytest.raises(SkillError, match="must be a mapping"):
        split_frontmatter("---\n- a\n---\n", "memory")


def test_load_skill_requires_skill_md(tmp_path: Path) -> None:
    (tmp_path / "skills" / "empty").mkdir(parents=True)
    with pytest.raises(SkillError, match="missing SKILL.md"):
        load_skill(tmp_path / "skills" / "empty")


def test_load_skill_reads_attributes(tmp_path: Path) -> None:
    directory = write_skill(tmp_path)
    skill = load_skill(directory)
    assert skill.path == directory / "SKILL.md"
    assert skill.name == "example"
    assert skill.description.startswith("Example skill")
    assert "Do the thing" in skill.body


def test_discover_skills_skips_missing_directory(tmp_path: Path) -> None:
    assert discover_skills(tmp_path) == []


def test_discover_skills_ignores_files_and_hidden_dirs(tmp_path: Path) -> None:
    root = tmp_path / "skills"
    root.mkdir()
    (root / "notes.md").write_text("not a skill", encoding="utf-8")
    (root / ".curated").mkdir()
    write_skill(tmp_path, "beta")
    write_skill(tmp_path, "alpha")
    assert [skill.name for skill in discover_skills(tmp_path)] == ["alpha", "beta"]


def test_validate_skill_accepts_a_good_skill(tmp_path: Path) -> None:
    skill = load_skill(write_skill(tmp_path))
    assert validate_skill(skill) == []


def test_validate_skill_reports_missing_required_keys(tmp_path: Path) -> None:
    skill = load_skill(write_skill(tmp_path, frontmatter="name: example"))
    assert "missing 'description'" in messages(skill)
    assert "missing 'name'" not in messages(skill)


def test_validate_skill_requires_string_name(tmp_path: Path) -> None:
    skill = load_skill(write_skill(tmp_path, frontmatter="name: 12\ndescription: Use when testing."))
    assert "missing 'name'" in messages(skill)


def test_validate_skill_requires_string_description(tmp_path: Path) -> None:
    skill = load_skill(write_skill(tmp_path, frontmatter="name: example\ndescription: 12"))
    assert "missing 'description'" in messages(skill)


def test_validate_skill_rejects_directory_mismatch(tmp_path: Path) -> None:
    skill = load_skill(write_skill(tmp_path, "example", "name: other\ndescription: Example. Use when testing."))
    assert "must match its directory name 'example'" in messages(skill)


def test_validate_skill_rejects_bad_names(tmp_path: Path) -> None:
    directory = write_skill(tmp_path, "Example_Skill", "name: Example_Skill\ndescription: Example. Use when testing.")
    assert "lowercase letters, digits and single dashes" in messages(load_skill(directory))


def test_validate_skill_rejects_long_names(tmp_path: Path) -> None:
    name = "a" * (NAME_MAX_LENGTH + 1)
    directory = write_skill(tmp_path, name, f"name: {name}\ndescription: Example. Use when testing.")
    assert "at most" in messages(load_skill(directory))


def test_validate_skill_rejects_long_descriptions(tmp_path: Path) -> None:
    description = "x" * (DESCRIPTION_MAX_LENGTH + 1)
    directory = write_skill(tmp_path, "long", f"name: long\ndescription: {description}")
    assert "at most" in messages(load_skill(directory))


def test_validate_skill_warns_about_unclear_descriptions(tmp_path: Path) -> None:
    skill = load_skill(write_skill(tmp_path, frontmatter="name: example\ndescription: Does example things."))
    issues = validate_skill(skill)
    assert [issue.level for issue in issues] == [WARNING]
    assert "say when to use the skill" in issues[0].message


def test_validate_skill_reports_unknown_keys(tmp_path: Path) -> None:
    skill = load_skill(
        write_skill(tmp_path, frontmatter="name: example\ndescription: Example. Use when testing.\nversion: 1.0"),
    )
    assert "unknown frontmatter key" in messages(skill)


def test_validate_skill_requires_string_allowed_tools(tmp_path: Path) -> None:
    header = "name: example\ndescription: Example. Use when testing.\nallowed-tools: [Read]"
    assert "space-separated string" in messages(load_skill(write_skill(tmp_path, frontmatter=header)))


def test_validate_skill_accepts_string_allowed_tools(tmp_path: Path) -> None:
    header = "name: example\ndescription: Example. Use when testing.\nallowed-tools: Read Bash"
    assert validate_skill(load_skill(write_skill(tmp_path, frontmatter=header))) == []


def test_validate_skill_accepts_string_metadata(tmp_path: Path) -> None:
    header = "name: example\ndescription: Example. Use when testing.\nmetadata:\n  version: '1.0'\n  author: someone"
    assert validate_skill(load_skill(write_skill(tmp_path, frontmatter=header))) == []


def test_validate_skill_requires_mapping_metadata(tmp_path: Path) -> None:
    header = "name: example\ndescription: Example. Use when testing.\nmetadata: 1.0"
    assert "'metadata' must be a mapping" in messages(load_skill(write_skill(tmp_path, frontmatter=header)))


def test_validate_skill_requires_string_metadata_values(tmp_path: Path) -> None:
    header = "name: example\ndescription: Example. Use when testing.\nmetadata:\n  version: 1.0"
    assert "'metadata' must be a mapping" in messages(load_skill(write_skill(tmp_path, frontmatter=header)))


def test_validate_skill_reports_empty_body(tmp_path: Path) -> None:
    skill = load_skill(write_skill(tmp_path, body=""))
    assert "body is empty" in messages(skill)


def test_validate_skill_warns_about_long_bodies(tmp_path: Path) -> None:
    skill = load_skill(write_skill(tmp_path, body="\n".join(f"line {index}" for index in range(501))))
    assert "under 500 lines" in messages(skill)


def test_validate_skill_warns_without_headings(tmp_path: Path) -> None:
    skill = load_skill(write_skill(tmp_path, body="Just prose.\n"))
    assert "no '##' headings" in messages(skill)


def test_validate_skill_reports_missing_local_links(tmp_path: Path) -> None:
    skill = load_skill(write_skill(tmp_path, body="See [the reference](references/none.md).\n"))
    assert "linked file not found" in messages(skill)


def test_validate_skill_reports_missing_anchor_links(tmp_path: Path) -> None:
    skill = load_skill(write_skill(tmp_path, body="See [setup](#setup).\n"))
    assert "missing anchor" in messages(skill)


def test_validate_skill_accepts_existing_anchor_links(tmp_path: Path) -> None:
    body = "## Setup\n\nSee [setup](#setup).\n"
    assert validate_skill(load_skill(write_skill(tmp_path, body=body))) == []


def test_validate_skill_rejects_absolute_links(tmp_path: Path) -> None:
    skill = load_skill(write_skill(tmp_path, body="See [config](/etc/hosts).\n"))
    assert "must be relative to the skill directory" in messages(skill)


def test_validate_skill_ignores_links_that_are_local_file_anchors(tmp_path: Path) -> None:
    (tmp_path / "skills" / "example" / "references").mkdir(parents=True)
    (tmp_path / "skills" / "example" / "references" / "ref.md").write_text("# Ref\n", encoding="utf-8")
    body = "## References\n\nSee [ref](references/ref.md), [ref again](references/ref.md#Ref) and [web](https://example.com).\n"
    assert len(local_link_targets(body)) == 2
    assert validate_skill(load_skill(write_skill(tmp_path, body=body))) == []


def test_validate_skill_warns_about_scripts_without_inline_metadata(tmp_path: Path) -> None:
    directory = write_skill(tmp_path)
    (directory / "scripts").mkdir()
    (directory / "scripts" / "run.py").write_text("print('hi')\n", encoding="utf-8")
    assert "no PEP 723 inline metadata" in messages(load_skill(directory))


def test_validate_skill_warns_about_scripts_without_main_guard(tmp_path: Path) -> None:
    directory = write_skill(tmp_path)
    (directory / "scripts").mkdir()
    (directory / "scripts" / "run.py").write_text("# /// script\n# requires-python = '>=3.13'\n# ///\nprint('hi')\n", encoding="utf-8")
    assert "no 'if __name__' entry point" in messages(load_skill(directory))


def test_validate_skill_accepts_portable_scripts(tmp_path: Path) -> None:
    directory = write_skill(tmp_path)
    (directory / "scripts").mkdir()
    source = "# /// script\n# requires-python = '>=3.13'\n# ///\n\nif __name__ == '__main__':\n    pass\n"
    (directory / "scripts" / "run.py").write_text(source, encoding="utf-8")
    assert validate_skill(load_skill(directory)) == []


def test_validate_skill_ignores_unrelated_script_files(tmp_path: Path) -> None:
    directory = write_skill(tmp_path)
    (directory / "scripts").mkdir()
    (directory / "scripts" / "notes.txt").write_text("text\n", encoding="utf-8")
    assert validate_skill(load_skill(directory)) == []


def test_validate_repository_without_skills_directory(tmp_path: Path) -> None:
    issues = validate_repository(tmp_path)
    assert [issue.message for issue in issues] == ["no skills found (add skills/<name>/SKILL.md)"]
    assert issues[0].level == ERROR


def test_validate_repository_with_empty_skills_directory(tmp_path: Path) -> None:
    (tmp_path / "skills").mkdir()
    assert "no skills found" in format_issues(validate_repository(tmp_path), tmp_path)


def test_validate_repository_skips_entries_that_are_not_skills(tmp_path: Path) -> None:
    directory = tmp_path / "skills"
    (directory / ".curated").mkdir(parents=True)
    (directory / "notes.md").write_text("not a skill", encoding="utf-8")
    issues = validate_repository(tmp_path)
    assert [issue.message for issue in issues] == ["no skills found (add skills/<name>/SKILL.md)"]


def test_validate_repository_reports_broken_skill(tmp_path: Path) -> None:
    (tmp_path / "skills" / "broken").mkdir(parents=True)
    (tmp_path / "skills" / "broken" / "SKILL.md").write_text("no frontmatter\n", encoding="utf-8")
    issues = validate_repository(tmp_path)
    assert len(issues) == 1
    assert "missing YAML frontmatter" in issues[0].message


def test_validate_repository_collects_issues_from_every_skill(tmp_path: Path) -> None:
    write_skill(tmp_path, "good")
    write_skill(tmp_path, "bad", frontmatter="name: bad")
    issues = validate_repository(tmp_path)
    assert {issue.path.name for issue in issues} == {"SKILL.md"}
    assert any(issue.level == ERROR for issue in issues)


def test_format_issues_marks_levels_and_relative_paths(tmp_path: Path) -> None:
    write_skill(tmp_path, "bad", frontmatter="name: bad")
    text = format_issues(validate_repository(tmp_path), tmp_path)
    assert text.startswith("error")
    assert "skills/bad/SKILL.md" in text


def test_format_issues_rejects_paths_outside_root(tmp_path: Path) -> None:
    skill = load_skill(write_skill(tmp_path, frontmatter="name: bad"))
    with pytest.raises(ValueError, match="outside"):
        format_issues(validate_skill(skill), tmp_path / "elsewhere")


def test_discover_skills_finds_nested_category_skills(tmp_path: Path) -> None:
    write_skill(tmp_path, "flat")
    write_nested_skill(tmp_path, "writing", "essay")
    assert [skill.name for skill in discover_skills(tmp_path)] == ["flat", "essay"]


def test_discover_skills_sorts_shallowest_first(tmp_path: Path) -> None:
    write_nested_skill(tmp_path, "writing", "essay")
    write_skill(tmp_path, "alpha")
    assert [skill.name for skill in discover_skills(tmp_path)] == ["alpha", "essay"]


def test_scan_skill_tree_treats_a_skill_directory_as_one_skill(tmp_path: Path) -> None:
    directory = write_skill(tmp_path)
    inner = directory / "inner"
    inner.mkdir()
    (inner / "SKILL.md").write_text("---\nname: inner\ndescription: x\n---\n\nbody\n", encoding="utf-8")
    visible, hidden, empty = scan_skill_tree(directory)
    assert visible == [directory]
    assert [path.name for path, _ in hidden] == ["inner"]
    assert empty == []


def test_scan_skill_tree_returns_nothing_for_a_missing_directory(tmp_path: Path) -> None:
    assert scan_skill_tree(tmp_path / "absent") == ([], [], [])


def test_validate_repository_reports_a_skill_shadowed_by_its_parent(tmp_path: Path) -> None:
    directory = write_skill(tmp_path)
    inner = directory / "inner"
    inner.mkdir()
    (inner / "SKILL.md").write_text("---\nname: inner\ndescription: x\n---\n\nbody\n", encoding="utf-8")
    issues = validate_repository(tmp_path)
    assert any("nested inside another skill directory" in issue.message for issue in issues)


def test_validate_repository_reports_skills_below_the_depth_limit(tmp_path: Path) -> None:
    deep = tmp_path / "skills" / "a" / "b" / "c" / "d"
    deep.mkdir(parents=True)
    (deep / "SKILL.md").write_text(
        "---\nname: d\ndescription: Deep. Use when testing.\n---\n\n## H\n\nbody\n",
        encoding="utf-8",
    )
    issues = validate_repository(tmp_path)
    assert any(f"deeper than {MAX_SKILL_DEPTH} levels" in issue.message for issue in issues)


def test_validate_repository_accepts_the_deepest_allowed_level(tmp_path: Path) -> None:
    allowed = tmp_path / "skills" / "a" / "b" / "c"
    allowed.mkdir(parents=True)
    (allowed / "SKILL.md").write_text(
        "---\nname: c\ndescription: Deep. Use when testing.\n---\n\n## H\n\nbody\n",
        encoding="utf-8",
    )
    assert validate_repository(tmp_path) == []


def test_validate_repository_ignores_directories_inside_a_skill(tmp_path: Path) -> None:
    directory = write_skill(tmp_path)
    (directory / "references").mkdir()
    (directory / "references" / "notes.md").write_text("# Notes\n", encoding="utf-8")
    assert validate_repository(tmp_path) == []


def test_validate_repository_warns_about_directories_without_skills(tmp_path: Path) -> None:
    write_skill(tmp_path)
    (tmp_path / "skills" / "empty-category").mkdir()
    issues = validate_repository(tmp_path)
    assert [issue.level for issue in issues] == [WARNING]
    assert "holds no SKILL.md" in issues[0].message


def test_validate_repository_rejects_duplicate_names_across_categories(tmp_path: Path) -> None:
    write_skill(tmp_path, "essay")
    write_nested_skill(tmp_path, "writing", "essay")
    issues = validate_repository(tmp_path)
    assert any("duplicate skill name 'essay'" in issue.message for issue in issues)
