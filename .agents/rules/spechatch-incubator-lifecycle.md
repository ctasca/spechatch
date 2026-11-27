---
trigger: always_on
---
<!-- managed-by: spechatch -->

Follow the `spechatch` spec lifecycle for `spechatch` (enforcement mode: `strict`).

## Rules:
- Use `spechatch` CLI/MCP commands for spec allocation, status transitions, and roadmap syncing rather than inventing ad-hoc IDs or editing generated tables by hand.
- Respect human approval checkpoints before transitioning specs into human-gated statuses (`approved`, `done`).
- Keep `spechatch.project.yml` as the single source of truth for paths, counters, statuses, and canonical commands.
