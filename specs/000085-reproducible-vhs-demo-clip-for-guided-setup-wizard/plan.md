# 000085 — Technical Plan

## 1. Architecture & Modules

- `media/clips/setup-wizard/clip8-setup-wizard.tape`: Self-contained VHS script targeting `.venv/bin` in `/tmp/acme-service`.
- `media/clips/setup-wizard/clip8-setup-wizard.{gif,mp4}`: Rendered VHS media assets.
- `docs/getting-started.md`: Embeds `![Guided 0-to-Hero Setup Wizard](../media/clips/setup-wizard/clip8-setup-wizard.gif)` near the top of the guide.
- `tests/test_readme_docs.py`: Adds `test_setup_wizard_clip_assets_and_guide_link()` verifying `.tape`, `.gif`, `.mp4`, and Markdown link integrity.

## 2. Data Contracts & Dependencies

- Dev/authoring tools only (`vhs`, `ffmpeg`, `.venv`); zero changes to `src/spechatch/` or `pyproject.toml`.

## 3. Test Strategy

- `tests/test_readme_docs.py`: Automated checks for asset existence, non-zero size, expected VHS commands, and valid relative link in `docs/getting-started.md`.
- Visual keyframe inspection via `ffmpeg` after rendering.
