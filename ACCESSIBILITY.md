# Accessibility (`ACCESSIBILITY.md`)

`spechatch` is committed to being usable by everyone — including developers and reviewers who rely on keyboard navigation, screen readers, high-contrast themes, reduced motion, or non-interactive/plain-text terminal environments.

This document follows the [Open Source Accessibility Toolkit](https://github.com/open-source-accessibility/accessibility-toolkit) `ACCESSIBILITY.md` convention so both human contributors and AI coding agents have a clear, predictable accessibility contract.

---

## 1. Accessibility Target

- **Web Surfaces (Incubator Dashboard UI & `spechatch.dev` docs):** **WCAG 2.1 Level AA** baseline (aligned with SpecHatch's bundled `accessibility` rule pack and `spechatch-accessibility-audit` skill).
- **CLI Surfaces (`spechatch` commands & interactive wizards):**
  - Full keyboard-only operation and non-interactive scriptable equivalents (`--yes`, `--format json`, `--format text`).
  - Clear text status indicators alongside any ANSI styling (never convey pass/fail/warning by color alone).
  - Clean fallback output in non-TTY pipes and `NO_COLOR` environments.

---

## 2. Contributor Expectations

### Web UI & Documentation
- **Semantic HTML first:** Use native landmarks (`<main>`, `<nav>`, `<header>`, `<footer>`), logical heading hierarchy (single `<h1>`), and native interactive controls (`<button>`, `<a href>`, `<input>`, `<select>`) rather than clickable `<div>`/`<span>` elements.
- **Keyboard & focus management:** Every interactive flow must work via keyboard alone (`Tab`, `Shift+Tab`, `Enter`, `Space`, `Escape`) with visible focus indicators; modals and drawers must trap focus and restore it on close.
- **Labels, alt text & ARIA:** Associate every form input with a `<label>` (or `aria-label`/`aria-labelledby`), provide meaningful `alt` text for informative images/screenshots (`alt=""` for decorative visuals), and announce async status/errors via polite ARIA live regions.
- **Contrast & motion:** Maintain WCAG AA contrast (≥ 4.5:1 normal text, ≥ 3:1 large text and UI controls), never rely on color alone, and respect `prefers-reduced-motion`.

### CLI & Terminal Output
- **Plain-text clarity:** Always pair ANSI color cues with explicit text labels (e.g. `[PASS]`, `[FAIL]`, `OK`, `WARN`, `ERROR`) so screen readers and monochrome terminals receive identical information.
- **Interactive wizards & fallbacks:** Interactive flows (`spechatch setup wizard`, `spechatch decisions add -i`) must degrade gracefully when stdin/stdout is not a TTY and provide non-interactive CLI flags (`--yes`, explicit flags) for automation and assistive setups.
- **Media & demo clips:** Pair VHS terminal GIF/MP4 clips in documentation with written command equivalents and concise descriptions.

---

## 3. Guardrails & Verification

- **Bundled AI Agent Guardrails:** SpecHatch ships the `accessibility` rule pack and `spechatch-accessibility-audit` skill (`spechatch agents add accessibility spechatch-accessibility-audit --sync`) to guide contributors and AI agents on WCAG 2.1 AA compliance.
- **Automated Checks:** `make check` runs linting, type checking, and the full `pytest` suite, including non-TTY / non-interactive CLI and JSON/text output tests.

---

## 4. Definition of Done (UI & CLI Changes)

Before marking a user-facing UI or CLI change ready for review:

- [ ] Interactive web flows tested using keyboard navigation only (`Tab`, `Shift+Tab`, `Enter`, `Space`, `Escape`) with visible focus states.
- [ ] All form controls, icons, and images have appropriate accessible names or `alt` attributes.
- [ ] Color contrast meets WCAG 2.1 AA and no status or error is communicated by color alone.
- [ ] CLI commands provide clear text status labels, work in non-TTY pipes, and expose non-interactive flags where prompts exist.
- [ ] Any remaining known accessibility limitation is documented clearly in the PR or issue.

---

## 5. Reporting an Accessibility Barrier

If you encounter an accessibility barrier in the `spechatch` CLI, Incubator Web UI, or documentation:

1. Open a [Bug Report](https://github.com/ctasca/spechatch/issues/new?template=bug_report.yml) and select **Accessibility (CLI / Web UI / Docs)** as the affected component.
2. Include the affected surface/command, your OS and terminal/browser (and assistive technology if relevant), and steps to reproduce.

Accessibility barriers are treated as real bugs and prioritized alongside functional defects.
