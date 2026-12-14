# Skill authoring rules (for agents)

Every directory here that holds a `SKILL.md` is one published skill:
`skills/<name>/SKILL.md` plus whatever it needs (`scripts/`, `references/`,
`assets/`). `skills/example/` is a complete, working reference — copy it for a
new skill, then rewrite it.

## Layout

- A skill lives directly under `skills/` (`skills/<name>/`) or in a category
  directory (`skills/<category>/<name>/`).
- A directory that holds a `SKILL.md` is one skill and shadows everything below
  it. Never nest a skill inside another skill.
- Keep a skill at most three levels below `skills/` (`skills/a/b/c/`): a deeper
  skill is invisible to `skillsets-mcp`, and the validator rejects it.
- The frontmatter `name` equals the leaf directory name (`essay`), never the
  category above it.
- Skill names are unique across the whole repository: `skills/essay/` and
  `skills/writing/essay/` may not share the name `essay`.

## Non-negotiables

- `name` in the frontmatter equals the leaf directory name: lowercase, digits
  and single dashes, at most 64 characters.
- Frontmatter uses the portable fields only: `name`, `description`, `license`,
  `allowed-tools`, `compatibility`, `metadata`. Anything else (for example
  Claude Code's `argument-hint`, `model`, `when_to_use`) breaks other clients.
- `description` says what the skill does **and** when to use it — it is the only
  text an agent sees before loading the skill.
- Keep `SKILL.md` under 500 lines. Move detail into `references/` and link it
  once, one level deep.
- No version fields at all: releases are git tags, frontmatter stays minimal.

## Skills are portable

A skill directory is copied out of this repository into another agent's home.
Nothing under `skills/` may import disk_cleaner_skill, read repository config, or
assume the project virtualenv exists.

- Python scripts: PEP 723 inline metadata + `uv run`, standard library first.
  Shared helpers ship as a package beside the scripts and are declared in the
  metadata (`dependencies` + `[tool.uv.sources]`), never imported via `sys.path`.
- Bundled assets stay small; installed skills are capped at 25 MiB / 1000 files.
- Tests live inside the skill (`tests/`) and stay **lean**: they run with the
  repository suite, but they never ship in the archives. Cover structure and
  entry points (`--help` answers), not behaviour you cannot assert cheaply.

## Workflow

1. Copy the example: `cp -r skills/example skills/<new-name>` — then rewrite
   its `SKILL.md`, scripts and tests. Never leave two skills sharing a name.
2. Write the instructions, then the scripts, then the lean tests.
3. `mise run skills-validate` — fix every error, prefer zero warnings.
4. `mise run skills-check` — an independent linter's opinion; fix what it
   reports unless you can say why the rule does not apply.
5. `mise run test`, then `mise run skills-bundle` and inspect the archive.
6. Update the README skill list if it names skills individually.
