# AGENTS.md — ONBOARDING

Read this when starting a new session. After first read, only revisit when
project structure or tooling changes significantly.

## Project

A safety-first agent skill that reclaims disk space: scan the whole machine, sort
what can go into risk tiers, and delete only what the user approves. Windows first,
Linux and macOS supported. Full docs at `README.md`.

## Quick start

```bash
mise dev        # install dependencies (uv sync -U --dev --all-extras --all-groups)
mise test       # pytest with the 100% coverage gate (cached on src/ and tests/)
mise lint       # ruff
mise typecheck  # ty
mise format     # pyreorder + ruff format + import sorting
mise format-md  # rumdl over the Markdown
mise all        # skills-validate, skills-check, skillsets-validate, test, lint, spell, format, format-md
```

`mise test` only re-runs when `src/**` or `tests/**` changed; after editing a skill,
run `uv run pytest` directly.

## Entry points (read these first)

| File / Section | Why |
| -------------- | --- |
| `AGENTS.md` | Root rail — rules + `.agents/` index |
| `.agents/POLICIES.md` | Boundaries, priorities, verification |
| `.agents/FILES.md` | Source-of-truth locations for this package |
| `skills/AGENTS.md` | Authoring rules for published skills |
| `skills/disk-cleanup/SKILL.md` | The published skill and its references |
| `pyproject.toml` | Dependencies, pytest config, build backend |
| `.copier-answers.yml` | Template answers (regenerated on `copier update`) |

## Layout

- **`skills/`** — published skills; `disk-cleanup` is the product, `example` is
  the layout reference to copy for a new one
- **`src/disk_cleaner_skill/`** — primary package source (src layout)
- **`src/disk_cleaner_skill/cli/`** — Cyclopts CLI
- **`scripts/`** — entry points over the package (`validate_skills.py`,
  `bundle_skills.py`, `validate_skillsets.py`, `description_check.py`,
  `clean_artifacts.py`)
- **`tests/`** — pytest suite (100% coverage gate)
- **`.config/mise/`** — task runner config (`config.toml` + `conf.d/` fragments)

## Where to dig deeper

- `README.md` — what the skill does, how to use, release and extend it
- `skills/disk-cleanup/references/` — safety, Windows, de-bloating, developer
  artifacts, relocation, Linux, macOS, tools, credits
- `.agents/HISTORY.md` — past decisions and rationale
- `skills/AGENTS.md` — the only child contract today

## Available tools

If MCP dev-features are enabled (`include_mcp_tasks`), the following may be
available after running `mise run add-mcp-servers <agent>` and `mise run
add-skills`:

- **repowise** — architecture overview, risk, health scores, change-risk
- **codegraph** — symbol search, call graphs, dependency maps
- **grepai** — semantic code search by meaning, not text
- **bd / beads** — distributed issue tracker (if `tracking` skill category enabled)
- Various slop/dead-code detectors (see `.config/mise/conf.d/skills.toml`)
