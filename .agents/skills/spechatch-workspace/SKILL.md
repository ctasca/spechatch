---
name: spechatch-workspace
description: "Zero-CLI workspace & pack manager: edit spechatch.project.yml via spechatch config, manage/import/market skills & rules via spechatch agents, launch spechatch board, install hooks, scaffold Makefile/justfile, and self-update."
---
<!-- managed-by: spechatch -->

# Zero-CLI Workspace & Agent Pack Manager (spechatch)

Manage `spechatch.project.yml`, IDE skills/rules, Git hooks, shortcut buildfiles, the Live Spec Board, and CLI upgrades for `spechatch` directly via IDE prompts.

## Workflow
1. **Safe Configuration Edits (`spechatch config`):** Inspect settings with `spechatch config show` / `spechatch config get <key>` and apply validated changes via `spechatch config set <key> <value>`, `spechatch config add|remove <list_key> <val>`, `spechatch config unset <key>`, and `spechatch config validate` (confirm with the user before mutating `spechatch.project.yml`).
2. **Skills, Rule Packs, Marketplace & Org Registry (`spechatch agents`):** Browse packs with `spechatch agents catalog`, inspect sync status with `spechatch agents list`, enable/disable and sync via `spechatch agents add|remove <pack> --sync`, import existing brownfield IDE rules via `spechatch agents import`, verify compiled output with `spechatch agents check`, discover/install public skills via `spechatch agents market search|list|install|update`, or share org packs via `spechatch agents registry|pull|push`.
3. **Live Spec Board (`spechatch board`):** Launch the interactive Kanban, dependency graph, and Reports Hub with `spechatch board` (automatically falling back to `spechatch board --local` when no Incubator server is running).
4. **Workspace Hygiene & Upgrades:** On user confirmation, install the managed pre-commit shim (`spechatch install-hooks`), scaffold shortcut recipes (`spechatch create makefile` or `spechatch create justfile`), or check/apply CLI upgrades (`spechatch setup self-update`).
