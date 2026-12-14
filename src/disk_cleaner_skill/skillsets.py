"""Offline validation of the skillsets Disk Cleaner Skill advertises.

`skillsets.toml` declares named sets of skill sources for `skillsets-mcp`: an
MCP host serves one skillset and reads the skills where they already live
instead of copying them. This module checks the file without touching the
network, so the rules `skillsets-mcp install` enforces on a consumer machine
are caught here first:

- only `[skillsets.<name>]` tables and their four keys (`sources`, `include`,
  `title`, `description`)
- every source is a string or a `{ path, ref, optional }` table
- a relative local path resolves against the directory of the file that
  declares it and must stay inside this repository — `install` refuses
  anything else
- a local path cannot pin a `ref`, and `include` must name declared skillsets
  without duplicates or cycles

Remote sources (`owner/repo[/sub/dir][@ref]`, URLs) are accepted as written:
they are resolved by `skillsets-mcp sync`, never by this repository.
"""

from __future__ import annotations

import re
import tomllib
from pathlib import Path
from typing import Any

from disk_cleaner_skill.skills import ERROR, WARNING, Issue, repository_root, scan_skill_tree

SKILLSETS_FILENAME = "skillsets.toml"
SKILLSET_KEYS = frozenset({"sources", "include", "title", "description"})
SOURCE_KEYS = frozenset({"path", "ref", "optional"})
URL_PATTERN = re.compile(r"^(?:https?|git|ssh|file)://|^git@")
# owner/repo, optionally followed by /sub/dir and @ref — the git shorthand.
GIT_SHORTHAND_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*/[A-Za-z0-9][A-Za-z0-9._-]*")


def validate_skillsets(root: Path | None = None) -> list[Issue]:
    """Validate ``skillsets.toml`` and return every finding."""
    project_root = root or repository_root()
    path = skillsets_path(project_root)
    if not path.is_file():
        return [Issue(ERROR, f"no {SKILLSETS_FILENAME} at the repository root", project_root)]
    issues: list[Issue] = _check_advertisement(project_root)

    try:
        document = tomllib.loads(path.read_text(encoding="utf-8"))
    except tomllib.TOMLDecodeError as error:
        return [Issue(ERROR, f"invalid TOML: {error}", path)]

    unknown_top = sorted(set(document) - {"skillsets"})
    if unknown_top:
        issues.append(Issue(ERROR, f"unknown top-level key(s): {', '.join(unknown_top)} — expected: skillsets", path))

    table = document.get("skillsets", {})
    if not isinstance(table, dict):
        issues.append(Issue(ERROR, "'skillsets' must be a table", path))
        return issues
    if not table:
        issues.append(Issue(ERROR, "no [skillsets.<name>] table declared", path))
        return issues

    declared = {str(name) for name in table}
    edges: dict[str, list[str]] = {}
    for name, entry in sorted(table.items()):
        issues.extend(_check_skillset(str(name), entry, declared, path, project_root))
        if isinstance(entry, dict) and isinstance(entry.get("include"), list):
            edges[str(name)] = [child for child in entry["include"] if isinstance(child, str)]

    for name in sorted(table):
        issues.extend(_check_duplicates(str(name), table, edges, path, project_root))

    cycle = _find_cycle(edges)
    if cycle is not None:
        issues.append(Issue(ERROR, f"skillsets form a cycle: {' -> '.join(cycle)}", path))
    return issues


def skillsets_path(root: Path | None = None) -> Path:
    """Return the path of this repository's skillset declaration."""
    return (root or repository_root()) / SKILLSETS_FILENAME


def _find_cycle(edges: dict[str, list[str]]) -> list[str] | None:
    """Return one include cycle as a path, or ``None`` when the graph is acyclic."""
    state: dict[str, int] = {}
    trail: list[str] = []

    def visit(node: str) -> list[str] | None:
        state[node] = 1
        trail.append(node)
        for child in edges.get(node, []):
            if state.get(child, 0) == 1:
                return [*trail[trail.index(child) :], child]
            if state.get(child, 0) == 0:
                found = visit(child)
                if found is not None:
                    return found
        trail.pop()
        state[node] = 2
        return None

    for node in edges:
        if state.get(node, 0) == 0:
            found = visit(node)
            if found is not None:
                return found
    return None


def _check_advertisement(root: Path) -> list[Issue]:
    """Check the [tool.skillsets] configs list in pyproject.toml, when present.

    skillsets-mcp install reads exactly the files that list names, and refuses
    a missing file, a path outside the repository or a machine-local variant.
    """
    pyproject = root / "pyproject.toml"
    if not pyproject.is_file():
        return []
    try:
        data = tomllib.loads(pyproject.read_text(encoding="utf-8"))
    except tomllib.TOMLDecodeError as error:
        return [Issue(ERROR, f"invalid TOML: {error}", pyproject)]

    tool = data.get("tool")
    table = tool.get("skillsets") if isinstance(tool, dict) else None
    configs = table.get("configs") if isinstance(table, dict) else None
    if configs is None:
        return []
    if not isinstance(configs, list) or not all(isinstance(entry, str) for entry in configs):
        return [Issue(ERROR, "[tool.skillsets] needs a list of paths in 'configs'", pyproject)]

    issues: list[Issue] = []
    for entry in configs:
        candidate = (root / entry).resolve()
        if not candidate.is_relative_to(root.resolve()):
            issues.append(Issue(ERROR, f"[tool.skillsets] names {entry} outside the repository", pyproject))
        elif not candidate.is_file():
            issues.append(Issue(ERROR, f"[tool.skillsets] names a missing file: {entry}", pyproject))
    return issues


def _check_duplicates(
    name: str,
    table: dict[str, Any],
    edges: dict[str, list[str]],
    path: Path,
    root: Path,
) -> list[Issue]:
    """Report a skill that a skillset's closure would serve twice.

    skillsets-mcp refuses duplicate skill names across a closure, so an
    `all` skillset composed with one of its own category skillsets fails at
    resolve time; this catches it offline.
    """
    owners: dict[str, set[str]] = {}
    for member in sorted(_closure(name, edges)):
        entry = table.get(member)
        for directory in _local_source_paths(entry, path, root):
            source = directory.relative_to(root.resolve()).as_posix()
            visible, _, _ = scan_skill_tree(directory)
            for skill_directory in visible:
                owners.setdefault(skill_directory.name, set()).add(source)
    return [
        Issue(
            ERROR,
            f"skillset {name!r} would serve skill {skill!r} twice ({', '.join(sorted(sources))})",
            path,
        )
        for skill, sources in sorted(owners.items())
        if len(sources) > 1
    ]


def _closure(name: str, edges: dict[str, list[str]]) -> set[str]:
    """Return a skillset together with every skillset it includes, transitively."""
    seen = {name}
    stack = [name]
    while stack:
        current = stack.pop()
        for child in edges.get(current, []):
            if child not in seen:
                seen.add(child)
                stack.append(child)
    return seen


def _local_source_paths(entry: Any, path: Path, root: Path) -> list[Path]:
    """Return the existing local source directories one skillset declares."""
    if not isinstance(entry, dict) or not isinstance(entry.get("sources"), list):
        return []
    directories: list[Path] = []
    for source in entry["sources"]:
        if isinstance(source, str):
            locator: Any = source
        elif isinstance(source, dict):
            locator = source.get("path")
        else:
            continue
        if not isinstance(locator, str) or is_remote_source(locator):
            continue
        resolved_dir = Path(locator).expanduser()
        if not resolved_dir.is_absolute():
            resolved_dir = path.parent / resolved_dir
        resolved_dir = resolved_dir.resolve()
        if resolved_dir.is_dir() and resolved_dir.is_relative_to(root.resolve()):
            directories.append(resolved_dir)
    return directories


def _check_skillset(name: str, entry: Any, declared: set[str], path: Path, root: Path) -> list[Issue]:
    """Validate one ``[skillsets.<name>]`` table."""
    if not isinstance(entry, dict):
        return [Issue(ERROR, f"skillset {name!r} must be a table", path)]

    issues: list[Issue] = []
    unknown = sorted(set(entry) - SKILLSET_KEYS)
    if unknown:
        issues.append(Issue(ERROR, f"skillset {name!r}: unknown key(s): {', '.join(unknown)}", path))

    sources = entry.get("sources")
    include = entry.get("include")
    if sources is None and include is None:
        issues.append(Issue(ERROR, f"skillset {name!r} needs 'sources', 'include', or both", path))

    if sources is not None:
        if not isinstance(sources, list) or not sources:
            issues.append(Issue(ERROR, f"skillset {name!r}: 'sources' must be a non-empty list", path))
        else:
            for source in sources:
                issues.extend(_check_source(name, source, path, root))

    if include is not None:
        if not isinstance(include, list) or not include:
            issues.append(Issue(ERROR, f"skillset {name!r}: 'include' must be a non-empty list", path))
        else:
            seen: set[str] = set()
            for child in include:
                if not isinstance(child, str) or not child.strip():
                    issues.append(Issue(ERROR, f"skillset {name!r}: every 'include' entry must be a skillset name", path))
                elif child in seen:
                    issues.append(Issue(ERROR, f"skillset {name!r} includes {child!r} twice", path))
                elif child not in declared:
                    issues.append(Issue(ERROR, f"skillset {name!r} includes unknown skillset {child!r}", path))
                else:
                    seen.add(child)

    for key in ("title", "description"):
        value = entry.get(key)
        if value is not None and (not isinstance(value, str) or not value.strip()):
            issues.append(Issue(ERROR, f"skillset {name!r}: '{key}' must be a non-empty string", path))
    return issues


def _check_source(name: str, source: Any, path: Path, root: Path) -> list[Issue]:
    """Validate one entry of a skillset's sources list."""
    locator, ref, optional, issues = _parse_source(name, source, path)
    if issues or locator is None:
        return issues
    if is_remote_source(locator):
        return issues
    if ref is not None:
        issues.append(Issue(ERROR, f"skillset {name!r}: {locator!r} is a local path and cannot pin a ref", path))
        return issues

    resolved_dir = Path(locator).expanduser()
    if not resolved_dir.is_absolute():
        resolved_dir = path.parent / resolved_dir
    resolved_dir = resolved_dir.resolve()
    if not resolved_dir.is_relative_to(root.resolve()):
        issues.append(Issue(ERROR, f"skillset {name!r}: source {locator!r} is outside the repository", path))
        return issues
    if not resolved_dir.exists():
        if not optional:
            issues.append(Issue(ERROR, f"skillset {name!r}: source {locator!r} does not exist", path))
        return issues
    if resolved_dir.is_dir():
        visible, _, _ = scan_skill_tree(resolved_dir)
        if not visible:
            issues.append(Issue(WARNING, f"skillset {name!r}: source {locator!r} holds no SKILL.md", path))
    return issues


def is_remote_source(locator: str) -> bool:
    """Return whether a source names a git repository rather than a local path."""
    return bool(URL_PATTERN.match(locator)) or bool(GIT_SHORTHAND_PATTERN.match(locator))


def _parse_source(name: str, source: Any, path: Path) -> tuple[str | None, Any, bool, list[Issue]]:
    """Return the locator, ref and optional flag of one source, plus parse findings."""
    issues: list[Issue] = []
    if isinstance(source, str):
        return source, None, False, issues
    if not isinstance(source, dict):
        issues.append(Issue(ERROR, f"skillset {name!r}: a source must be a string or a table", path))
        return None, None, False, issues

    unknown = sorted(set(source) - SOURCE_KEYS)
    if unknown:
        issues.append(Issue(ERROR, f"skillset {name!r}: unknown source key(s): {', '.join(unknown)}", path))
    locator = source.get("path")
    if not isinstance(locator, str) or not locator.strip():
        issues.append(Issue(ERROR, f"skillset {name!r}: a source table needs a non-empty 'path'", path))
        locator = None
    ref = source.get("ref")
    if ref is not None and not isinstance(ref, str):
        issues.append(Issue(ERROR, f"skillset {name!r}: 'ref' must be a string", path))
        ref = None
    optional = source.get("optional", False)
    if not isinstance(optional, bool):
        issues.append(Issue(ERROR, f"skillset {name!r}: 'optional' must be true or false", path))
        optional = False
    return locator, ref, optional, issues
