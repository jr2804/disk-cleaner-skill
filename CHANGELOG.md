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

### Fixed

- Skill archives list their files in the same order on every platform: the
  bundle sorted `Path` objects, which Windows compares case-insensitively.

[unreleased]: https://github.com/jr2804/disk-cleaner-skill/compare
