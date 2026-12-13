"""Tests for the disk-cleaner-skill command line interface."""

from __future__ import annotations

import zipfile
from pathlib import Path

import pytest

from disk_cleaner_skill.cli import app as app_module
from disk_cleaner_skill.cli.app import app


def run(*tokens: str) -> None:
    """Run the app like the console script does, ignoring its exit code."""
    try:
        app(list(tokens))
    except SystemExit as error:  # cyclopts exits after handling a command
        if error.code not in (0, None):
            raise


def write_skill(root: Path, name: str = "example") -> Path:
    """Create a minimal skill directory and return it."""
    directory = root / "skills" / name
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "SKILL.md").write_text(
        f"---\nname: {name}\ndescription: Example skill. Use when testing the CLI.\n---\n\n# Example\n\n## Steps\n\n1. Go.\n",
        encoding="utf-8",
    )
    return directory


def test_get_version_falls_back_when_metadata_is_missing(monkeypatch: pytest.MonkeyPatch) -> None:
    def explode(_name: str) -> str:
        raise app_module.PackageNotFoundError("disk-cleaner-skill")

    monkeypatch.setattr(app_module, "version", explode)
    assert app_module._get_version() == "0.0.0"


def test_get_version_reads_installed_metadata() -> None:
    assert app_module._get_version() != ""


def test_version_flag_prints_version(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exit_info:
        app(["--version"])
    assert exit_info.value.code == 0
    assert "disk-cleaner-skill" in capsys.readouterr().out


def test_list_skills_prints_names_and_descriptions(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    write_skill(tmp_path, "alpha")
    write_skill(tmp_path, "beta")

    run("list-skills", "--root", str(tmp_path))

    out = capsys.readouterr().out
    assert "alpha\tExample skill." in out
    assert "beta\tExample skill." in out


def test_list_skills_reports_empty_repository(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    run("list-skills", "--root", str(tmp_path))
    assert "No skills found" in capsys.readouterr().out


def test_validate_skills_passes_for_valid_repository(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    write_skill(tmp_path)
    run("validate-skills", "--root", str(tmp_path))
    assert "All skills are valid." in capsys.readouterr().out


def test_validate_skills_fails_on_errors(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    (tmp_path / "skills").mkdir()
    with pytest.raises(SystemExit) as exit_info:
        run("validate-skills", "--root", str(tmp_path))
    assert exit_info.value.code == 1
    assert "error" in capsys.readouterr().out


def test_validate_skills_fails_on_warnings_in_strict_mode(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    directory = tmp_path / "skills" / "warn"
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "SKILL.md").write_text("---\nname: warn\ndescription: Does things.\n---\n\n## Steps\n\n1. Go.\n", encoding="utf-8")

    with pytest.raises(SystemExit) as exit_info:
        run("validate-skills", "--root", str(tmp_path), "--strict")

    assert exit_info.value.code == 1
    assert "warning" in capsys.readouterr().out


def test_bundle_skills_writes_archives(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    write_skill(tmp_path)
    run("bundle-skills", "--root", str(tmp_path), "--destination", str(tmp_path / "dist"))

    out = capsys.readouterr().out
    assert "skills-0.0.0.zip" in out or "skills-" in out
    assert list((tmp_path / "dist").glob("*-*.zip"))
    with zipfile.ZipFile(next((tmp_path / "dist").glob("example-*.zip"))) as archive:
        assert archive.namelist() == ["example/SKILL.md"]


def test_bundle_skills_fails_without_skills(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exit_info:
        run("bundle-skills", "--root", str(tmp_path), "--destination", str(tmp_path / "dist"))
    assert exit_info.value.code == 1
    assert "nothing to bundle" in capsys.readouterr().out


def test_main_runs_the_app(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[bool] = []
    monkeypatch.setattr(app_module, "app", lambda: calls.append(True))
    app_module.main()
    assert calls == [True]
