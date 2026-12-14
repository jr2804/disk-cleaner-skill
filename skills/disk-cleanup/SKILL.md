---
name: disk-cleanup
description: Free disk space by scanning the whole machine and deleting only what the user approves. Use when asked to free disk space, clean a drive, remove temp files or caches, de-bloat Windows, find what is eating storage, or when a build, install or update fails for lack of space. Windows first, with or without elevation; Linux and macOS supported.
license: MIT
compatibility: Windows 10/11, Linux, macOS. Needs uv (downloads Python 3.13); Everything (voidtools) optional.
---

# Disk cleanup

Scan first, show the list, delete only what the user approved, then prove the result.
"Clean up my disk" is permission to scan, not to delete. Nothing is removed before the user has
seen the item and said yes to it.

## Slash command: full scan

Invoked as `/disk-cleanup` without arguments, or whenever the user wants space back, run the
full scan at once. It is read-only apart from the plan file it writes.

```bash
uv run scripts/scan.py
```

Measures every local fixed volume, finds build and dependency folders, lists the largest
folders and files, writes `~/.disk-cleanup/scan.json` and prints the overview. On Windows with
Everything installed this takes seconds; otherwise the folder walk takes minutes on large disks.

Then:

1. Present the overview (below).

2. Ask which item ids to approve. Dry-run exactly those, then execute:

   ```bash
   uv run scripts/clean.py --plan ~/.disk-cleanup/scan.json --ids <id> <id>
   uv run scripts/clean.py --plan ~/.disk-cleanup/scan.json --ids <id> <id> --execute
   ```

3. Report free space before and after, what will rebuild, what was refused or left undone.

Arguments narrow the scope: a drive (`D:`) becomes `--drives D:`, a folder becomes
`scan.py --tree <folder>` and `scan.py --big-files <folder>`, "de-bloat" or "Windows features"
leads to `debloat.py`, "which tools" to `toolcheck.py`, "why is this `.venv`
so large" to `venvs.py`.

## Scripts

Run every script with `uv run` from this skill directory. Each is a PEP 723 entry
point; the shared `dclean` helper package sits in `scripts/` and is installed from
there by the metadata, so no third-party download is needed.

| script         | purpose                                                   | never                                                      |
| -------------- | --------------------------------------------------------- | ---------------------------------------------------------- |
| `scan.py`      | measure, classify by tier, write the plan                 | deletes or changes anything but its own plan file           |
| `clean.py`     | execute approved ids; dry-run unless `--execute`          | deletes protected paths, widens the catalogue, kills apps   |
| `venvs.py`     | Python environments by link mode; re-link uv copies       | changes anything without `--apply <id> --execute`           |
| `debloat.py`   | inventory Windows apps, features, services, start-up       | removes, disables or stops anything                        |
| `report.py`    | render the plan as an offline HTML checklist              | makes requests, stores choices, deletes                    |
| `toolcheck.py` | report installed tools and install options                 | installs without `--install <tool> --yes`                   |

Useful scan options: `--drives C: D:`, `--min-age-days N` (default 7), `--rows N` (table rows per
tier), `--no-everything`, `--max-seconds N`, `--rules` (print the catalogue), `--json`.

## Tiers

| tier      | meaning                                             | `clean.py`                                   |
| --------- | --------------------------------------------------- | -------------------------------------------- |
| `safe`    | regenerates by itself                               | deletes files older than the age window       |
| `rebuild` | safe, but costs time or bandwidth to get back       | native command when the rule has one          |
| `review`  | only the user can judge                             | needs `--allow-review`; moves to the Trash    |
| `manual`  | the owning application or tool removes it           | prints the steps, executes nothing            |
| `system`  | operating-system change, elevation required         | prints the exact command, executes nothing    |

Items found by name (`node_modules`, `.venv`, `target`, `build`, ...) get ids like `art-012`.
They are `rebuild` only when a manifest next to them proves it; otherwise `review`.

## Elevation (Windows)

- Without administrator rights the scan still measures everything in the user profile and
  marks system items as "size unknown without elevation". Say so.

- To complete the picture, hand the user one command for an elevated shell and wait:

  ```powershell
  sudo uv run <skill>\scripts\scan.py                                   # Windows 11 24H2+, when sudo is enabled
  Start-Process pwsh -Verb RunAs -ArgumentList '-NoExit', '-Command', 'uv run <skill>\scripts\scan.py'
  ```

- `clean.py` run without elevation refuses administrator items and prints the exact command to
  run elevated. Never take ownership, change permissions, stop services or kill processes to
  reach a path.

- Linux and macOS behave the same with `sudo`: hand over the command, never work around it.

## Presenting the overview

1. Lead with the volumes and the eligible totals per tier, then the item table: id, tier, size,
   what it is, what it costs. Translate jargon into everyday language.
2. Add the largest folders and files for anything the catalogue does not know. Drill down with
   `scan.py --tree <folder>` before guessing what a big unknown folder is.
3. State the caveats the scan printed: partial measurements, unreadable folders, index sizes,
   apps that should be closed first.
4. Ask with multiple choice, one question per decision group: `safe`, then `rebuild`, then
   single `review` items. If a choice UI exists, use it; otherwise a numbered list.
5. "Whatever you think" means `safe` only, then ask again. A question about an item is not
   approval. An exclusion holds for the whole session.

Optional: `uv run scripts/report.py --plan ~/.disk-cleanup/scan.json --out report.html` gives
the user a clickable checklist. The page cannot delete anything.

## Never

- Delete, move, disable or stop anything without approval of that exact item.
- Touch the locations in [references/safety.md](references/safety.md): system trees, installed
  software, credentials and keys, `.git`, cloud-sync folders, browser state, recovery data.
- Delete inside `WinSxS`, `C:\Windows\Installer` or `DriverStore`; use DISM, Disk Cleanup or
  Storage Sense.
- Run a system command (`powercfg /h off`, DISM, `vssadmin`, feature or app removal) itself:
  print it for the user.
- Extend an approval to parents, siblings or "similar" items, or act on something found later
  without asking.
- Quote an index size or an estimate as reclaimed space: report observed free space.

## References

Read the one you need, when you need it:

- [references/safety.md](references/safety.md): the rule, tiers, protected list, delete-time
  backstop, measurement traps, verification. Read before the first execution.
- [references/windows.md](references/windows.md): Windows categories, elevation, native
  commands, virtual disks, system stores.
- [references/windows-debloat.md](references/windows-debloat.md): judging Store apps, optional
  features, services, start-up entries; what not to do.
- [references/developers.md](references/developers.md): build output, dependencies, package
  caches, models, containers, Git, duplicates.
- [references/venv-link-mode.md](references/venv-link-mode.md): why a `.venv` costs less
  than it looks, and how to re-link copies.
- [references/relocation.md](references/relocation.md): moving regrowing paths off the full drive.
- [references/linux.md](references/linux.md) and [references/macos.md](references/macos.md):
  hotspots and playbooks for the other systems.
- [references/tools.md](references/tools.md): every tool, with all install options.
- [references/credits.md](references/credits.md): the projects and tools this skill is built on.
