---
trigger: always_on
---
<!-- managed-by: spechatch -->

Follow the `spechatch` spec lifecycle for `spechatch` (enforcement mode: `strict`).

## Rules:
- Prefer `spechatch_*` MCP tools over shell CLI commands whenever the MCP server is available (especially `spechatch_new_spec`, `spechatch_clarify`, `spechatch_roadmap_sync`, `spechatch_test_run`, and `spechatch_version`) so Incubator sync works reliably even from sandboxed terminals, and never invent ad-hoc IDs or edit generated tables by hand.
- Respect human approval checkpoints before transitioning specs into human-gated statuses (`approved`, `done`).
- Keep `spechatch.project.yml` as the single source of truth for paths, counters, statuses, and canonical commands.
