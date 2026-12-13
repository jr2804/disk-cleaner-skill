---
name: example
description: Demonstrate this repository's skill layout (frontmatter, one portable script, lean tests). Use when checking how a skill directory is put together, or as the starting point to copy for a new skill.
---

# Example

This directory is a working example, not a placeholder to ship: copy it to a
new name, rewrite every file, then delete it once real skills exist.

```bash
cp -r skills/example skills/<your-skill-name>
```

## What is here

- `SKILL.md` — the only file an agent reads before deciding to use the skill.
  Frontmatter fields are limited to the portable set; `name` must equal the
  directory name.
- `scripts/example.py` — a portable PEP 723 script. Skills are copied out of
  this repository, so scripts never import the repository package.
- `tests/test_example.py` — lean tests that run with the repository suite.
  Keep them small: structure checks and entry-point smoke tests, nothing more.

## How to use it

1. Run the script the way an agent would: `uv run skills/example/scripts/example.py --name agent`
2. Validate the directory: `mise run skills-validate`
3. Bundle it: `mise run skills-bundle` (archives exclude `tests/`)

## Verification

`mise run test` collects `tests/` from this directory together with the
repository suite. A skill that ships scripts should answer `--help`; keep at
least that much tested.
