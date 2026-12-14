"""Skill discovery and validation for Disk Cleaner Skill.

A skill is a directory under ``skills/`` that contains a ``SKILL.md`` file with
YAML frontmatter in the Agent Skills format. Skills may sit directly under
``skills/`` (``skills/<name>/SKILL.md``) or inside category directories
(``skills/<category>/<name>/SKILL.md``), at most ``MAX_SKILL_DEPTH`` levels
deep — the same rule ``skillsets-mcp`` applies when it scans a source directory,
so a category layout stays visible to every consumer:

- required: ``name`` (kebab-case, equals the directory name) and ``description``
  (what the skill does *and when to use it*)
- optional: ``license``, ``allowed-tools`` (experimental, space-separated),
  ``compatibility``, ``metadata`` (string values only)

Everything else in a skill directory (``scripts/``, ``references/``,
``assets/``, ``evals/``) is supporting material that ``SKILL.md`` links to.

These functions are the single source of truth for that format: the
``scripts/validate_skills.py`` wrapper and the CLI both call them.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any

import yaml

SKILL_FILENAME = "SKILL.md"
FRONTMATTER_DELIMITER = "---"
NAME_PATTERN = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
NAME_MAX_LENGTH = 64
DESCRIPTION_MAX_LENGTH = 1024
BODY_WARN_LINES = 500
# skillsets-mcp scans a source directory up to three levels deep; a skill below
# that is invisible to it, so this repository refuses to publish one.
MAX_SKILL_DEPTH = 3
REQUIRED_KEYS = frozenset({"name", "description"})
KNOWN_KEYS = REQUIRED_KEYS | {"license", "allowed-tools", "compatibility", "metadata"}
# Markdown inline links and images: [text](target) / ![alt](target "title")
LINK_PATTERN = re.compile(r"!?\[[^\]]*\]\(\s*(?P<target><[^>]*>|[^)\s]+)")
HEADING_PATTERN = re.compile(r"^#{1,6}\s+(?P<title>.+?)\s*#*\s*$", re.MULTILINE)
SKIP_LINK_PREFIXES = ("http://", "https://", "mailto:", "tel:", "data:")
MAIN_GUARD_PATTERN = re.compile(r"""if __name__ == ['"]__main__['"]""")

ERROR = "error"
WARNING = "warning"


@dataclass(frozen=True)
class Issue:
    """One validation finding for one file."""

    level: str
    message: str
    path: Path

    def render(self, root: Path) -> str:
        """Render the issue as ``level: path: message``, relative to ``root``.

        Raises:
            ValueError: when the issue path is outside ``root`` (a bug in the
                caller, not a project problem).
        """
        try:
            location = self.path.relative_to(root)
        except ValueError as error:
            msg = f"issue path {self.path} is outside the repository root {root}"
            raise ValueError(msg) from error
        return f"{self.level}: {location.as_posix()}: {self.message}"


@dataclass(frozen=True)
class Skill:
    """A parsed skill directory."""

    directory: Path
    frontmatter: dict[str, Any]
    body: str

    @property
    def path(self) -> Path:
        """Path of the ``SKILL.md`` file."""
        return self.directory / SKILL_FILENAME

    @property
    def name(self) -> str:
        """Skill name from the frontmatter (empty when missing or not a string)."""
        name = self.frontmatter.get("name")
        return name if isinstance(name, str) else ""

    @property
    def description(self) -> str:
        """Skill description from the frontmatter (empty when missing or not a string)."""
        description = self.frontmatter.get("description")
        return description if isinstance(description, str) else ""


class SkillError(ValueError):
    """Raised when a ``SKILL.md`` file is missing or malformed."""


def discover_skills(root: Path | None = None) -> list[Skill]:
    """Load every visible skill directory under ``skills/``, shallowest first.

    Raises:
        SkillError: when a skill directory is malformed.
    """
    visible, _, _ = scan_skill_directories(root)
    return [load_skill(directory) for directory in visible]


def validate_repository(root: Path | None = None) -> list[Issue]:
    """Validate every skill in the repository and return all findings.

    A repository without skills is itself an error: the template exists to
    publish skills, so a missing or empty ``skills/`` directory is a mistake.
    """
    project_root = root or repository_root()
    directory = skills_dir(project_root)
    if not directory.is_dir():
        return [Issue(ERROR, "no skills found (add skills/<name>/SKILL.md)", project_root)]

    visible, hidden, empty = scan_skill_directories(project_root)
    issues: list[Issue] = []
    for path, reason in hidden:
        if reason == "shadowed":
            message = "nested inside another skill directory; move it out or drop the parent's SKILL.md"
        else:
            message = f"deeper than {MAX_SKILL_DEPTH} levels under skills/; keep skills within {MAX_SKILL_DEPTH} levels"
        issues.append(Issue(ERROR, message, path / SKILL_FILENAME))
    for path in empty:
        issues.append(Issue(WARNING, "directory holds no SKILL.md and no nested skills", path))

    seen: dict[str, Path] = {}
    for child in visible:
        try:
            skill = load_skill(child)
        except SkillError as error:
            issues.append(Issue(ERROR, str(error), child / SKILL_FILENAME))
            continue
        issues.extend(validate_skill(skill))
        name = skill.name or child.name
        if name in seen:
            issues.append(Issue(ERROR, f"duplicate skill name {name!r}; skill names must be unique across the repository", skill.path))
        else:
            seen[name] = child
    if not visible:
        issues.append(Issue(ERROR, "no skills found (add skills/<name>/SKILL.md)", directory))
    return issues


def load_skill(directory: Path) -> Skill:
    """Load one skill directory.

    Raises:
        SkillError: when ``SKILL.md`` is missing or malformed.
    """
    path = directory / SKILL_FILENAME
    if not path.is_file():
        msg = f"missing {SKILL_FILENAME} in {directory}"
        raise SkillError(msg)
    frontmatter, body = split_frontmatter(path.read_text(encoding="utf-8"), path)
    return Skill(directory=directory, frontmatter=frontmatter, body=body)


def split_frontmatter(text: str, source: Path | str) -> tuple[dict[str, Any], str]:
    """Split a ``SKILL.md`` document into its frontmatter mapping and body.

    Raises:
        SkillError: when the file has no leading ``---`` block, the block is not
            a YAML mapping, or the closing delimiter is missing.
    """
    lines = text.splitlines(keepends=True)
    if not lines or lines[0].strip() != FRONTMATTER_DELIMITER:
        msg = f"{source}: missing YAML frontmatter (the file must start with '---')"
        raise SkillError(msg)

    for index, line in enumerate(lines[1:], start=1):
        if line.strip() == FRONTMATTER_DELIMITER:
            raw = "".join(lines[1:index])
            body = "".join(lines[index + 1 :])
            break
    else:
        msg = f"{source}: unterminated YAML frontmatter (no closing '---')"
        raise SkillError(msg)

    try:
        parsed: object = yaml.safe_load(raw)
    except yaml.YAMLError as error:
        msg = f"{source}: invalid YAML frontmatter: {error}"
        raise SkillError(msg) from error

    if not isinstance(parsed, dict):
        msg = f"{source}: frontmatter must be a mapping, got {type(parsed).__name__}"
        raise SkillError(msg)

    frontmatter: dict[str, Any] = {str(key): value for key, value in parsed.items()}
    return frontmatter, body


def scan_skill_directories(root: Path | None = None) -> tuple[list[Path], list[tuple[Path, str]], list[Path]]:
    """Return the skill directories under ``skills/``, split three ways."""
    return scan_skill_tree(skills_dir(root))


def skills_dir(root: Path | None = None) -> Path:
    """Return the directory that holds all skills."""
    return (root or repository_root()) / "skills"


def scan_skill_tree(directory: Path) -> tuple[list[Path], list[tuple[Path, str]], list[Path]]:
    """Scan one directory the way skillsets-mcp scans a source.

    A directory that itself contains ``SKILL.md`` is one skill; otherwise it is
    a container scanned ``MAX_SKILL_DEPTH`` levels deep.

    Returns:
        The visible skill directories (shallowest first, then by path), the
        ``SKILL.md`` directories a consumer would never see — each with the
        reason ``"shadowed"`` or ``"too-deep"`` — and the directories that hold
        no skill at all.
    """
    visible: list[Path] = []
    hidden: list[tuple[Path, str]] = []
    empty: list[Path] = []
    if not directory.is_dir():
        return visible, hidden, empty
    if (directory / SKILL_FILENAME).is_file():
        visible.append(directory)
        _scan(directory, depth=2, shadowed=True, visible=visible, hidden=hidden, empty=empty)
    else:
        _scan(directory, depth=1, shadowed=False, visible=visible, hidden=hidden, empty=empty)
    visible.sort(key=lambda path: (len(path.relative_to(directory).parts), path.as_posix()))
    return visible, hidden, empty


def _scan(
    directory: Path,
    *,
    depth: int,
    shadowed: bool,
    visible: list[Path],
    hidden: list[tuple[Path, str]],
    empty: list[Path],
) -> bool:
    """Walk one directory level; return whether it holds a ``SKILL.md`` anywhere below.

    A directory that contains ``SKILL.md`` is one skill and shadows everything
    below it, exactly as skillsets-mcp treats a source directory. Dot-directories
    and files are skipped; container directories that hold no skill at all are
    collected in ``empty`` so the validator can report them — what lives inside
    a skill (``scripts/``, ``references/``, ``tests/``) is that skill's own material.
    """
    found = False
    for child in sorted(directory.iterdir()):
        if not child.is_dir() or child.name.startswith("."):
            continue
        has_skill = (child / SKILL_FILENAME).is_file()
        if has_skill:
            found = True
            if shadowed:
                hidden.append((child, "shadowed"))
            elif depth > MAX_SKILL_DEPTH:
                hidden.append((child, "too-deep"))
            else:
                visible.append(child)
        below = _scan(child, depth=depth + 1, shadowed=shadowed or has_skill, visible=visible, hidden=hidden, empty=empty)
        if below:
            found = True
        elif not has_skill and not shadowed:
            empty.append(child)
    return found


def validate_skill(skill: Skill) -> list[Issue]:
    """Validate one loaded skill and return every finding."""
    issues: list[Issue] = []
    _check_name(skill, issues)
    _check_description(skill, issues)
    _check_frontmatter_keys(skill, issues)
    _check_body(skill, issues)
    _check_links(skill, issues)
    _check_scripts(skill, issues)
    return issues


def _check_name(skill: Skill, issues: list[Issue]) -> None:
    name = skill.name
    path = skill.path
    if not name:
        issues.append(Issue(ERROR, "frontmatter is missing 'name'", path))
        return
    if len(name) > NAME_MAX_LENGTH:
        issues.append(Issue(ERROR, f"'name' must be at most {NAME_MAX_LENGTH} characters (got {len(name)})", path))
    if not NAME_PATTERN.match(name):
        issues.append(
            Issue(ERROR, f"'name' must be lowercase letters, digits and single dashes, got {name!r}", path),
        )
    if name != skill.directory.name:
        issues.append(Issue(ERROR, f"'name' must match its directory name {skill.directory.name!r} (got {name!r})", path))


def _check_description(skill: Skill, issues: list[Issue]) -> None:
    description = skill.description
    path = skill.path
    if not description.strip():
        issues.append(Issue(ERROR, "frontmatter is missing 'description'", path))
        return
    if len(description) > DESCRIPTION_MAX_LENGTH:
        issues.append(Issue(ERROR, f"'description' must be at most {DESCRIPTION_MAX_LENGTH} characters (got {len(description)})", path))
    if not re.search(r"\buse\b|\bwhen\b", description, re.IGNORECASE):
        issues.append(Issue(WARNING, "'description' should say when to use the skill, not only what it does", path))


def _check_frontmatter_keys(skill: Skill, issues: list[Issue]) -> None:
    path = skill.path
    unknown = sorted(set(skill.frontmatter) - KNOWN_KEYS)
    if unknown:
        issues.append(Issue(WARNING, f"unknown frontmatter key(s): {', '.join(unknown)}", path))

    allowed_tools = skill.frontmatter.get("allowed-tools")
    if allowed_tools is not None and not isinstance(allowed_tools, str):
        issues.append(Issue(ERROR, "'allowed-tools' must be a space-separated string (experimental field)", path))

    metadata = skill.frontmatter.get("metadata")
    if metadata is not None and (not isinstance(metadata, dict) or not all(isinstance(value, str) for value in metadata.values())):
        issues.append(Issue(ERROR, "'metadata' must be a mapping of strings to strings (quote versions: '1.0')", path))


def _check_body(skill: Skill, issues: list[Issue]) -> None:
    path = skill.path
    if not skill.body.strip():
        issues.append(Issue(ERROR, "SKILL.md body is empty (nothing after the frontmatter)", path))
        return
    line_count = len(skill.body.splitlines())
    if line_count > BODY_WARN_LINES:
        issues.append(
            Issue(WARNING, f"SKILL.md body is {line_count} lines; keep it under {BODY_WARN_LINES} lines and move detail into references/", path),
        )
    if "## " not in skill.body:
        issues.append(Issue(WARNING, "SKILL.md has no '##' headings; a short structure helps the agent navigate", path))


def _check_links(skill: Skill, issues: list[Issue]) -> None:
    anchors = {slugify_heading(match.group("title")) for match in HEADING_PATTERN.finditer(skill.body)}
    for target in local_link_targets(skill.body):
        if target.startswith("#"):
            if target[1:] not in anchors:
                issues.append(Issue(ERROR, f"missing anchor heading for link target {target}", skill.path))
            continue
        if target.startswith("/"):
            issues.append(Issue(ERROR, f"link target must be relative to the skill directory: {target}", skill.path))
            continue
        if not (skill.directory / PurePosixPath(target.split("#")[0])).exists():
            issues.append(Issue(ERROR, f"linked file not found: {target}", skill.path))


def local_link_targets(body: str) -> list[str]:
    """Return the local link targets referenced by a Markdown body."""
    targets: list[str] = []
    for match in LINK_PATTERN.finditer(body):
        target = match.group("target").strip("<>")
        if target and not target.startswith(SKIP_LINK_PREFIXES):
            targets.append(target)
    return targets


def slugify_heading(title: str) -> str:
    """Return the GitHub-style anchor for a Markdown heading."""
    return re.sub(r"[^a-z0-9]+", "-", title.strip().lower()).strip("-")


def _check_scripts(skill: Skill, issues: list[Issue]) -> None:
    scripts = skill.directory / "scripts"
    if not scripts.is_dir():
        return
    for script in sorted(scripts.glob("*.py")):
        source = script.read_text(encoding="utf-8")
        if "/// script" not in source:
            issues.append(
                Issue(
                    WARNING,
                    "script has no PEP 723 inline metadata; add a '# /// script' block so it stays portable "
                    "with `uv run` after the skill is copied out of this repository",
                    script,
                ),
            )
        if not MAIN_GUARD_PATTERN.search(source):
            issues.append(Issue(WARNING, "script has no 'if __name__' entry point", script))


def format_issues(issues: list[Issue], root: Path | None = None) -> str:
    """Format issues for stdout, one per line (empty string when none)."""
    base = root or repository_root()
    return "\n".join(issue.render(base) for issue in issues)


def repository_root(start: Path | None = None) -> Path:
    """Return the repository root.

    An explicit ``start`` is taken as the root. Without one, walks up from
    this module until a ``pyproject.toml`` is found, so the package works from
    ``src/`` layouts, flat layouts and installed wheels alike.
    """
    if start is not None:
        return start.resolve()
    current_file = Path(__file__).resolve()
    for candidate in (current_file, *current_file.parents):
        if (candidate / "pyproject.toml").is_file():
            return candidate
    fallback_dir = Path(__file__).resolve().parent
    return fallback_dir.parent if fallback_dir.parent.name == "src" else fallback_dir
