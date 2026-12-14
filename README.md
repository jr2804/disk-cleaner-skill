# Disk Cleaner Skill

> A safety-first agent skill that reclaims disk space: scan the whole machine, sort
> what can go into risk tiers, and delete only what the user approves. Windows first,
> Linux and macOS supported.

<p align="center">
  <a href="#"><img alt="Python 3.13+" src="https://img.shields.io/badge/python-3.13%2B-3776ab?logo=python"></a>
  <a href="LICENSE"><img alt="License" src="https://img.shields.io/badge/license-MIT-green.svg"></a>
  <a href="https://skills.sh/b/jr2804/disk-cleaner-skill"><img alt="skills.sh" src="https://skills.sh/b/jr2804/disk-cleaner-skill"></a>
</p>

---

## The skill

[`skills/disk-cleanup/SKILL.md`](skills/disk-cleanup/SKILL.md) is the product. An agent
that loads it scans every local fixed volume, groups the findings by what losing them
costs, and touches nothing before the user has seen the item and approved it. Invoked
as `/disk-cleanup` it runs the full scan straight away.

| Tier      | Meaning                                                     | What the cleaner does                         |
| --------- | ----------------------------------------------------------- | --------------------------------------------- |
| `safe`    | regenerates by itself (temp files, logs)                    | deletes files older than the age window       |
| `rebuild` | safe, but costs a download or a build to get back           | uses the tool's own command where one exists  |
| `review`  | only the user can judge (downloads, VMs, models)            | needs `--allow-review`; moves to the Trash    |
| `manual`  | the owning application or tool removes it (Steam, Docker)   | prints the steps, executes nothing            |
| `system`  | operating-system change (hibernation file, component store) | prints the exact elevated command             |

The catalogue of known locations lives in one place,
[`scripts/dclean/rules.py`](skills/disk-cleanup/scripts/dclean/rules.py), and the
cleaner re-derives every target from it before acting, so a stale or edited plan
cannot widen a deletion. Paths follow each tool's own environment variable
(`UV_CACHE_DIR`, `PIP_CACHE_DIR`, `MISE_CACHE_DIR`, ...), so moved caches are still
found.

## Use it

```bash
npx skills add jr2804/disk-cleaner-skill --skill disk-cleanup   # install the skill
uv run scripts/scan.py                                          # full scan, from the skill directory
```

The six scripts are PEP 723 entry points that run with `uv`. Their shared helper
package `dclean` sits next to them in `scripts/` and is installed from there by the
script metadata, so a copied skill directory keeps working; no third-party
dependencies are pulled from an index.

| Script         | Purpose                                                        |
| -------------- | -------------------------------------------------------------- |
| `scan.py`      | measure the drives, sort into tiers, write the plan            |
| `clean.py`     | execute approved ids; dry-run unless `--execute`               |
| `venvs.py`     | Python environments by uv link mode; re-link copies            |
| `debloat.py`   | read-only inventory of Windows apps, features, services        |
| `report.py`    | render the plan as an offline HTML checklist                   |
| `toolcheck.py` | which tools are installed, and every way to install the rest   |

```bash
uv run scripts/scan.py                                  # writes ~/.disk-cleanup/scan.json
uv run scripts/clean.py --plan ~/.disk-cleanup/scan.json --ids win.user-temp
uv run scripts/clean.py --plan ~/.disk-cleanup/scan.json --ids win.user-temp --execute
uv run scripts/venvs.py --apply venv-001 --execute      # re-link one environment
```

`scan.py` uses the [Everything](https://www.voidtools.com/) index when `es.exe` is
available (seconds instead of minutes on large disks) and walks the folders
otherwise. Everything is optional: `winget install --id voidtools.Everything.Cli`.

## Safety

- Nothing is deleted, moved, disabled or stopped before the item was shown and
  approved. "Clean up my disk" is permission to scan.
- Protected locations are never offered: system trees, installed software,
  credentials and keys, every `.git`, cloud-sync folders, browser state, recovery
  data. The cleaner re-checks every path at delete time.
- Locked files are skipped, never forced; no process is killed to free space.
- Paths that need administrator rights are refused without elevation and handed over
  as one exact command.
- Every executed action is appended to `~/.disk-cleanup/actions.log.jsonl`; set
  `DISK_CLEANUP_STATE_DIR` to keep plans and logs elsewhere.

The full model, including the measurement traps that make numbers lie, is in
[`references/safety.md`](skills/disk-cleanup/references/safety.md).

## Documentation

Read the reference you need; each is one page.

- [safety](skills/disk-cleanup/references/safety.md): rules, tiers, protected list, verification
- [windows](skills/disk-cleanup/references/windows.md): categories, elevation, native commands, virtual disks
- [windows-debloat](skills/disk-cleanup/references/windows-debloat.md): Store apps, features, services, start-up
- [developers](skills/disk-cleanup/references/developers.md): build output, caches, models, containers, Git
- [venv-link-mode](skills/disk-cleanup/references/venv-link-mode.md): why a `.venv` costs less than it looks
- [relocation](skills/disk-cleanup/references/relocation.md): moving regrowing paths off the full drive
- [linux](skills/disk-cleanup/references/linux.md) and [macos](skills/disk-cleanup/references/macos.md): the other systems
- [tools](skills/disk-cleanup/references/tools.md): every tool with all install options
- [credits](skills/disk-cleanup/references/credits.md): the projects this skill was built from

## Requirements

To use the skill:

- [uv](https://docs.astral.sh/uv/) (it fetches Python 3.13 when the machine has none).
- Everything and WizTree are optional helpers; the native maintenance commands run
  only when their tool is installed.

To work on this repository:

- uv and [mise](https://mise.jdx.dev/), both mandatory; the repository is locked with
  uv and every task runs through mise.
- Python 3.13+ for the repository tooling.

## Quick start

```bash
git clone https://github.com/jr2804/disk-cleaner-skill.git
cd disk-cleaner-skill
mise dev        # uv sync -U --dev --all-extras --all-groups
mise all        # validate skills, test, lint, spell, format
```

`mise test` caches on `src/**` and `tests/**`: after editing a skill, run
`uv run pytest` directly so the skill tests run too.

## Repository layout

```text
disk-cleaner-skill/
├── skills/
│   ├── AGENTS.md               # authoring rules for agents
│   ├── disk-cleanup/           # the published skill
│   │   ├── SKILL.md
│   │   ├── scripts/            # scan, clean, venvs, debloat, report, toolcheck + dclean/
│   │   ├── references/
│   │   └── tests/              # repository-only, never shipped
│   └── example/                # working reference for a new skill
├── scripts/                    # validate_skills.py, bundle_skills.py, validate_skillsets.py, description_check.py, clean_artifacts.py
├── src/disk_cleaner_skill/     # repository tooling package and Cyclopts CLI
├── tests/                      # pytest suite, 100% coverage gate
├── .agents/                    # read-on-demand project docs (policies, files, history)
├── .config/mise/               # task definitions
├── skillsets.toml              # named skill sets served by skillsets-mcp
├── skill-check.config.json     # second-opinion linter configuration
└── pyproject.toml
```

## Releasing

- Releases are git tags (`vX.Y.Z`). The package version is derived from them; without
  a tag it is `0.0.0`.
- `mise run skills-bundle` writes `dist/<skill>-<version>.zip` (gitignored) as the
  reviewable release assets.
- Consumers pin a tag with `npx skills add jr2804/disk-cleaner-skill@vX.Y.Z` or serve
  the skillsets with `uvx skillsets-mcp install jr2804/disk-cleaner-skill`.
- `CHANGELOG.md` carries one entry per tag; nothing released stays under `Unreleased`.

## Tasks

`mise tasks` lists everything; these are the ones used day to day.

| Task | What it does |
|------|--------------|
| `mise dev` | install dependencies (`uv sync -U --dev --all-extras --all-groups`) |
| `mise test` | pytest with the 100% coverage gate |
| `mise all` | skills-validate, skills-check, skillsets-validate, test, lint, spell, format, format-md |
| `mise lint` | ruff |
| `mise typecheck` | ty |
| `mise spell` | codespell |
| `mise format` | pyreorder, ruff format, import sorting |
| `mise format-md` | rumdl over `src/`, `tests/` and the repository root |
| `mise clean` | remove build artifacts, coverage output and caches |
| `mise run skills-validate` | validate every `SKILL.md` (frontmatter, links, scripts, layout) |
| `mise run skills-validate-strict` | same, failing on warnings (CI) |
| `mise run skills-check` | second opinion from [skill-check](https://github.com/thedaviddias/skill-check): rules, 0-100 scores |
| `mise run skills-check-fix` | apply skill-check's safe automatic fixes |
| `mise run skills-check-security` | skill-check's security scan (downloads its scanner) |
| `mise run skills-description-check` | ask a calibrated model whether each description says when to use it (needs `TYPESAFE_API_KEY`) |
| `mise run skills-bundle` | build `dist/<skill>-<version>.zip` archives |
| `mise run skillsets-validate` | validate `skillsets.toml` offline (schema, local sources, include graph) |
| `mise run skillsets-validate-strict` | same, failing on warnings (CI) |
| `mise run skillsets-check` | resolve every skillset with `skillsets-mcp` (reads its cache, never the network) |

## CLI

```bash
uv run disk-cleaner-skill list-skills                 # one line per skill
uv run disk-cleaner-skill validate-skills --strict    # CI-grade validation
uv run disk-cleaner-skill bundle-skills -d dist       # build archives
uv run disk-cleaner-skill --version                   # or -v
uv run disk-cleaner-skill --install-completion        # shell completion
```

| Environment Variable | Description |
|----------------------|-------------|
| `DISK_CLEANER_SKILL_ROOT` | repository root to inspect |
| `DISK_CLEANER_SKILL_STRICT` | treat validation warnings as errors |
| `DISK_CLEANER_SKILL_DESTINATION` | output directory for bundles |

## Skillsets

`skillsets.toml` declares named sets of skill sources that
[skillsets-mcp](https://github.com/jr2804/skillsets-mcp) serves over MCP, so a host
reads the skills where they live instead of copying them into every project:

```toml
[skillsets.all]
title = "Disk Cleaner Skill"
description = "A safety-first agent skill that reclaims disk space on Windows, Linux and macOS"
sources = ["./skills"]
```

A source is a local path, a git shorthand (`owner/repo[/sub/dir][@ref]`), a URL or a
table (`{ path = "...", ref = "...", optional = true }`); a relative path resolves
against the directory of the file that declares it, and a skillset may `include`
other skillsets. A consumer installs them with
`uvx skillsets-mcp install jr2804/disk-cleaner-skill`.

The file belongs to this repository after the first render: `copier update` never
overwrites it. `mise run skillsets-validate` checks it offline,
`mise run skillsets-check` resolves it with `skillsets-mcp`.

## Authoring skills

Each skill is one directory: `SKILL.md` plus optional `scripts/`, `references/`,
`assets/` and lean `tests/` (repository-only, never shipped). Skills stay portable:
scripts carry PEP 723 inline metadata and never import the repository package.

```bash
cp -r skills/example skills/<your-skill-name>   # then rewrite it
```

- Authoring rules: [`skills/AGENTS.md`](skills/AGENTS.md)
- Project conventions for agents: [`AGENTS.md`](AGENTS.md)
- Layout, depth and unique-name rules are enforced by `skills-validate`; the
  repository package `disk_cleaner_skill` implements them, and
  [skill-check](https://github.com/thedaviddias/skill-check) runs next to it as an
  independent second opinion, configured in `skill-check.config.json`.

## Tech stack

| Layer | Tool | Purpose |
|-------|------|---------|
| Skills format | [Agent Skills](https://agentskills.io/specification) | portable `SKILL.md` + resources |
| Package manager | [uv](https://docs.astral.sh/uv/) | script runner, deterministic lockfile |
| Task runner | [mise](https://mise.jdx.dev/) | task graph, tool versions |
| Linter + formatter | [ruff](https://docs.astral.sh/ruff/) | single-binary code quality |
| Import + definition order | [pyreorder](https://github.com/jr2804/pyreorder) | stable module layout |
| Type checker | [ty](https://github.com/google/ty) | strict type checking |
| Markdown | [rumdl](https://github.com/rvben/rumdl) | lint and format the docs |
| Testing | [pytest](https://pytest.org/) | 100% coverage gate |
| CLI | [Cyclopts](https://cyclopts.readthedocs.io/) | typed commands + completion |
| Skillsets | [skillsets-mcp](https://github.com/jr2804/skillsets-mcp) | named skill sets served over MCP |
| Spell check | [codespell](https://github.com/codespell-project/codespell) | code and doc spelling |
| Versioning | [uv-dynamic-versioning](https://github.com/ninoseki/uv-dynamic-versioning) | git tag based versions |
| Hooks | [pre-commit](https://pre-commit.com/) | automated quality gate |

## Credits

The rules, tiers, paths and commands were collected from eight existing cleanup
projects and the documentation of the tools they use; each contribution is listed in
[`references/credits.md`](skills/disk-cleanup/references/credits.md).

## License

MIT — see [LICENSE](LICENSE) for details.

---

Scaffolded from [copier-skill-project](https://github.com/jr2804/copier-skill-project);
the `disk-cleanup` skill and its references are hand-written.
