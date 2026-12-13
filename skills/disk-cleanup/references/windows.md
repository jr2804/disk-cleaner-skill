# Windows procedures

Windows is the lead platform. `uv run scripts/scan.py --rules` prints the live catalogue;
`scripts/dclean/rules.py` holds it as data. Paths use the variables of the running user
(`%TEMP%`, `%LOCALAPPDATA%`, `%APPDATA%`, `%USERPROFILE%`, `%WINDIR%`, `%PROGRAMDATA%`).

## Elevation, with and without

| situation                      | what the scripts do                                        | what the agent does                                      |
| ------------------------------ | ---------------------------------------------------------- | -------------------------------------------------------- |
| scan without administrator     | user-level items fully; system items `denied`, flagged     | says which sizes are unknown and why                     |
| scan with administrator        | all items, including `Windows\Temp`, WER, component store   | same flow                                                |
| clean without administrator    | user-level items; system items `needs-elevation`           | hands one exact command for an elevated shell            |
| clean with administrator       | everything approved                                        | still asks before each group                             |

One command for the user, never a workaround:

```powershell
# Windows 11 24H2 and later, when sudo is enabled (check: Get-Command sudo)
sudo uv run <skill>\scripts\scan.py

# any Windows version: opens an elevated window that stays open
Start-Process pwsh -Verb RunAs -ArgumentList '-NoExit', '-Command', 'uv run <skill>\scripts\scan.py'
```

Never take ownership, change ACLs, stop services or kill processes to reach a path.

## Temporary files and logs

| id                            | path                                             | tier   | admin | notes                                         |
| ----------------------------- | ------------------------------------------------ | ------ | ----- | --------------------------------------------- |
| `win.user-temp`               | `%TEMP%`, `%LOCALAPPDATA%\Temp`                  | safe   | no    | untouched since before the last boot          |
| `win.windows-temp`            | `%WINDIR%\Temp`                                  | safe   | yes   | a running installer may need a restart        |
| `win.squirrel-temp`           | `%LOCALAPPDATA%\SquirrelTemp`                    | safe   | no    | close Discord, Slack, Teams first             |
| `win.store-app-temp`          | `%LOCALAPPDATA%\Packages\*\AC\Temp`              | safe   | no    | Store apps                                    |
| `win.windows-logs`            | `%WINDIR%\Logs`, `\Debug`, `\Panther`            | safe   | yes   | keep while troubleshooting updates            |
| `win.wer-user`                | `%LOCALAPPDATA%\Microsoft\Windows\WER`            | safe   | no    | error reports of your apps                    |
| `win.wer-machine`             | `%PROGRAMDATA%\Microsoft\Windows\WER`             | safe   | yes   | error reports of all users                    |
| `win.crash-dumps`             | `%LOCALAPPDATA%\CrashDumps` (`*.dmp`)             | safe   | no    | loses crash diagnostics                       |
| `win.minidumps`               | `%WINDIR%\Minidump`                              | safe   | yes   | loses blue-screen diagnostics                 |

`%TEMP%` may be a short 8.3 path such as `C:\Users\JAN~1.REI\AppData\Local\Temp`; the scripts
normalise it before comparing. Temp folders can hold unsaved work or installer state: the age
filter is what makes them safe, never delete a temp folder wholesale.

## Browser and application caches

| id                  | what                                   | tier     | close first                        | stays                          |
| ------------------- | -------------------------------------- | -------- | ---------------------------------- | ------------------------------ |
| `win.browser-cache` | Chrome, Edge, Brave, Firefox           | rebuild  | chrome, msedge, brave, firefox     | logins, cookies, history, extensions |
| `win.electron-cache` | Discord, Teams, Slack                  | rebuild  | discord, teams, slack              | accounts, chats                |
| `win.vscode-cache`  | VS Code and Cursor                     | rebuild  | code, cursor                       | settings, extensions, history   |
| `win.store-app-cache`| `%LOCALAPPDATA%\Packages\*\LocalCache`| rebuild  | the app                            | app data                       |
| `win.wechat-cache`  | WeChat `FileStorage\Cache`, `Applet`   | rebuild  | wechat, weixin                     | chat database; old media may need a download |
| `win.thumbnail-cache`| `thumbcache_*.db` in Explorer          | rebuild  | none                               | nothing, thumbnails rebuild     |
| `win.shader-cache`  | D3DSCache, NVIDIA DXCache/GLCache, AMD | rebuild  | the game                           | nothing, shaders recompile     |
| `win.inet-cache`    | legacy web cache                       | safe     | none                               | nothing                        |

Only the plain cache folders are cache. `Service Worker\CacheStorage`, `IndexedDB` and
`Local Storage` hold offline state and logins and are never offered. A folder merely named
`Cache` is weak evidence: check the owning application.

## Package and toolchain caches

| id                 | path                              | native command                  | relocation                    |
| ------------------ | --------------------------------- | ------------------------------- | ----------------------------- |
| `win.pip-cache`    | `%LOCALAPPDATA%\pip\cache`        | `python -m pip cache purge`     | `PIP_CACHE_DIR`               |
| `win.uv-cache`     | `%LOCALAPPDATA%\uv\cache`         | `uv cache prune`                | `UV_CACHE_DIR`                |
| `win.npm-cache`    | `npm-cache\_cacache`              | `npm cache verify`              | `npm config set cache`        |
| `win.npx-cache`    | `npm-cache\_npx`                  | none                            | `npm config set cache`        |
| `win.pnpm-store`   | `%LOCALAPPDATA%\pnpm\store`       | `pnpm store prune`              | `pnpm config set store-dir`   |
| `win.yarn-cache`   | `%LOCALAPPDATA%\Yarn\Cache`       | none                            | `yarn config set cache-folder`|
| `win.bun-cache`    | `%LOCALAPPDATA%\bun\cache`        | none                            | `BUN_INSTALL_CACHE_DIR`       |
| `win.nuget-cache`  | `%USERPROFILE%\.nuget\packages`   | `dotnet nuget locals all --clear` | `NUGET_PACKAGES`           |
| `win.gradle-cache` | `.gradle\caches`, `wrapper\dists` | none                            | `GRADLE_USER_HOME`            |
| `win.maven-cache`  | `.m2\repository`                  | none                            | `localRepository` in settings.xml |
| `win.cargo-cache`  | `.cargo\registry`, `.cargo\git`    | none                            | `CARGO_HOME`                  |
| `win.go-mod-cache` | `%USERPROFILE%\go\pkg\mod`        | `go clean -modcache`            | `GOMODCACHE`                  |
| `win.composer-cache`| `%LOCALAPPDATA%\Composer`         | none                            | `composer config --global cache-dir` |
| `win.conda-pkgs`   | `.conda`, `miniconda3`, `anaconda3` | see below                     | `pkgs_dirs` in `.condarc`      |
| `win.playwright`   | `%LOCALAPPDATA%\ms-playwright`    | none                            | `PLAYWRIGHT_BROWSERS_PATH`    |
| `win.hf-cache`     | `.cache\huggingface`              | none                            | `HF_HOME`                     |
| `win.torch-cache`  | `.cache\torch`                    | none                            | `TORCH_HOME`                  |

Rules of the road:

- Prefer the owning tool's maintenance command. `npm cache verify` is already a mutating
  command although it sounds harmless; `npm cache clean --force` means a full re-download.
- Conda: `conda clean --all --dry-run --json` first, then one reviewed category at a time.
  Never delete `pkgs`, environments or the installation directory by hand.
- `_npx` holds one-off execution environments: check that no npx run is active.
- Everything later re-downloads. Say so.

## System files and stores (`system` and `manual` tiers)

| id                   | what                     | how to change it                                                                 | cost                                        |
| -------------------- | ------------------------ | ------------------------------------------------------------------------------- | ------------------------------------------- |
| `win.component-store`| superseded components    | `Dism /Online /Cleanup-Image /AnalyzeComponentStore`, then `... /StartComponentCleanup` | next updates may take longer                |
| `win.windows-update-cache` | downloaded updates | Disk Cleanup or Storage Sense; folder deletion only when Windows Update is idle | updates download again                      |
| `win.delivery-optimization` | shared update cache | `Delete-DeliveryOptimizationCache -IncludePinnedFiles -Force` (elevated)       | content downloads again                     |
| `win.hiberfil`       | hibernation file         | `powercfg /h off`; back with `powercfg /h on`                                  | no hibernation, no Fast Startup             |
| `win.pagefile`       | virtual memory           | System Properties > Advanced > Performance > Advanced > Virtual memory          | fewer memory headroom; never delete the file|
| `win.windows-old`    | previous Windows         | Settings > System > Storage > Temporary files                                  | no rollback to the old version              |
| `win.shadow-copies`  | restore points           | `vssadmin list shadowstorage`, then `vssadmin delete shadows /for=C: /oldest`   | restore points are gone                     |
| `win.old-drivers`    | driver packages          | `pnputil /enum-drivers`, then `pnputil /delete-driver <oemNN.inf>`               | the wrong package breaks a device           |
| `win.search-index`   | Windows Search index     | Indexing Options > Advanced > Rebuild                                          | rebuilds itself; little to gain            |
| `win.memory-dump`, `win.live-kernel-reports` | crash dumps | delete after the crash was analysed                                | loses diagnostics                           |

- Never delete inside `WinSxS`. `DISM /StartComponentCleanup` removes only what is safe;
  `/ResetBase` additionally removes the ability to uninstall installed updates and needs an
  explicit approval of its own.
- Graphical alternatives for the same job: Disk Cleanup (`cleanmgr`, run as administrator for
  system files), Storage Sense, DISM++, BleachBit. They use supported interfaces; prefer them
  over manual deletion of system stores.
- `hiberfil.sys` is several gigabytes on large machines. It is only worth disabling on a
  machine that never sleeps or hibernates.

## Virtual disks

| id            | location                                                 | what to do                                                                                      |
| ------------- | -------------------------------------------------------- | ----------------------------------------------------------------------------------------------- |
| `win.wsl-disks` | `%LOCALAPPDATA%\Packages\*\LocalState\ext4.vhdx`        | `wsl --shutdown`, then `wsl --manage <distro> --set-sparse true` (or `--compact`)                |
|               | `%LOCALAPPDATA%\Docker\wsl\data\ext4.vhdx`, `...\disk\docker_data.vhdx` | prune inside first (`docker system df`), then compact                          |
| Hyper-V       | wherever the VM stores its disk                          | `Optimize-VHD -Path <vhdx> -Mode Full` (Hyper-V module, elevated) with the VM off               |

The apparent size of a VHDX is not its use: a disk can report 60 GB and hold 14 GB. Deleting
files inside a VM or container frees nothing on the host until the disk is compacted. Moving a
distribution to another drive means `wsl --export` and `wsl --import`; `wsl --unregister`
deletes it. `review` tier: a wrong click removes a whole environment.

## Recycle Bin

`win.recycle-bin` empties the whole bin of the current user through
`Clear-RecycleBin -Force`; single items cannot be restored afterwards. For one specific item
the user deletes or restores it in Explorer. The bin holds freed space until it is emptied:
after a big deletion, report "moved to the Recycle Bin" separately from "freed".

## Never touched on Windows

`C:\Windows\Installer`, `C:\Windows\WinSxS` (manually), `C:\Windows\System32\DriverStore`,
`C:\ProgramData\Package Cache`, `C:\Program Files*`, `C:\Windows\Prefetch` (tiny, and it speeds
up launches), `swapfile.sys`, `System Volume Information`, `C:\Recovery`, browser profiles,
`Microsoft\Protect`, the registry.
