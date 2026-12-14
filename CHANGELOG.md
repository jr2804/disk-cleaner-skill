# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

Release tags (`vX.Y.Z`) are the version users pin with
`npx skills add <owner>/<repo>@vX.Y.Z`, so keep this file honest — an entry per
tag, newest first, and nothing under `Unreleased` that is already released.

## [Unreleased]

### Added

- Initial scaffold: skill validator, bundler, lean example skill under
  `skills/example/`, and the documentation set.
- `disk-cleanup` skill, a meta skill built from eight researched cleanup
  projects: `scan.py` measures every local drive (through the Everything index
  on Windows when available), sorts the findings into safe, rebuild, review,
  manual and system tiers and writes an approvable plan; `clean.py` executes
  approved ids only (dry-run by default, every target re-derived from the
  catalogue, review items go to the Trash); `debloat.py` inventories Windows
  apps, features, services and start-up entries; `report.py` renders an
  offline checklist; `toolcheck.py` reports installed tools and every install
  option. Nine references cover safety, Windows, de-bloating, developer
  artifacts, relocation, Linux, macOS, tools and credits.
- Package caches follow the environment variable of their tool (`UV_CACHE_DIR`,
  `PIP_CACHE_DIR`, `BUN_INSTALL`, `MISE_CACHE_DIR`, ...), so moved caches are
  found; added winget, Chocolatey, Scoop, mise, Poetry, Deno, Go build, NuGet
  HTTP, Corepack, Yarn Berry, node-gyp, Electron and pipx caches. Store app
  `LocalCache` folders moved to the manual tier because they can hold logins.
- `venvs.py` inventories Python environments by link mode (copied, hard-linked,
  symlinked) and re-links uv copies to hard links or, across volumes, symlinks.

### Changed

- Skill scripts install their shared `dclean` package from `skills/disk-cleanup/scripts`
  through PEP 723 metadata instead of writing `sys.path`; the repository tests and
  linters use the same editable package.

### Fixed

- Skill archives list their files in the same order on every platform: the
  bundle sorted `Path` objects, which Windows compares case-insensitively.

[unreleased]: https://github.com/jr2804/disk-cleaner-skill/compare
