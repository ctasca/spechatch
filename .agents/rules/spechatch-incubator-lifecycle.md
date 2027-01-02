---
trigger: always_on
---
<!-- managed-by: spechatch -->

Follow the `spechatch` spec lifecycle for `spechatch` (enforcement mode: `strict`).

## Rules:
- Prefer `spechatch_*` MCP tools over shell CLI commands whenever the MCP server is available — including lazy-loaded MCP servers invoked via `call_mcp_tool` — (especially `spechatch_new_spec`, `spechatch_clarify`, `spechatch_spec_lifecycle`, `spechatch_roadmap_sync`, `spechatch_test_run`, and `spechatch_version(action="bump", changelog=True)`) so Incubator sync works reliably even from sandboxed terminals, and never invent ad-hoc IDs or edit generated tables by hand.
- Always transition spec statuses via `spechatch_spec_lifecycle(action="transition", spec_id=..., status=...)` (or `spechatch transition <id> <status>`) — never hand-edit `status:` in frontmatter without syncing — so `specs/ROADMAP.md`, Incubator, and the Live Spec Board stay in sync in real time.
- Respect human approval checkpoints before transitioning specs into human-gated statuses (`approved`, `done`).
- If a git merge creates duplicate spec IDs or `specs/ROADMAP.md` conflicts, run `spechatch resolve` instead of hand-editing; if a spec is flagged `needs_revalidation`, inspect upstream changes and run `spechatch revalidate <id>` once verified.
- Keep `spechatch.project.yml` as the single source of truth for paths, counters, statuses, and canonical commands.
