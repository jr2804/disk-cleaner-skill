# Safety model

## The one rule

Nothing is deleted, moved, disabled or stopped before the user has seen the item and approved
it. "Clean up my disk" is permission to scan, not to delete.

Corollaries, each learned the hard way by one of the credited projects:

- Show the list first. Do not preemptively delete even the safe tier.
- Approving a category approves exactly what was shown in it. Name anything inside it that is
  not purely regenerable before acting.
- An approval covers its own group only. A yes to `safe` is not a yes to `rebuild` or `review`.
- A question about an item asks for an explanation; it is not permission.
- "Whatever you think" means the `safe` tier, then ask again.
- "Only if the project still builds" is a test to pass: build without the tool first, remove,
  build again from a fresh directory.
- If something new turns up while executing, stop and ask before touching it.
- An exclusion ("leave Docker alone") holds for the rest of the session, later batches included.
- Never widen a cache allowlist to cover a personal folder or an installation.
- Past runs, estimates and example paths grant no permission.
- Reply in the user's language.

## Tiers

| tier       | meaning                                                  | `clean.py`                                        |
| ---------- | -------------------------------------------------------- | ------------------------------------------------- |
| `safe`     | regenerates by itself, no user-visible loss              | deletes files that pass the age filter            |
| `rebuild`  | safe, but costs time or bandwidth to get back            | native command when the rule has one, else files  |
| `review`   | only the user can judge; real data may be lost           | needs `--allow-review`; moves to the Trash        |
| `manual`   | the owning application or tool removes it                | never executes; prints the command or the steps   |
| `system`   | operating-system change, elevation and supported tool    | never executes; prints the exact command          |

`--permanent` deletes `review` items instead of moving them to the Trash. Use it only when the
user asked for it: the Trash is the only undo this skill has.

## What is never offered

`dclean/safety.py` holds the list; these are the groups:

- Operating-system trees: `Windows\System32`, `SysWOW64`, `WinSxS`, `Installer`, `DriverStore`,
  `Boot`, `EFI`, `servicing`; `/bin`, `/sbin`, `/lib*`, `/usr`, `/etc`, `/boot`, `/dev`, `/proc`,
  `/sys`, `/run`, `/System`, `/Applications`.
- Installed software: `Program Files`, `Program Files (x86)`, `ProgramData\Package Cache`,
  global package roots such as `AppData\Roaming\npm\node_modules`, nvm, fnm, Volta.
- Credentials and keys: `.ssh`, `.gnupg`, `.aws`, `.kube`, `.azure`, `.docker`, Keychains,
  `Microsoft\Protect`, `Credentials`, `Crypto`, cookies and login databases, `.kdbx`, `.pem`,
  `.key`, `.pfx`, `.ovpn`.
- Version control: every `.git`, `.svn`, `.hg` directory, at any depth, even inside an approved
  cache. Offer `git gc` or `git worktree prune` instead.
- Cloud-sync folders: OneDrive, Dropbox, Google Drive, Nextcloud, pCloud, Box, iCloud Drive
  (`Mobile Documents`), `CloudStorage`. Deleting there frees nothing and removes files everywhere.
- Browser state: `Service Worker`, `IndexedDB`, `Local Storage`, `Session Storage`. Only the
  plain HTTP, code and GPU cache folders are cache.
- Recovery data: `Recovery`, `System Volume Information`, `$Recycle.Bin` itself, the page file.
- Anything at or directly below a volume root, and the user profile itself.

## The backstop at delete time

`clean.py` trusts nothing it was handed:

1. Every target is re-derived from the rule catalogue of the current machine, not from the plan.
   A path outside those catalogue paths is refused, whatever the plan says.
2. Links are refused: symlinks, junctions, mount points and cloud placeholders are never followed.
3. `safety.protected_reason()` re-checks the resolved path against the list above.
4. Inside an approved target, files and folders with a protected name or extension are kept.
5. The age filter is evaluated again per file; a directory that changed since the scan keeps
   its recent files.
6. Locked files are skipped, never forced. No process is killed and no service is stopped.
7. A rule with a native command runs that command or nothing. A missing tool is not a reason to
   fall back to deleting folders.

Every action is appended to `~/.disk-cleanup/actions.log.jsonl` (one JSON object per line).

## Numbers that lie

| trap                                    | what happens                                                    | what the scripts do                                   |
| -------------------------------------- | --------------------------------------------------------------- | ----------------------------------------------------- |
| logical vs allocated size              | sparse and compressed files (VHDX, Docker, NTFS compression)    | measure bytes on disk; `--apparent` for logical sizes |
| hard links                             | two names, one copy: WinSxS, pnpm, Flatpak, uv caches           | count each inode once per measurement                 |
| links and placeholders                 | junctions leave the approved tree; OneDrive files hydrate       | skip, never follow, report the count                  |
| nested totals                          | parent and child both listed                                    | artifacts nested in artifacts are dropped             |
| overlapping categories                 | a cache inside a cache counted twice                            | artifacts under a catalogue path are dropped          |
| index sizes                            | Everything reports logical size of indexed volumes only         | used for discovery; deletion re-measures              |
| time budget                            | a walk stops early                                              | item is marked `partial`, never presented as complete |
| unreadable folders                     | sizes too small without elevation                               | counted in `denied`, flagged in the table              |
| snapshots and Trash                    | freed space stays allocated until they expire or are emptied     | reported separately from observed free space          |
| async deletes                          | simulator runtimes and VHDX compaction finish later              | verify afterwards, do not assume                      |
| locale                                 | `sort -h` mis-parses `4,2G`; tool output uses local digits       | scripts print plain bytes and binary units            |

## Age filter

A file is eligible when the newest of its access, creation/status-change and modification time is
older than the cutoff.

- Default cutoff: 7 days (`--min-age-days`).
- Temporary folders use a second criterion taken from `MyHelperTools/clean_temp_files.py`:
  a file untouched since before the last boot (minus a 3-minute margin) is a leftover of an
  earlier session. The stricter of the two wins.
- Build and dependency directories are all-or-nothing: if any file inside changed within the
  window, the whole directory is skipped as `recent-activity`.
- A locked file tells the same story as a recent one: something still uses it.

## Verification

1. Record free bytes per volume before and after. Report **before / now / net change** in GiB.
2. Keep logical totals and observed change apart. Hard links, compression, snapshots and
   concurrent writers explain the difference; say so instead of rounding it away.
3. Prove the survivors: the application still starts, the project still builds, the command is
   still on the PATH, the junction still points where it did.
4. Say what will rebuild or re-download, what was refused or left undone, and which tests ran.
5. If an earlier estimate was wrong, correct it plainly in the report.

## Copies, archives and duplicates

- Filter by size before hashing. Two names of one hard-linked file cannot reclaim two copies.
- Compare full hashes, sizes and timestamps; a similar name, a shared duration or a matching
  thumbnail is no proof.
- For an archive and its extracted folder compare member by member, including empty directories.
- A successful comparison never authorizes deletion by itself. Keep the known-good copy until
  the survivor passed a real read.
- Choose the survivor by what references it: project paths, installed location, quality.

## Elevation boundary

If a path needs administrator or root rights and the agent cannot get them, it does not work
around it. It hands the user one ready-to-run command and waits. A refusal, a policy block or
an unreadable folder ends that operation; the independent items continue.
