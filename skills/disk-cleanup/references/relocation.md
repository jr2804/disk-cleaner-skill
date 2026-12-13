# Relocation: stop the disk from filling again

A path that regrows by itself is a boundary problem, not a one-time cleanup problem. After the
first round, propose moving the growers off the full drive instead of deleting them every week.

## Pressure summary

Name the state of the system drive before proposing anything. Thresholds that work for
developer machines; adjust them to the disk size:

| free space on the system drive | state        |
| ------------------------------ | ------------ |
| 80 GB or more                  | healthy      |
| below 80 GB                    | warning      |
| below 50 GB                    | high pressure|
| below 40 GB                    | hard floor: stop putting new work there |

## What may live where

| class                | examples                                                     | home                              |
| -------------------- | ------------------------------------------------------------ | --------------------------------- |
| core system          | `Windows`, `Program Files`, small profile settings           | system drive, leave it            |
| review               | `Downloads`, `Desktop`, `Documents`, ad-hoc archives         | system drive, but watch the size  |
| heavy and regrowing  | repositories, package caches, virtual environments, models   | another drive                     |

A workable split when a second drive exists: `D:\Dev` for repositories, `D:\Caches` for
package caches, `D:\AI` for models and datasets, `D:\Temp` for heavy temporary output.

## Move in this order

1. Model caches and datasets (largest, rarely latency-sensitive).
2. Repositories and worktrees.
3. Package manager caches.
4. Temp directories of heavy tooling.
5. Download staging.

## How to relocate

Prefer the setting of the tool, then an environment variable, then a junction or symlink.

| what              | variable or command                                                |
| ----------------- | ------------------------------------------------------------------ |
| temp              | `TEMP`, `TMP` (user variables; keep a local temp for small files)  |
| pip               | `PIP_CACHE_DIR`                                                    |
| uv                | `UV_CACHE_DIR`                                                     |
| npm, pnpm, yarn   | `npm config set cache <dir>`, `pnpm config set store-dir`, `yarn config set cache-folder` |
| NuGet             | `NUGET_PACKAGES`                                                   |
| Gradle, Maven     | `GRADLE_USER_HOME`, `localRepository` in `settings.xml`            |
| Cargo, Rust       | `CARGO_HOME`, `RUSTUP_HOME`                                        |
| Go                | `GOMODCACHE`, `GOPATH`                                             |
| Hugging Face, Torch, Ollama | `HF_HOME`, `TORCH_HOME`, `OLLAMA_MODELS`                  |
| VS Code extensions| `--extensions-dir`                                                 |
| Docker Desktop    | Settings > Resources > Disk image location                         |
| WSL               | `wsl --export` then `wsl --import <name> <dir> <file.tar> --version 2` |

Set user variables with `setx NAME value` on Windows (new processes only) or in the shell
profile elsewhere. Check the destination drive exists and has the space first.

## Junctions, the last resort

Use a junction only when the tool has no setting and the user asked for it, and only while the
tool is not running:

1. Find the real readers: config files, PATH, launchers, scripts.
2. Copy to the destination with a temporary name; verify size and hash.
3. Rename the original aside, create the link to the verified copy.
4. Run a real consumer through the original entry point, for example a package lookup with the
   network disabled.
5. Only then remove the rollback copy. Record both paths and how to reverse the change.

Never redirect a whole profile or a program tree, and keep existing links intact: some backup
and restore tools reject links or need the original directory.

## Closing the loop

After relocation, run a narrow scan again, confirm the grower no longer counts on the system
drive, and record the free-space floor to watch.
