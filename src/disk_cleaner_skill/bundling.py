"""Build installable archives from the skills in this repository."""

from __future__ import annotations

import zipfile
from dataclasses import dataclass, field
from pathlib import Path

from disk_cleaner_skill.__about__ import __version__
from disk_cleaner_skill.skills import Skill, discover_skills, repository_root, skills_dir

EXCLUDED_DIRECTORY_NAMES = frozenset({"__pycache__", ".git", "node_modules", ".pytest_cache", ".ruff_cache", ".mypy_cache"})
EXCLUDED_FILE_NAMES = frozenset({".DS_Store", "Thumbs.db"})
# Authoring material, not skill content: lean in-skill tests and evals are
# repository-only and never ship inside an archive.
EXCLUDED_TOP_LEVEL_DIRS = frozenset({"evals", "tests"})
EXCLUDED_SUFFIXES = frozenset({".pyc", ".pyo"})


@dataclass
class Bundle:
    """One archive that was written."""

    path: Path
    skills: list[str] = field(default_factory=list)
    entries: int = 0


def bundle_all(destination: Path, root: Path | None = None, version: str = __version__) -> list[Bundle]:
    """Write one archive per skill plus a combined archive; return them all.

    Raises:
        ValueError: when two skills would produce the same archive name.
    """
    base = root or repository_root()
    skills = discover_skills(base)
    if not skills:
        return []

    stems = [archive_stem(skill, base) for skill in skills]
    duplicates = sorted({stem for stem in stems if stems.count(stem) > 1})
    if duplicates:
        msg = f"two skills would write the same archive: {', '.join(duplicates)}"
        raise ValueError(msg)

    destination.mkdir(parents=True, exist_ok=True)
    bundles = [bundle_skill(skill, destination, version, base) for skill in skills]

    members: list[tuple[Path, str]] = []
    for skill in skills:
        relative = skill.directory.relative_to(skills_dir(base)).as_posix()
        members.extend(_members(skill, f"skills/{relative}"))
    combined = destination / f"skills-{version}.zip"
    bundles.append(Bundle(path=combined, skills=[skill.name for skill in skills], entries=_write_archive(combined, members)))
    return bundles


def bundle_skill(skill: Skill, destination: Path, version: str = __version__, root: Path | None = None) -> Bundle:
    """Write one archive containing a single skill directory."""
    target = destination / f"{archive_stem(skill, root)}-{version}.zip"
    entries = _write_archive(target, _members(skill, skill.directory.name))
    return Bundle(path=target, skills=[skill.name], entries=entries)


def _write_archive(target: Path, members: list[tuple[Path, str]]) -> int:
    """Write ``members`` (source file, archive name) into ``target``."""
    target.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as archive:
        for source, name in members:
            archive.write(source, name)
    return len(members)


def _members(skill: Skill, prefix: str) -> list[tuple[Path, str]]:
    """Return the archive members for one skill under ``prefix``."""
    return [(skill.directory / relative, f"{prefix}/{relative.as_posix()}") for relative in iter_skill_files(skill.directory)]


def iter_skill_files(directory: Path) -> list[Path]:
    """Return the files of one skill directory that belong in an archive.

    Paths are relative to ``directory`` and sorted by their POSIX string, so the
    archive contents are reproducible on every platform (``Path`` comparison is
    case-insensitive on Windows). Caches and OS noise are skipped.
    """
    files: list[Path] = []
    for path in sorted(directory.rglob("*"), key=lambda item: item.as_posix()):
        if not path.is_file():
            continue
        relative = path.relative_to(directory)
        if relative.parts[0] in EXCLUDED_TOP_LEVEL_DIRS:
            continue
        if EXCLUDED_DIRECTORY_NAMES.intersection(relative.parts[:-1]):
            continue
        if path.name in EXCLUDED_FILE_NAMES or path.suffix in EXCLUDED_SUFFIXES:
            continue
        files.append(relative)
    return files


def archive_stem(skill: Skill, root: Path | None = None) -> str:
    """Return the archive name stem for one skill.

    The path under ``skills/`` joined with dashes, so ``skills/writing/essay``
    becomes ``writing-essay`` and a top-level skill keeps its own name. Without a
    ``root`` the frontmatter name is used.
    """
    if root is None:
        return skill.name
    return "-".join(skill.directory.relative_to(skills_dir(root)).parts)
