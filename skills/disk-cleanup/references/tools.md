# Tools reference

## Order of preference

1. **Already installed system-wide: use it.** `uv run scripts/toolcheck.py` reports what is on
   `PATH`; `--all` lists the rest with their install options. A tool that is already there wins.
2. **mise** (`mise use -g <backend>:<name>`) when mise is installed and the registry carries the
   tool. mise also owns the language backends that the other options need: `python`, `node`
   (npm, npx), `bun` (bunx), `uv` (uvx), `go`, `rust` (cargo), and release backends such as
   `aqua:`, `github:`, `cargo:`, `npm:`, `pypi:`, `vfox:`.
3. **A package manager that is already on the machine**: `uv tool install` or `uvx`, `bun` /
   `bunx`, `npm` / `npx`, `go install`, `cargo install`.
4. **Other options**: the system package manager (`winget`, `scoop`, `choco`, `brew`, `apt`,
   `dnf`, `pacman`) or a portable download from the vendor.

Rules: detect, never assume (`Get-Command`, `shutil.which`, `--version`); do not pin versions in
instructions; run `--help` before using an unfamiliar flag. Package ids below were verified on
2026-12-13 with `winget search`, `mise registry`, the Scoop and Chocolatey registries,
crates.io, the Go module proxy and the npm registry.

## Disk usage analysers

| tool             | use                                               | mise                            | uv / uvx | bun / npm | go                                             | cargo             | winget / scoop / choco                               | brew / apt / dnf / pacman                     | other                          |
| ---------------- | ------------------------------------------------- | ------------------------------- | -------- | --------- | ---------------------------------------------- | ----------------- | ---------------------------------------------------- | --------------------------------------------- | ------------------------------ |
| `everything`     | index-based file search (`es.exe`), Windows       | –                               | –        | –         | –                                              | –                 | `voidtools.Everything.Cli` / `everything-cli` / `es` | –                                              | voidtools.com                  |
| `wiztree`        | Windows analyser with CSV export                  | –                               | –        | –         | –                                              | –                 | `AntibodySoftware.WizTree` / – / –                   | –                                              | portable zip from diskanalyzer.com |
| `treesize-free`  | Windows analyser, graphical tree                  | –                               | –        | –         | –                                              | –                 | `JAMSoftware.TreeSize.Free` / – / –                  | –                                              | jam-software.com               |
| `windirstat`     | Windows analyser, treemap                         | –                               | –        | –         | –                                              | –                 | `WinDirStat.WinDirStat` / – / –                      | –                                              | windirstat.net                 |
| `ncdu`           | ncurses usage browser                             | –                               | –        | –         | –                                              | –                 | –                                                    | `ncdu` everywhere                             | –                              |
| `gdu`            | fast TUI analyser                                 | `aqua:dundee/gdu`               | –        | –         | `go install github.com/dundee/gdu/v5/cmd/gdu@latest` | –          | `dundee.gdu` / `gdu` / –                             | `gdu` everywhere                               | github.com/dundee/gdu           |
| `dust`           | `du` with a tree view                             | `aqua:bootandy/dust`             | –        | –         | –                                              | `cargo install du-dust` | `bootandy.dust` / `dust` / –                  | `dust` / `du-dust` (apt, dnf) / `dust`       | github.com/bootandy/dust        |
| `duf`            | usage and free space overview                     | `aqua:muesli/duf`                | –        | –         | `go install github.com/muesli/duf@latest`       | –                 | `muesli.duf` / `duf` / –                             | `duf` everywhere                               | github.com/muesli/duf           |
| `dua`            | parallel analyser                                  | `aqua:Byron/dua-cli`             | –        | –         | –                                              | `cargo install dua-cli` | – / – / –                                      | `dua-cli` (brew)                              | github.com/Byron/dua            |
| `diskonaut`      | terminal navigator                                 | –                               | –        | –         | –                                              | `cargo install diskonaut` | – / – / –                                 | `diskonaut` (brew)                            | –                              |
| `erdtree`        | tree with sizes, respects `.gitignore`            | –                               | –        | –         | –                                              | `cargo install erdtree` | – / – / –                                     | `erdtree` (brew)                              | –                              |
| `broot`          | interactive folder browser                        | `github:canop/broot`            | –        | –         | –                                              | `cargo install broot` | – / – / –                                       | `broot` everywhere                             | dystroy.org/broot               |
| `7zip`           | archives                                          | `aqua:ip7z/7zip`, `github:ip7z/7zip` | –   | –         | –                                              | –                 | `7zip.7zip` / `7zip` / `7zip`                        | `p7zip` / `p7zip-full` / `p7zip` / `p7zip`    | –                              |

Built in and always available: `du`, `df`, `find`, `sort` on Linux and macOS; PowerShell
`Get-ChildItem` on Windows. The scripts of this skill need none of the tools above.

## Cleaners

| tool        | use                                                   | winget / scoop / choco                              | brew / apt / dnf / pacman | other                                   |
| ----------- | ----------------------------------------------------- | --------------------------------------------------- | ------------------------- | --------------------------------------- |
| `bleachbit` | cross-platform cleaner with its own rule set          | `BleachBit.BleachBit` / – / `bleachbit`              | `bleachbit` everywhere    | bleachbit.org                           |
| `dismpp`    | DISM++ front end for component store and updates      | `ChuyuTeam.DISM++` / – / –                          | –                         | github.com/Chuyu-Team/Dism-Multi-language |
| Windows     | `cleanmgr` (Disk Cleanup), `Dism.exe`, `vssadmin`, `powercfg`, `pnputil`, Storage Sense | built in | – | see [windows.md](windows.md) |

## Runtimes and package managers

These run the native maintenance commands and the helper tools.

| tool        | use                                   | mise                                   | winget / scoop / choco                               | brew / apt / dnf / pacman                              | other                  |
| ----------- | ------------------------------------- | -------------------------------------- | ---------------------------------------------------- | ------------------------------------------------------ | ---------------------- |
| `python`    | runs the scripts (uv fetches it)      | `python`                               | `Python.Python.3.13` / `python` / –                   | `python` (brew) / `python3` / `python3` / `python`     | python.org             |
| `uv`        | runs the PEP 723 scripts, `uvx`       | `aqua:astral-sh/uv`, `pypi:uv`         | `astral-sh.uv` / `uv` / –                             | `uv` everywhere                                         | docs.astral.sh/uv      |
| `bun`       | JavaScript runtime, `bunx`            | `bun`                                  | `Oven-sh.Bun` / `bun` / –                             | –                                                       | bun.sh                 |
| `node`      | Node.js with `npm` and `npx`          | `node`                                 | `OpenJS.NodeJS` / `nodejs` / `nodejs`                 | `node` / `nodejs npm` / `nodejs` / `nodejs`             | nodejs.org             |
| `pnpm`      | `pnpm store prune`                    | `aqua:pnpm/pnpm`, `npm:pnpm`           | `pnpm.pnpm` / `pnpm` / –                              | `pnpm` (brew)                                           | –                      |
| `yarn`      | Yarn                                  | `npm:@yarnpkg/cli-dist`               | `Yarn.Yarn` / `yarn` / –                              | `yarn` (brew)                                           | –                      |
| `go`        | Go toolchain, `go clean -modcache`    | `go`                                   | `GoLang.Go` / `go` / –                                | `go` / `golang-go` / `golang` / `go`                    | go.dev                 |
| `rust`      | Rust with Cargo                       | `rust`                                 | `Rustlang.Rustup` / `rustup` / –                      | `rust` / `cargo` / `cargo` / `cargo`                    | rustup.rs              |
| `powershell`| PowerShell 7 (`pwsh`)                 | `aqua:PowerShell/PowerShell`           | `Microsoft.PowerShell` / `pwsh` / `powershell-core`   | `powershell` (brew)                                    | Windows PowerShell 5.1 is built in |
| `docker`    | `docker system df`, prune             | –                                      | `Docker.DockerDesktop` / – / –                        | `docker` / `docker.io` / `docker` / `docker`            | –                      |
| `wsl`       | WSL distributions and VHDX            | –                                      | `Microsoft.WSL` / – / –                               | –                                                       | built into Windows 10/11 |

## Helpers

| tool       | use                                   | mise                     | uv / uvx                              | bun / npm          | go                       | cargo                   | winget / scoop / choco                                      | brew / apt / dnf / pacman                               |
| ---------- | ------------------------------------- | ------------------------ | ------------------------------------- | ------------------ | ------------------------ | ----------------------- | ------------------------------------------------------------ | ------------------------------------------------------- |
| `mise`     | tool version manager, task runner     | –                        | –                                     | –                  | –                        | –                       | `jdx.mise` / – / –                                           | `mise` (brew)                                            |
| `ripgrep`  | fast recursive search                 | `aqua:BurntSushi/ripgrep` | –                                    | –                  | –                        | `cargo install ripgrep` | `BurntSushi.ripgrep.MSVC` / `ripgrep` / `ripgrep`           | `ripgrep` everywhere                                     |
| `fd`       | fast file finder                      | `aqua:sharkdp/fd`        | –                                     | –                  | –                        | `cargo install fd-find` | `sharkdp.fd` / `fd` / –                                      | `fd` / `fd-find` / `fd-find` / `fd`                     |
| `jq`       | JSON processor for plan files         | `aqua:jqlang/jq`         | –                                     | –                  | `go install github.com/jqlang/jq@latest` | –          | `jqlang.jq` / `jq` / `jq`                                   | `jq` everywhere                                          |
| `git`      | `git gc`, worktrees                   | –                        | –                                     | –                  | –                        | –                       | `Git.Git` / `git` / –                                        | `git` everywhere                                         |
| `gh`       | GitHub CLI                            | `aqua:cli/cli`           | –                                     | –                  | –                        | –                       | `GitHub.cli` / `gh` / –                                      | `gh` / `gh` / `gh` / `github-cli`                       |
| `rimraf`   | cross-platform recursive delete       | –                        | –                                     | `bunx rimraf`, `npx rimraf` | –               | –                       | –                                                            | –                                                        |
| `npkill`   | interactive `node_modules` cleaner    | –                        | –                                     | `bunx npkill`, `npx npkill` | –               | –                       | –                                                            | –                                                        |
| `smartctl` | drive health (SMART)                  | –                        | –                                     | –                  | –                        | –                       | `smartmontools.smartmontools` / `smartmontools` / `smartmontools` | `smartmontools` everywhere                       |
| `crystaldiskinfo` | drive health, graphical         | –                        | –                                     | –                  | –                        | –                       | `CrystalDewWorld.CrystalDiskInfo` / – / –                    | –                                                        |
| `restic`   | encrypted backups                     | `aqua:restic/restic`     | –                                     | –                  | `go install github.com/restic/restic/cmd/restic@latest` | – | `restic.restic` / `restic` / –                       | `restic` everywhere                                      |
| `rclone`   | cloud storage sync                    | `aqua:rclone/rclone`     | –                                     | –                  | `go install github.com/rclone/rclone@latest` | –     | `Rclone.Rclone` / `rclone` / –                               | `rclone` everywhere                                      |
| `syncthing`| folder sync                           | `aqua:syncthing/syncthing` | –                                  | –                  | –                        | –                       | `Syncthing.Syncthing` / `syncthing` / –                      | `syncthing` everywhere                                   |
| `everything-mcp` | MCP server for Everything, via `es.exe` | –                 | `uvx everything-mcp`                  | –                  | –                        | –                       | –                                                            | –                                                        |
| `mcp-server-everything-search` | MCP server for Everything, via the SDK DLL | – | `uvx mcp-server-everything-search` | –           | –                        | –                       | –                                                            | –                                                        |

Not in the mise registry (checked): `git`, `ncdu`, `wiztree`, `windirstat`, `treesize`,
`bleachbit`, `dismpp`, `smartmontools`, `wsl`, `docker`. For those use a package manager or the
vendor download. `mise` has `rust` rather than `cargo`, and `powershell` provides `pwsh`.

## Everything (voidtools)

Everything indexes the NTFS master file table, so searching every drive by name takes
milliseconds instead of minutes. `scan.py` uses it automatically when `es.exe` can reach a
running instance, and falls back to walking the folders otherwise.

Install: `winget install --id voidtools.Everything.Cli --exact --accept-package-agreements
--accept-source-agreements` (the CLI), Everything itself from voidtools.com (`voidtools.Everything`
in winget). `es -get-everything-version` must print a version; otherwise Everything is not running.

| question                              | command                                                                                                     |
| ------------------------------------- | ----------------------------------------------------------------------------------------------------------- |
| help                                  | `es -help`                                                                                                   |
| version of the running instance       | `es -get-everything-version`                                                                                 |
| largest folders on indexed volumes    | `es -csv -no-header -full-path-and-name -size -size-format 1 -no-digit-grouping -n 40 /ad -sort size-descending ""` |
| folders with an exact name            | same, with `"exact:node_modules"` instead of `""`                                                            |
| largest files                         | same, with `/a-d` and `"size:>1gb"`                                                                          |
| inside one folder                     | add `-path "D:\Projects"`                                                                                    |
| newest file below a folder            | `-date-modified -date-format 1 -n 1 /a-d -sort date-modified-descending -path "<folder>"`                    |

Caveats:

- Sizes from the index are logical sizes of indexed volumes only; the Recycle Bin is not
  indexed. Confirm by measuring before deleting; `clean.py` does.
- `-get-total-size` overflowed in testing and `-get-folder-size` needs a matching search: use
  the CSV form with `-size-format 1` (bytes), which also avoids locale digit grouping.
- `es.exe` talks to Everything over window messages. From WSL, containers or Session 0 that
  fails with "Everything IPC window not found"; enable the Everything HTTP server (Tools >
  Options > HTTP Server, port 8080) and query it over the network instead.
- Add-ons on GitHub: `voidtools/ES` (the CLI), `voidtools/Everything-SDK` (IPC library),
  `powercode/PSEverything` (PowerShell cmdlets), `elis132/everything-mcp` and
  `mamertofabian/mcp-everything-search` (MCP servers), `Mayuqi-crypto/everything-search-skill`
  (HTTP and CLI dual mode), `lin-ycv/EverythingPowerToys`, `Flow-Launcher` plugin.

## WizTree when Everything is missing

`WizTree64.exe "C:" /export="report.csv" /admin=0 /exportfolders=1 /exportfiles=1 /sortby=1`
writes a CSV of every file and folder in seconds; `/admin=1` includes protected folders, and
`/filter=`, `/filterexclude=`, `/filterfullpath=1` narrow it. Read the CSV with small queries
instead of loading it into the context, and delete it afterwards: it can be hundreds of
megabytes.

## What the scripts need

Only `uv` (it downloads Python 3.13 when the machine has none) and, for elevation-free work, a
normal user account. Everything is optional, WizTree is optional, the native maintenance
commands run only when their tool is installed; a missing tool is reported, never worked around.
