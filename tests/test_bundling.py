"""Tests for disk_cleaner_skill.bundling."""

from __future__ import annotations

import zipfile
from pathlib import Path

import pytest

from disk_cleaner_skill.bundling import archive_stem, bundle_all, bundle_skill, iter_skill_files
from disk_cleaner_skill.skills import load_skill


def write_skill(root: Path, name: str = "example") -> Path:
    """Create a minimal skill directory and return it."""
    directory = root / "skills" / name
    (directory / "scripts").mkdir(parents=True, exist_ok=True)
    (directory / "SKILL.md").write_text(
        f"---\nname: {name}\ndescription: Example skill. Use when bundling.\n---\n\n# Example\n",
        encoding="utf-8",
    )
    (directory / "scripts" / "run.py").write_text("print('hi')\n", encoding="utf-8")
    return directory


def test_iter_skill_files_skips_noise(tmp_path: Path) -> None:
    directory = write_skill(tmp_path)
    (directory / "__pycache__").mkdir()
    (directory / "__pycache__" / "run.cpython-313.pyc").write_bytes(b"")
    (directory / ".DS_Store").write_bytes(b"")
    (directory / "scripts" / "stale.pyc").write_bytes(b"")

    (directory / "evals").mkdir()
    (directory / "evals" / "evals.json").write_text("{}", encoding="utf-8")
    (directory / "tests").mkdir()
    (directory / "tests" / "test_example.py").write_text("", encoding="utf-8")

    relative = [path.as_posix() for path in iter_skill_files(directory)]

    assert relative == ["SKILL.md", "scripts/run.py"]


def test_bundle_skill_writes_versioned_archive(tmp_path: Path) -> None:
    skill = load_skill(write_skill(tmp_path))
    bundle = bundle_skill(skill, tmp_path / "dist", version="1.2.3")

    assert bundle.path == tmp_path / "dist" / "example-1.2.3.zip"
    assert bundle.skills == ["example"]
    assert bundle.entries == 2
    with zipfile.ZipFile(bundle.path) as archive:
        assert sorted(archive.namelist()) == ["example/SKILL.md", "example/scripts/run.py"]


def test_bundle_all_returns_nothing_without_skills(tmp_path: Path) -> None:
    assert bundle_all(tmp_path / "dist", tmp_path) == []
    assert not (tmp_path / "dist").exists()


def test_bundle_all_writes_per_skill_and_combined_archives(tmp_path: Path) -> None:
    write_skill(tmp_path, "alpha")
    write_skill(tmp_path, "beta")

    bundles = bundle_all(tmp_path / "dist", tmp_path, version="0.1.0")

    assert [bundle.path.name for bundle in bundles] == [
        "alpha-0.1.0.zip",
        "beta-0.1.0.zip",
        "skills-0.1.0.zip",
    ]
    assert [bundle.entries for bundle in bundles] == [2, 2, 4]
    with zipfile.ZipFile(bundles[-1].path) as archive:
        assert sorted(archive.namelist()) == [
            "skills/alpha/SKILL.md",
            "skills/alpha/scripts/run.py",
            "skills/beta/SKILL.md",
            "skills/beta/scripts/run.py",
        ]


def test_bundle_all_creates_destination_on_demand(tmp_path: Path) -> None:
    write_skill(tmp_path)
    destination = tmp_path / "nested" / "dist"
    bundle_all(destination, tmp_path, version="0.0.1")
    assert destination.is_dir()


def write_nested_skill(root: Path, category: str, name: str) -> Path:
    """Create a skill inside a category directory and return it."""
    directory = root / "skills" / category / name
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "SKILL.md").write_text(
        f"---\nname: {name}\ndescription: Nested skill. Use when bundling.\n---\n\n# Nested\n",
        encoding="utf-8",
    )
    return directory


def test_archive_stem_uses_the_path_under_skills(tmp_path: Path) -> None:
    skill = load_skill(write_nested_skill(tmp_path, "writing", "essay"))
    assert archive_stem(skill, tmp_path) == "writing-essay"
    assert archive_stem(skill) == "essay"


def test_bundle_all_keeps_category_paths(tmp_path: Path) -> None:
    write_skill(tmp_path, "alpha")
    write_nested_skill(tmp_path, "writing", "essay")

    bundles = bundle_all(tmp_path / "dist", tmp_path, version="0.1.0")

    assert [bundle.path.name for bundle in bundles] == [
        "alpha-0.1.0.zip",
        "writing-essay-0.1.0.zip",
        "skills-0.1.0.zip",
    ]
    with zipfile.ZipFile(bundles[1].path) as archive:
        assert archive.namelist() == ["essay/SKILL.md"]
    with zipfile.ZipFile(bundles[-1].path) as archive:
        assert sorted(archive.namelist()) == [
            "skills/alpha/SKILL.md",
            "skills/alpha/scripts/run.py",
            "skills/writing/essay/SKILL.md",
        ]


def test_bundle_all_refuses_colliding_archive_names(tmp_path: Path) -> None:
    write_nested_skill(tmp_path, "writing", "essay")
    write_skill(tmp_path, "writing-essay")

    with pytest.raises(ValueError, match="writing-essay"):
        bundle_all(tmp_path / "dist", tmp_path, version="0.1.0")


def test_bundle_all_without_a_root_uses_the_repository_root(tmp_path: Path) -> None:
    bundles = bundle_all(tmp_path / "dist", version="0.0.1")

    assert [bundle.path.name for bundle in bundles][-1] == "skills-0.0.1.zip"
    with zipfile.ZipFile(bundles[-1].path) as archive:
        assert all(name.startswith("skills/") for name in archive.namelist())
