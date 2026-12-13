# AGENTS.md — HISTORY

Recorded decisions with git references. Read when relevant to current task.
Acts as simple long-term memory for the project.

## Format

| Date       | Decision   | Rationale   | Git ref          |
| ---------- | ---------- | ----------- | ---------------- |
| 2026-12-13 | `skills/disk-cleanup` is a meta skill: its catalogue (`scripts/dclean/rules.py`) is the single source of truth for scanning and cleaning, with a `manual` tier next to `review` | Eight existing cleanup skills were merged; items that need the owning tool (Steam, Docker, Windows.old) must never be executed by the cleaner, so a tier that only prints the steps was needed | unreleased |
| YYYY-MM-DD | [describe] | [why]       | [commit hash/tag] |

## Guidance

- Record decisions that would be costly to rediscover.
- Note false turns and why they were rejected.
- Link to relevant commits.
- Keep entries brief — enough to reconstruct reasoning.
- When this file grows too large, archive older entries to
  `.agents/history/` and leave a pointer here.
