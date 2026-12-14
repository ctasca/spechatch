---
name: spechatch-sync-cursor
description: "Use when creating, modifying, updating, or deleting rule files in .agents/rules to synchronize them into .cursor/rules/*.mdc (via spechatch rules sync, spechatch agents compile, or direct mirroring)."
---
<!-- managed-by: spechatch -->

# Sync Rules to Cursor (`spechatch`)

Keep Antigravity rules (`.agents/rules/*.md`) and Cursor rules (`.cursor/rules/*.mdc`) in lockstep.

## Preferred Method
Run the deterministic `spechatch` CLI sync command after creating, updating, or deleting any rule in `.agents/rules/`:

```bash
spechatch rules sync
```

This mirrors every `.agents/rules/<name>.md` file (including project-owned custom rules) to `.cursor/rules/<name>.mdc` with identical frontmatter and content, and prunes `.cursor/rules/*.mdc` mirrors for deleted rules.

## Manual Fallback
If the CLI is unavailable:
1. Copy `.agents/rules/<name>.md` verbatim to `.cursor/rules/<name>.mdc`.
2. Delete `.cursor/rules/<name>.mdc` whenever `.agents/rules/<name>.md` is removed.
