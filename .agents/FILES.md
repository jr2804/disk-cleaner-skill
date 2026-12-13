# AGENTS.md — FILES

Single source of truth for paths, config keys, and naming conventions.
Kept compact — agents hallucinate less when they know where definitions live.

## Pattern

- One file owns each class of definition (paths, config defaults, enums).
- Import from that file. Never hard-code values in other modules.
- Variables that address files get `_file` suffix; directories get `_dir`.

## Project-specific sources of truth

| What                   | Where                                                           | Key names                                       |
| ---------------------- | --------------------------------------------------------------- | ----------------------------------------------- |
| Package source root    | `src/disk_cleaner_skill/`  | `__init__.py`, `__about__.py` (version)         |
| CLI entry points       | `src/disk_cleaner_skill/cli/`            | `app.py` (Cyclopts app), `args.py`, `commands.py` |
| Test suite             | `tests/`                                                        | `test_*.py`, `conftest.py`                      |
| Skill discovery        | `src/disk_cleaner_skill/skills.py`    | `MAX_SKILL_DEPTH`, `SKILL_FILENAME`, `NAME_PATTERN` |
| Archive naming         | `src/disk_cleaner_skill/bundling.py`  | `archive_stem`, `EXCLUDED_TOP_LEVEL_DIRS`       |
| Skillset declaration   | `skillsets.toml`                                                | `[skillsets.<name>]`, `sources`, `include`      |
| Skillset validation    | `src/disk_cleaner_skill/skillsets.py`  | `SKILLSET_KEYS`, `SOURCE_KEYS`                  |
| Skillset tasks         | `.config/mise/conf.d/skillsets.toml`                            | `[tasks.skillsets-validate]`, ...              |
| Cleanup catalogue      | `skills/disk-cleanup/scripts/dclean/rules.py`                   | `Rule`, `ArtifactRule`, `TIERS`              |
| Project metadata       | `pyproject.toml`                                                | `[project]`, `[tool.pytest.ini_options]`        |
| Linter/formatter       | `ruff.toml`                                                     | Ruff rule selection, line length                |
| Type checker           | `ty.toml`                                                       | ty strictness                                   |
| Markdown linter        | `.config/rumdl.toml`                                            | `line-length`, `flavor`, disabled rules         |
| mise tasks             | `.config/mise/config.toml` + `.config/mise/conf.d/*.toml`       | `[tasks.dev]`, `[tasks.test]`, ...              |
| Copier answers         | `.copier-answers.yml`                                           | Template version + answers (regenerated)        |
| Pre-commit config      | `.pre-commit-config.yaml`                                       | Hook list                                       |
| MCP server config      | `.config/mise/conf.d/mcp.toml`                                  | `[tasks.add-mcp-servers]`, tool list            |
| Skills install task    | `.config/mise/conf.d/skills.toml`                               | `[tasks.add-skills]`, skill list                |

## Naming conventions

- **Repository name** (`project_slug`): kebab-case (`my-project`)
- **Python package** (`package_slug`): snake_case (`my_project`)
- **Layout**: `src/disk_cleaner_skill/`
- **Test files**: `test_<module>.py`
- **Archive stem**: the path under `skills/` joined with dashes (`writing/essay` ->
  `writing-essay`)
- **Template files** (in source template): `filename.ext.jinja` — the `.jinja`
  suffix is stripped on generation
