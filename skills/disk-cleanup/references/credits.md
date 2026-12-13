# Credits

This skill is a meta skill: its rules, tiers, paths and commands were collected from the
projects below and from the documentation of the tools they use. Every project in the list was
read in December 2026 and contributed something that is in this skill.

## Projects

| project                                                              | license | what was taken                                                                                                                                                                                                                                                                                  |
| -------------------------------------------------------------------- | ------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| [open-agent-power/oh-my-disk-cleaner](https://github.com/open-agent-power/oh-my-disk-cleaner) | MIT | progressive scanning with a time budget and partial results; ASCII-only script output for non-UTF-8 consoles; dry-run as the default; protected paths and extensions; rule-driven classification; per-platform temp and cache locations; splitting roots across parallel workers |
| [MickeyWzt/c-drive-cleaner-skill](https://github.com/MickeyWzt/c-drive-cleaner-skill) | MIT | the audit-first workflow and approval states (approved, conditional, keep, undecided); the Windows category list with per-item cost; native maintenance commands before file deletion and no fallback when the native tool is missing; the age threshold for temp files; manifest proof for project artifacts; reparse-point and preflight rules; the elevation handoff; before/now/net reporting |
| [jcordon5/disk-cleaner-skill](https://github.com/jcordon5/disk-cleaner-skill) | MIT | the risk levels and the Trash for anything that is not a pure cache; classification as a pure function of the path, re-run at delete time; protected names and extensions; cloud-sync roots; adaptive top-down scanning; stable unit ids and per-id approval; audit log; self-contained HTML report; plain-language summaries |
| [o-murphy disk-cleanup gist](https://gist.github.com/o-murphy/6d35a306955f413f7d292c641b18ddd7) | none stated | "clean up my disk is permission to investigate"; tiers by restore cost; evidence of disuse instead of size alone; measurement traps (locale, hard links, sparse files, double counting); the Linux playbooks for apt, Flatpak, Snap, Steam, Android and Docker |
| [Quehd/windows-disk-boundary-manager](https://github.com/Quehd/windows-disk-boundary-manager) | MIT | the boundary model: a path that regrows is a boundary problem; free-space thresholds; relocation through environment variables before junctions; the Windows and AI-coding hotspot list |
| [xiaofenggan01/disk-cleaner-skills](https://github.com/xiaofenggan01/disk-cleaner-skills) | MIT | strictly read-only scanning; traffic-light grading with exact paths and processes to close; identifying the owning app of a mystery folder; the local report server idea with allowlists, token and audit log (reduced here to an offline page); chat-app cache paths |
| [WhiteMinds/disk-space-analyzer-skill](https://github.com/WhiteMinds/disk-space-analyzer-skill) | MIT | WizTree as the Windows data source with its command line; analysing a large CSV with small queries; cleanable patterns with relocation hints; notes on `hiberfil.sys` and `pagefile.sys` |
| [riza/ai-disk-cleanup](https://github.com/riza/ai-disk-cleanup) | none stated | measure top-down until the culprit; numbered rows and "delete exactly what was named"; one question per decision group; the privilege boundary (hand over one ready-to-run command); the never-delete list; preferring each tool's own cleanup command; pitfalls of virtual disks and snapshots |

## Tools and add-ons

- [Everything](https://www.voidtools.com/) by voidtools and its command-line interface
  [ES](https://github.com/voidtools/ES): the index-based discovery in `scan.py`.
- `MyHelperTools/src/myhelpertools/clean_temp_files.py` by Jan.Reimes (a private helper repository):
  temp files are leftovers when they were last touched before the previous boot; empty folders
  are removed afterwards.
- The uv reference for [`--link-mode`](https://docs.astral.sh/uv/reference/cli/#uv-run--link-mode):
  the link modes, their defaults per platform and the warning about symlinks, which
  [venv-link-mode.md](venv-link-mode.md) builds on.
- The catalogues of [mise](https://mise.jdx.dev/), [winget](https://learn.microsoft.com/windows/package-manager/winget/),
  [Scoop](https://scoop.sh/), [Chocolatey](https://chocolatey.org/), [crates.io](https://crates.io/),
  the Go module proxy and npm, used to verify every install option in [tools.md](tools.md).

## Licence of this skill

MIT, like the repository. The two projects without a stated licence contributed ideas and
wording was rewritten; no code was copied from them.
