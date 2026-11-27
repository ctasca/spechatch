---
name: sync-rules-to-cursor
description: "Use when creating, modifying, updating, or deleting rule files in .agents/rules to also copy or mirror the changes into .cursor/rules by renaming the file extension from .md to .mdc."
---

# Sync Rules to Cursor Skill

This skill ensures that all agent rules created, edited, or deleted in `.agents/rules/` are automatically synchronized with Cursor's rule configuration in `.cursor/rules/` using the `.mdc` file extension.

## Overview

- **Source directory**: `.agents/rules/*.md`
- **Target directory**: `.cursor/rules/*.mdc`

## Rules and Guidelines

Whenever a rule is created, updated, or deleted:

1. **Rule Creation**:
   - When asked to create a new rule in `.agents/rules/<rule-name>.md`, create the file in `.agents/rules/`.
   - **Immediately** copy or write the identical rule content to `.cursor/rules/<rule-name>.mdc`.
   - Retain the exact same YAML frontmatter (`trigger: always_on` or `trigger: model_decision`, descriptions, etc.) and markdown instructions.

2. **Rule Modification**:
   - When updating or editing an existing rule in `.agents/rules/<rule-name>.md`, apply the same edits to `.cursor/rules/<rule-name>.mdc`.

3. **Rule Renaming or Deletion**:
   - If `.agents/rules/<old-name>.md` is renamed or deleted, rename or delete the corresponding `.cursor/rules/<old-name>.mdc` file to ensure the directories remain in lockstep.

## Path Mapping Reference

| Antigravity Rule Path (.agents) | Cursor Rule Path (.cursor) |
| :--- | :--- |
| `.agents/rules/<name>.md` | `.cursor/rules/<name>.mdc` |

## Example Workflow

When requested: *"create a rule in .agents/rules to always run make typecheck before making a git commit"*:
1. Create `.agents/rules/always-run-make-typecheck-before-commit.md`.
2. Immediately copy it to `.cursor/rules/always-run-make-typecheck-before-commit.mdc`.
3. Report both file paths to the user upon completion.

