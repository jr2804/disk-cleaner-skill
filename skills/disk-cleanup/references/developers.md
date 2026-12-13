# Developer artifacts and caches

On developer machines the real space is in build output, dependency folders, package caches,
container images and downloaded models, not in temp files. All of them are rebuildable; none
of them is free to rebuild. Say the price for every proposal.

## A name is a hint, a manifest is proof

`scan.py` finds these directories by name, through the Everything index on Windows or during the
folder walk elsewhere. The tier depends on what sits next to the directory:

| directory                                                         | proof next to it            | tier     | rebuild                                       |
| ----------------------------------------------------------------- | --------------------------- | -------- | --------------------------------------------- |
| `node_modules`                                                    | `package.json` and a lockfile | rebuild | `npm ci`, `pnpm install --frozen-lockfile`, `yarn install --frozen-lockfile` |
| `.venv`, `venv`                                                   | `pyproject.toml`, `requirements.txt`, `uv.lock`, `Pipfile` | rebuild | `uv sync`, or `python -m venv .venv` and the install command |
| `target`                                                          | `Cargo.toml`                | review   | `cargo build`; only `target\debug` is surely disposable |
| `build`, `dist`, `out`, `release`, `artifacts`, `.next`, `.nuxt`, `.turbo`, `.output`, `.parcel-cache`, `.vite`, `.svelte-kit`, `coverage`, `.gradle`, `.vs`, `Pods`, `.dart_tool`, `DerivedData`, `zig-cache`, `cmake-build-*` | none needed | review | the project's own build command |
| `__pycache__`, `.pytest_cache`, `.mypy_cache`, `.ruff_cache`, `.tox`, `.nox`, `.ipynb_checkpoints`, `.hypothesis` | none needed | safe | automatic |

Without the proof the directory is `review` and the table says "no manifest". Do not make the
user decide whether a project is still used when only its dependencies can go: remove the
rebuildable part, keep source, lockfiles and deliverables.

## Folders that look like projects but are installations

- `node_modules` directly under a home directory, under a tool directory, or with no lockfile
  is usually a global or tool installation: the npm prefix, bun's global folder, an agent's
  bundled dependencies, nvm's copy of npm itself. Deleting it breaks the tool.
- `target` is not always Rust. Maven, Bazel and notebooks use the name too.
- `build` and `dist` can hold releases, installers or signed binaries.
- A `.venv` inside a cache directory (uv sdist cache, CI workspace) belongs to the cache.

Evidence before a recommendation: look at the parent directory, the lockfile, the last change
date and whether a process is using it. `clean.py` skips a directory that changed within the
age window and names the programs to close first.

## Where package caches really are

The catalogue follows the tool's own environment variable and falls back to the
documented default, so a cache that was moved to another drive is still found.
Run `scan.py --rules` for the ids; the resolved paths are in the plan file.

| cache                 | variable                                                     | Windows default                                   |
| --------------------- | ------------------------------------------------------------ | ------------------------------------------------- |
| uv                    | `UV_CACHE_DIR`                                               | `%LOCALAPPDATA%\uv\cache`                         |
| pip                   | `PIP_CACHE_DIR`                                              | `%LOCALAPPDATA%\pip\cache`                        |
| npm, npx              | `npm_config_cache`                                           | `%LOCALAPPDATA%\npm-cache`                        |
| bun                   | `BUN_INSTALL_CACHE_DIR`, `BUN_INSTALL`                       | `%USERPROFILE%\.bun\install\cache`                |
| mise                  | `MISE_CACHE_DIR`, `MISE_DATA_DIR` (`mise cache dir`)        | `%LOCALAPPDATA%\mise`                             |
| Go                    | `GOCACHE`, `GOMODCACHE`, `GOPATH`                            | `%LOCALAPPDATA%\go-build`, `%USERPROFILE%\go`     |
| NuGet                 | `NUGET_PACKAGES`                                             | `%USERPROFILE%\.nuget\packages`                   |
| Gradle                | `GRADLE_USER_HOME`                                           | `%USERPROFILE%\.gradle`                           |
| Cargo, Rust           | `CARGO_HOME`, `RUSTUP_HOME`                                  | `%USERPROFILE%\.cargo`, `.rustup`                 |
| Hugging Face, Torch   | `HF_HOME`, `TORCH_HOME`, `XDG_CACHE_HOME`                    | `%USERPROFILE%\.cache\huggingface`, `.cache\torch`|
| Playwright, Cypress   | `PLAYWRIGHT_BROWSERS_PATH`, `CYPRESS_CACHE_FOLDER`           | `%LOCALAPPDATA%\ms-playwright`, `\Cypress\Cache`  |
| Poetry, Corepack, Deno| `POETRY_CACHE_DIR`, `COREPACK_HOME`, `DENO_DIR`              | `%LOCALAPPDATA%\pypoetry\Cache`, `\node\corepack`, `\deno` |

Installers keep their downloads in temp folders: winget in
`%LOCALAPPDATA%\Temp\WinGet`, Chocolatey in `%TEMP%\chocolatey`, Scoop in
`%USERPROFILE%\scoop\cache`. Package managers prune rather than delete: `uv cache
prune`, `npm cache verify`, `pnpm store prune`, `go clean -modcache` and `go clean
-cache`, `mise cache prune`, `deno clean`, `scoop cache rm *`. `uv cache clean`
is the blunt one: it breaks symlinked environments (see
[venv-link-mode.md](venv-link-mode.md)).

One trap with a familiar name: `LocalCache` of a Store app is not always a
cache. Teams and the new Outlook keep their whole web profile there, logins
included. The catalogue leaves those folders to a per-app review.

## Per ecosystem

- **Node**: `npm cache verify` garbage-collects, `npm cache clean --force` empties everything,
  `pnpm store prune`, `npx rimraf <folder>` and `npx npkill` for interactive clean-up.
  Mention that a cleared cache makes the next install hit the network.
- **Python**: `uv cache prune` keeps what is still referenced, `uv cache clean` empties it,
  `pip cache purge`. `uv cache dir` and `pip cache dir` print the real location.
- **Rust**: `target\release` may hold final binaries; `cargo clean` removes the whole target
  folder. `~/.cargo/registry` is a cache, `~/.rustup` holds the toolchains.
- **Go**: `go clean -modcache` is the supported way; the module cache is read-only.
- **.NET**: `dotnet nuget locals all --list` then `--clear`; `bin` and `obj` are rebuildable.
- **Java**: Gradle caches and wrapper distributions, the Maven repository. Never delete
  `~/.gradle/gradle.properties`: it can hold signing keys.
- **Dart and Flutter**: `~/.pub-cache` also holds globally activated packages; list them with
  `dart pub global list` and re-activate after a wipe. CocoaPods `Pods` is rebuildable.
- **Android**: emulator images (`~/.android/avd`) keep installed apps and snapshots; the SDK's
  NDK versions are large, check which one the projects request.

## Models and datasets

Hugging Face (`~/.cache/huggingface`), PyTorch (`~/.cache/torch`), Ollama (`~/.ollama/models`)
and LM Studio (`~/.lmstudio/models`) store gigabytes. They re-download, which costs bandwidth
and sometimes a login or an acceptance click, so they are `review` when the tool treats them as
a library and `rebuild` when it is a plain cache. Ollama prunes properly with `ollama rm <model>`.
Moving them to another drive is usually the better answer (see [relocation.md](relocation.md)).

## Containers and virtual machines

- Docker: `docker system df` shows reclaimable space; then `docker builder prune`,
  `docker image prune`, `docker container prune`, and `docker system prune` only with approval.
  `--volumes` and `-a` drop data and images the user may depend on. Docker data is `manual`.
- WSL: the `ext4.vhdx` files only shrink when compacted (see [windows.md](windows.md)).
- Virtual machine disks (`*.vmdk`, `*.qcow2`, `*.vdi`, `*.vhdx`, Parallels, UTM, VirtualBox
  folders) are the machine itself. `review`, never while the VM runs.

## Git

Never delete `.git`. `git gc`, `git repack` and `git worktree prune` shrink a repository the
supported way. Remove a worktree with `git worktree remove <path>`; when it refuses because of
modified or untracked files, stop and report. `--force` discards that work and needs an explicit
approval. Stale branches are not space: leave them to the user.

## IDE state

Separate generated indexes (safe to rebuild) from local history, settings, plugins and
conversation databases of AI assistants. Clearing an index means a long first start; clearing
history loses work.

## Old copies and duplicates

Old checkouts, extracted archives next to their zip, repeated backups and "Copy of" files are
common and easy to over-count. Verify before proposing (see [safety.md](safety.md)), choose
the survivor by what references it, and prefer the Trash.
