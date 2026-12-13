# Virtual environments and uv link modes

uv installs packages from its cache into a `.venv` with a link mode. The mode
decides what an environment really costs, and it is not what a folder scan
reports.

| link mode                    | on disk                        | cost of an environment                              |
| ---------------------------- | ------------------------------ | --------------------------------------------------- |
| `hardlink` (Windows default) | hard links into the cache      | almost nothing on the same volume                   |
| `clone` (macOS, Linux)       | copy-on-write reflinks         | almost nothing                                      |
| `copy`                       | full copies                    | the full size of every package, per environment     |
| `symlink`                    | symbolic links into the cache  | almost nothing, across volumes too                 |

When the cache and the environment are on different volumes, uv cannot hard-link
and copies instead. An environment can also be a full copy on the same volume:
it was created while the cache lived elsewhere. Measured here in December 2026:
one environment held 4750 hard-linked files against 1072 copied ones, another
held 5728 copies and no links at all.

## What this means for a cleanup

- The size of a `.venv` in the scan is an upper bound. `scan.py` flags those
  items; `venvs.py` measures how much is really owned by the environment.
- Deleting an environment frees its copied files only (scripts, metadata,
  bytecode, editable installs). Hard-linked files stay with the cache.
- The same holds for other hard-linking tools: pnpm stores, Flatpak runtimes,
  Windows component store.

## `venvs.py`

```bash
uv run scripts/venvs.py                      # every environment, largest copies first
uv run scripts/venvs.py --root D:\Projects   # one tree only
uv run scripts/venvs.py --full                  # every file instead of a sample (slow)
uv run scripts/venvs.py --apply venv-003     # dry-run of the re-link
uv run scripts/venvs.py --apply venv-003 --execute
```

| verdict     | meaning                                                        | way out                                    |
| ----------- | -------------------------------------------------------------- | ------------------------------------------ |
| `efficient` | mostly hard links into the cache                               | none needed; deleting frees little         |
| `hardlink`  | copies although the cache is on the same volume                | re-link to hard links: no drawback         |
| `symlink`   | copies because the cache is on another volume                   | symlinks (see below) or move the cache     |
| `symlinked` | already symlinked                                              | never run `uv cache clean` on this machine |
| `foreign`   | copies from an environment uv did not make                      | delete it, or recreate it with uv          |
| `empty`     | no packages                                                    | delete if unused                           |

By default an environment of at least 50 MB is estimated from its largest files
that the Everything index knows (up to 1000 files of at least 64 KB, which carry
most of the bytes) and scaled with the index size. If the index knows no such
file, a spread of up to 1000 enumerated files is used instead. `--full` walks
every file. Without the index (Linux, macOS, no Everything) every file is walked
with a time budget per environment.

## Re-linking an existing environment

A plain re-sync does not change files that are already installed: `uv sync
--link-mode ...` audits and leaves the copies in place. The reinstall is needed.
Verified with uv 0.9.25: copies became hard links again on one volume and
symlinks across volumes, and a `--dry-run` first changed nothing.

```bash
uv sync --frozen --link-mode hardlink --reinstall   # same volume as the cache
uv sync --frozen --link-mode symlink --reinstall    # cache on another volume
```

`--frozen` needs a `uv.lock` next to the environment and keeps it unchanged.
`venvs.py --apply` checks that, runs the command in the project, measures again
and reports the copied bytes before and after.

To make a mode permanent for one project, set it in `pyproject.toml`
(`[tool.uv] link-mode = "symlink"`) or export `UV_LINK_MODE`.

## Symlinks: the caveats

The uv reference discourages symlink mode: the environment depends on the cache,
and clearing the cache removes the files underneath every symlinked
environment. On Windows, creating symbolic links needs Developer Mode or an
elevated shell. Before choosing symlinks for a cross-volume environment, prefer
the alternatives:

1. Put the cache on the volume where most environments live (`UV_CACHE_DIR`):
  hard links then work again and nothing depends on the cache.
2. Remove environments that are no longer used.
3. Only then symlinks, and with `uv cache prune` instead of `uv cache clean`.
