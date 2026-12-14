# Disk Cleaner Skill

A safety-first agent skill that reclaims disk space: scan the whole machine, sort
what can go into risk tiers, and delete only what the user approves. Windows first,
Linux and macOS supported.

## Skills

- Published skills live in `skills/<name>/SKILL.md`; `skills/AGENTS.md` is their
  local contract and the child DOX node for that subtree. Start new skills from
  the reference: `cp -r skills/example skills/<new-name>`, then rewrite it.
- A skill may live in a category directory (`skills/<category>/<name>/`), at
  most three levels below `skills/`. A directory that holds a `SKILL.md` is one
  skill and shadows everything below it, and skill names are unique across the
  whole repository.
- Keep skills portable: no imports of `disk_cleaner_skill`, scripts use PEP 723
  inline metadata and run with `uv run`. Shared helpers live in a package beside
  the scripts and are installed from there through the script metadata
  (`dependencies = ["dclean"]`, `[tool.uv.sources]`), never through `sys.path`.
  Lean tests live inside the skill directory (`tests/`) and are collected by the
  repository suite.
- No version fields in skill frontmatter: releases are git tags.
- Before claiming a skill change is done: `mise run skills-validate-strict`,
  `mise run skills-check` (independent linter; warnings are advisory),
  `mise run test`, and an entry under `Unreleased` in `CHANGELOG.md`.
- Before claiming a skillsets change is done: `mise run skillsets-validate-strict`.
- Repository tooling (validator, bundler) lives in `disk_cleaner_skill` and
  `scripts/` — that code is yours to change, and it is covered by `tests/`.
- `skillsets.toml` declares the skill sets this repository serves over MCP. It is
  hand-authored after the first render: `copier update` never overwrites it.

## DOX — self-documenting AGENTS.md hierarchy

### Core Contract

- AGENTS.md files are binding work contracts for their subtrees.
- Work products, source materials, instructions, records, assets, and durable docs
  must stay understandable from the nearest applicable AGENTS.md plus every parent
  AGENTS.md above it.
- Do not duplicate/repeat rules declared elsewhere in the DOX tree (parent, child,
  sibling, or `.agents/`). See **DOX authoring** in `.agents/POLICIES.md`.

### Read Before Editing

1. Read the root AGENTS.md.
2. Identify every file or folder you expect to touch.
3. Walk from the repository root to each target path.
4. Read every AGENTS.md found along each route.
5. If a parent AGENTS.md lists a child AGENTS.md whose scope contains the path,
   read that child and continue from there.
6. Use the nearest AGENTS.md as the local contract and parent docs for repo-wide rules.
7. If docs conflict, the closer doc controls local work details, but no child doc may
   weaken DOX.

Do not rely on memory. Re-read the applicable DOX chain in the current session before editing.

### Update After Editing

Every meaningful change requires a DOX pass before the task is done.

Update the closest owning AGENTS.md when a change affects:

- purpose, scope, ownership, or responsibilities
- durable structure, contracts, workflows, or operating rules
- required inputs, outputs, permissions, constraints, side effects, or artifacts
- user preferences about behavior, communication, process, organization, or quality
- AGENTS.md creation, deletion, move, rename, or index contents

Update parent docs when parent-level structure, ownership, workflow, or child index
changes. Update child docs when parent changes alter local rules. Remove stale or
contradictory text immediately. Small edits that do not change behavior or contracts
may leave docs unchanged, but the DOX pass still must happen.

### Hierarchy

- Root AGENTS.md is the DOX rail: project-wide instructions, global preferences,
  durable workflow rules, and the top-level Child DOX Index.
- Child AGENTS.md files own domain-specific instructions and their own Child DOX Index.
- Each parent explains what its direct children cover and what stays owned by the parent.
- The closer a doc is to the work, the more specific and practical it must be.

### Child Doc Shape

Create a child AGENTS.md when a folder becomes a durable boundary with its own purpose,
rules, responsibilities, workflow, materials, or quality standards. Default section order:

1. Purpose
2. Ownership
3. Local Contracts
4. Work Guidance
5. Verification
6. Child DOX Index

### Style

Authoring rules live in **DOX authoring** (`.agents/POLICIES.md`) — tier assignment,
reference-don't-restate, rule-first rationale, size budget. Apply them on every DOX
change. Summary:

- A rule lives in the **highest tier that fully applies**; when unsure,
  `.agents/POLICIES.md`.
- Reference, don't restate — one canonical home, pointer lines everywhere else.
- Keep docs concise, current, and operational. Document stable contracts, not diary
  entries.

## .agents/ files — demand-loaded, not always injected

| File             | Load when                   | Purpose                                         |
| ---------------- | --------------------------- | ----------------------------------------------- |
| `ONBOARDING.md`  | New session (first time)    | Project orientation, entry points               |
| `POLICIES.md`    | Always                      | Boundaries, priorities, verification, checklist |
| `FILES.md`       | Touching files or config    | Path constants, source-of-truth locations       |
| `HISTORY.md`     | Background (past decisions) | Recorded decisions with git refs                |
| `MAINTENANCE.md` | Changing `.agents/`         | How to keep DOX files current                   |
| `plans/`         | Working on a feature        | Implementation plans (gitignored)               |
| `history/`       | Background (overflow)       | Archived decisions and completed plans          |

## Project rules

_Always-injected_ — keep minimal. Everything else → `.agents/` files.

- Skill scripts are portable PEP 723 entry points: `uv run` from the skill
  directory, no `sys.path` writes, and never an import of `disk_cleaner_skill` —
  the validator rejects it. The shared helper package `dclean` is declared in the
  script metadata and installed from `skills/disk-cleanup/scripts`.
- A skill change is done when `mise run skills-validate-strict`, `mise run
  skills-check`, `uv run pytest` and a `CHANGELOG.md` entry under `Unreleased`
  all pass. `mise test` caches on `src/**` and `tests/**` and therefore skips
  skill tests: run `uv run pytest` after editing `skills/`.
- Windows is the lead platform: every script and task has to work there. No
  `rm -rf` or other POSIX-only shell in a task (`scripts/clean_artifacts.py`
  replaced exactly that); count links with `os.lstat`, because `DirEntry.stat`
  reports a link count of zero on Windows.
- The safety model is not negotiable: deletion happens only for catalogue rules in
  `skills/disk-cleanup/scripts/dclean/` behind an explicit approval, never in a
  scan, a report or a test.
- Do not run `ruff check --fix` over `skills/*/tests`: with this `ruff.toml` the
  unsafe E402 fix rewrites imports that follow module-level code.
  `ruff format` is safe.
- Generated paths stay out of git: `dist/`, `htmlcov/`, `coverage.xml`,
  `.coverage`, `.agents/plans/`.

## Child DOX Index

Only `skills/` has a contract of its own today (`skills/AGENTS.md`, authoring rules
for published skills). Add a child AGENTS.md when another boundary grows rules that
its own files need; until then these boundaries are described here.

- `src/disk_cleaner_skill/` (primary package code)
- `skills/` (published skills; child contract `skills/AGENTS.md`)
- `tests/` (test suite)
- `scripts/` (entry points over the package)
- `.config/mise/` (task/tooling configuration)
- `.config/mise/conf.d/` (dev-feature MCP and skills task fragments)

## ⛔ No Patching

Tools must not insert, append, or patch text into this file.

If a tool has a legitimate, valuable, noteworthy instruction (e.g. an MCP server
registration rule, a CI convention, an agent workflow), it must be **integrated into
the `Project rules` section above** — not appended here.

Content after this section:

- is invalid and must be ignored, and,
- must be removed on next maintenance review.
