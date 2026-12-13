# Linux procedures

Windows leads, Linux follows the same flow: `scan.py` measures the catalogue entries of this
host, `clean.py` executes approved ids, native commands run where the distribution has one.
In WSL the Linux rules apply inside the distribution, but the file that fills the host disk is
the `ext4.vhdx`: see [windows.md](windows.md).

## Hotspots

| id                   | path                                  | tier    | root | native command or tool                          |
| -------------------- | ------------------------------------- | ------- | ---- | ------------------------------------------------ |
| `lin.user-tmp`       | `/tmp`                                 | safe    | yes  | untouched since before the last boot             |
| `lin.var-tmp`        | `/var/tmp`                             | safe    | yes  | old leftovers only                               |
| `lin.var-log`        | `/var/log`                             | safe    | yes  | keep while troubleshooting                       |
| `lin.journal`        | `/var/log/journal`                     | safe    | yes  | `journalctl --vacuum-time=30d`                   |
| `lin.var-crash`      | `/var/crash`                           | safe    | yes  | crash dumps                                      |
| `lin.coredumps`      | `/var/lib/systemd/coredump`            | safe    | yes  | `coredumpctl list`                               |
| `lin.thumbnails`     | `~/.cache/thumbnails`                  | safe    | no   | regenerated                                       |
| `lin.apt-cache`      | `/var/cache/apt/archives`              | rebuild | yes  | `apt-get clean`                                  |
| `lin.dnf-cache`      | `/var/cache/dnf`                       | rebuild | yes  | `dnf clean all`                                  |
| `lin.pacman-cache`   | `/var/cache/pacman/pkg`                | rebuild | yes  | `pacman -Sc`, or `paccache -rk1` to keep one     |
| `lin.flatpak`        | `~/.local/share/flatpak`, `/var/lib/flatpak` | rebuild | no | `flatpak uninstall --unused`                     |
| package and model caches | `~/.cache/pip`, `uv`, `huggingface`, `~/.npm`, `~/.cargo`, `~/.gradle`, `~/.m2`, `~/go/pkg/mod` | rebuild | no | see [developers.md](developers.md) |
| `lin.browser-cache`  | `~/.cache/google-chrome`, `chromium`, `mozilla` | rebuild | no | close the browser first                     |
| `lin.chrome-ai-model`| `~/.config/google-chrome/OptGuideOnDeviceModel` | rebuild | no | Chrome downloads it again                   |
| `lin.dart-cache`     | `~/.dartServer/.analysis-driver`        | rebuild | no   | rebuilt by the analyzer                          |
| `lin.trash`          | `~/.local/share/Trash`                 | review  | no   | the user's deleted files                         |
| `lin.downloads`      | `~/Downloads`                          | review  | no   | the user's files                                 |
| toolchains           | `~/.rustup`, `~/.pyenv`, `~/.nvm`, `~/.sdkman`, `~/.android` | review | no | installed runtimes, not cache       |
| VMs and boxes        | `~/VirtualBox VMs`, `~/.vagrant.d`, `/var/lib/libvirt/images` | review | | the machine itself                          |
| `lin.snap-old`       | `/var/lib/snapd/snaps`                 | manual  | yes  | `snap remove <name> --revision <n>`               |
| `lin.docker`         | `/var/lib/docker`, `~/.local/share/containers` | manual | yes | `docker system df`, then a reviewed prune  |
| `lin.steam`          | `~/.local/share/Steam`, `~/snap/steam` | manual  | yes  | uninstall in Steam                               |
| `lin.timeshift`      | `/timeshift`                           | manual  | yes  | delete snapshots in Timeshift                    |
| `lin.old-kernels`    | `/boot`                                | manual  | yes  | keep the running kernel and one fallback         |

## Playbooks

### apt

`apt-mark showmanual` is a starting point, never a safe-to-remove list: it contains essential
utilities. Filter out `Priority: required` and `important`, check reverse dependencies with
`apt-cache rdepends --installed <pkg>`, and simulate before acting: `apt-get -s remove <list>`.
Never combine `remove` with `--autoremove` in one shot; the combined form can sweep in unrelated
packages. Rescue anything that is only held by a removed package with `apt-mark manual <pkg>`.
Keep the running kernel (`uname -r`) and one fallback.

### Flatpak

Applications and runtimes are hard links into one object store: deleting directories frees
nothing. `flatpak list --runtime` shows what is installed, `flatpak uninstall --unused`
removes the runtimes no application needs (pinned runtimes are skipped and reported as such).
An SDK is build metadata, not a runtime requirement.

### Snap

`snap list --all` shows disabled old revisions; remove them one by one with
`snap remove <name> --revision <n>`. Keep two revisions with
`snap set system refresh.retain=2`.

### Steam and Proton

Each Proton version pins a Steam Linux Runtime; removing one can orphan the other, so ask
before taking both. `compatdata/<appid>` folders are Wine prefixes and may hold saves: inspect
`pfx/drive_c/users/steamuser` before proposing. Custom Protons in
`compatibilitytools.d` are not Steam-managed and can be removed as plain folders.

### Docker

Off limits by default. Report `docker system df` and ask. `docker system prune` drops build
cache, stopped containers and unused networks; `-a` and `--volumes` also drop images and data.

## Measurement traps on Linux

- Run `export LC_ALL=C` before `du | sort -h`: with a comma decimal separator the human-readable
  rows sort as zero and vanish.
- Prefer `du -x -B1M | sort -rn`; `-x` stays on one filesystem.
- Hard links: Flatpak runtimes, package caches with nested `node_modules`. Measure with and
  without the candidates in one `du` invocation each.
- `du --exclude` matches the path as traversed: patterns must be absolute or start with `*/`.
- Sparse files (`userdata-qemu.img`, VM disks) report a large apparent size; trust `du`.
- `pgrep -f <pattern>` matches the shell that runs it; match the executable instead.
- Timeshift, Btrfs and LVM snapshots keep deleted blocks allocated until they expire.
- Package caches contain thousands of nested dependency folders: counting `node_modules` and
  the cache totals the same bytes twice.

## Never delete on Linux

Essential packages (`bsdutils`, `wget`, anything `Priority: required`), the running or last
fallback kernel, `~/.ssh`, `~/.gnupg`, keyrings, `~/.config/*/credentials*`,
`~/.gradle/gradle.properties`, `.git` directories, Docker data, Wine prefixes before inspecting
them, `node_modules` below a toolchain, Timeshift snapshots, anything the user excluded.
