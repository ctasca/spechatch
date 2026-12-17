---
name: spechatch-decisions
description: "Query, record, supersede, or deprecate architectural decisions (DEC-*) and rejected alternatives grounded in spechatch decisions."
---
<!-- managed-by: spechatch -->

# Architectural Decision Memory Skill (spechatch)

Query, record, supersede, or deprecate Architectural Decisions (`DEC-*`) so engineering choices and rejected alternatives stay durable across sessions.

## Workflow
1. **Check Active Decisions First:** Call `spechatch_context(touched_files=...)` or run `spechatch decisions list --json` (and `spechatch decisions show <DEC-ID>`) before proposing architectural changes or answering "why did we choose X over Y?" questions.
2. **Record New Decisions Cleanly:** When committing a durable technical choice, run `spechatch decisions add --choice "..." --reason "..." --rejected "..." --scope "src/..."` (or `-i` interactively) so the choice, **rejected alternatives**, rationale, and governed file globs are persisted and synced.
3. **Evolve or Retire Stale Decisions:** Never silently contradict an active `DEC-*`. Replace changed decisions via `spechatch decisions supersede <OLD_ID> --by <NEW_ID>` or retire obsolete ones via `spechatch decisions deprecate <DEC-ID>`, then sync `specs/ROADMAP.md` (`spechatch_roadmap_sync`).
4. **Stay Strictly Grounded:** Only cite `DEC-*` records present in `spechatch decisions list --json` or verified on disk; if none exist, say so clearly.
