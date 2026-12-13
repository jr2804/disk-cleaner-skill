# macOS procedures

The same flow as Windows: `scan.py` measures the macOS catalogue, `clean.py` executes approved
ids and prefers the owning tool (`brew cleanup`, `xcrun simctl delete unavailable`). Files on
the same volume can also go to the Trash through Finder, which `clean.py` does for `review`.

## Hotspots

| id                       | path                                              | tier    | notes                                       |
| ------------------------ | ------------------------------------------------- | ------- | ------------------------------------------- |
| `mac.user-caches`        | `~/Library/Caches`                                | safe    | apps refill them; close the apps first      |
| `mac.system-caches`      | `/Library/Caches`                                 | safe    | needs sudo                                  |
| `mac.user-logs`          | `~/Library/Logs`                                  | safe    | keep while troubleshooting                  |
| `mac.system-logs`        | `/Library/Logs`, `/private/var/log`               | safe    | needs sudo                                  |
| `mac.temp`               | `/private/var/folders`                            | safe    | untouched since before the last boot        |
| `mac.xcode-derived-data` | `~/Library/Developer/Xcode/DerivedData`            | rebuild | next build is slower                        |
| `mac.xcode-device-support`| `~/Library/Developer/Xcode/iOS DeviceSupport`     | rebuild | symbols copy again on the next connection   |
| `mac.homebrew-cache`     | `~/Library/Caches/Homebrew`                       | rebuild | `brew cleanup -s --prune=all`               |
| `mac.simulator-devices`  | `~/Library/Developer/CoreSimulator/Devices`        | rebuild | `xcrun simctl delete unavailable`            |
| `mac.container-caches`   | `~/Library/Containers/*/Data/Library/Caches`       | rebuild | sandboxed apps                              |
| `mac.browser-cache`      | `~/Library/Caches/Google/Chrome`, `Firefox`        | rebuild | logins stay                                 |
| package and model caches | `~/Library/Caches/pip`, `uv`, `~/.npm`, `~/.cargo` | rebuild | see [developers.md](developers.md)          |
| `mac.trash`              | `~/.Trash`                                        | review  | the user's deleted files                    |
| `mac.downloads`          | `~/Downloads`                                     | review  | the user's files                            |
| `mac.simulator-runtimes` | `/Library/Developer/CoreSimulator`                 | review  | 10 GB and more per runtime                  |
| `mac.xcode-archives`     | `~/Library/Developer/Xcode/Archives`               | review  | shipped builds and dSYMs                    |
| `mac.ios-backups`        | `~/Library/Application Support/MobileSync/Backup`  | review  | the only local copy of a device backup      |
| `mac.orbstack`           | `~/.orbstack`                                     | review  | machines and volumes                        |
| `mac.docker`             | `~/Library/Containers/com.docker.docker/Data`      | manual  | `docker system df`, Docker Desktop > Troubleshoot > Clean |
| `mac.local-snapshots`    | APFS local snapshots                              | system  | `tmutil listlocalsnapshots /`               |

## Playbooks

### Xcode

`DerivedData` is safe to delete between builds. Device support symbols belong to the iOS
version of a connected device: old ones can go. Archives are shipped builds with their debug
symbols: review, never assume.

### Simulators

Runtimes are the big win and only `xcrun simctl runtime list` tells which are installed;
remove one with `xcrun simctl runtime delete <UUID>`, never by deleting the runtime folder.
`xcrun simctl delete unavailable` removes devices whose runtime is gone. Both are slow and
finish asynchronously: verify afterwards.

### Homebrew

`brew cleanup -s --prune=all` removes old versions and the download cache. `brew autoremove`
and `brew uninstall` are package decisions for the user.

### APFS local snapshots and purgeable space

Time Machine keeps local snapshots that hold deleted blocks; free space may not move until they
expire. `tmutil listlocalsnapshots /` lists them, `sudo tmutil deletelocalsnapshots <date>`
removes one. That is a system change: restore points are gone. "Purgeable" space is reported as
available but not free; macOS reclaims it when needed.

### Containers in the sandbox

`~/Library/Containers/<app>/Data/Downloads` is the user's real `Downloads` folder seen from
inside the sandbox. Deleting there deletes the user's file. Identify the owning application of
a UUID-named container before judging it.

### Chat and communication apps

WeChat, QQ, DingTalk, Feishu, Telegram and Teams keep caches, attachments and chat databases
side by side. Only the cache folders are cache; a chat database is user data.

## Measurement traps on macOS

- `du` counts each inode once per invocation and credits whichever directory it reaches first.
- Sparse disk images (`Docker.raw`, `data.img.raw`, UTM disks) report a large apparent size.
- Simulator runtimes are stored as cryptex-mounted disk images: measure with `du`, not `ls`.
- Deletes of runtimes and VHDX compaction finish later; verify, do not assume.
- A sandboxed container path maps to a real user folder: see above.

## Never delete on macOS

`/System`, `/usr`, `/bin`, `/etc`, `~/Library/Keychains`, `~/Library/Messages`, `Mail`,
`Contacts`, `Calendars`, the Photos library, Safari history and bookmarks, `~/Library/Mobile
Documents` (iCloud Drive), `~/Library/CloudStorage`, `~/Documents`, browser profiles with their
cookies and login data, anything in a backup destination.
