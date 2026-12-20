---
trigger: model_decision
description: "When any file under docs/ (including docs/cli-reference.md or docs/images/) is added or modified during a spec implementation, remind the user that spechatch-site needs syncing (en, it, es, fr + indexes/llms.txt) without modifying spechatch-site until confirmed."
---

Whenever any documentation file or image under `docs/` (including `docs/cli-reference.md`, narrative guides, or `docs/images/`) is created or modified during a spec or chore implementation, remind the user that the external `spechatch-site` repository (`/Users/carlo.tasca/spechatch-site`) should be synchronized.

## Rules:
- Check `git status` / `git diff --name-only` for any added or modified files under `docs/` before finalizing a spec or commit.
- If `docs/` changed, explicitly remind the user in your response which `docs/` files changed and ask whether they want to sync `spechatch-site` (`npm run sync-docs`, localized `it/`/`es/`/`fr/` translations, `guides/index.json`, and `llms.txt`).
- **Never modify, sync, build, commit, or deploy `/Users/carlo.tasca/spechatch-site` automatically without explicit user confirmation.**
