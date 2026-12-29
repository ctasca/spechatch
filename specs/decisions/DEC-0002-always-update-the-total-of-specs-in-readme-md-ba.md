---
id: DEC-0002
status: active
choice: Always keep the README.md SpecHatch Specs badge synchronized with the verified spec count
rejected:
- Leave the README.md specs badge static or update it only occasionally by hand
- Hardcode an approximate spec count instead of matching spechatch verify output
reason: The README.md badge (`spechatch specs-<N> verified`) is a public proof point of SpecHatch dogfooding itself. Whenever new specs, epics, bugfixes, or hotfixes are added or shipped, `<N>` in README.md MUST be updated to match the exact verified count reported by `spechatch verify` (and `spechatch status --json` `summary.total`).
scope:
- README.md
- specs/**
version: 0.138.0
created: 2026-12-29 15:52
updated: 2026-12-29 15:56
---

# DEC-0002 — Always keep the `README.md` SpecHatch Specs badge synchronized with the verified spec count

## 1. Context & Rationale

The `README.md` badge (`[![SpecHatch Specs](https://img.shields.io/badge/spechatch%20specs-<N>%20verified-10b981...)]`) is a public proof point of SpecHatch dogfooding itself. Whenever specs, epics, bugfixes, or hotfixes are added or shipped, `<N>` in `README.md` MUST be updated to match the exact verified count reported by `spechatch verify` (and `summary.total` in `spechatch status --json`) so public documentation never drifts behind the live roadmap.

## 2. Rejected Alternatives

- Leave the `README.md` specs badge static or update it only occasionally by hand
- Hardcode an approximate spec count instead of matching `spechatch verify` output

## 3. Consequences & Scope

- **Governed Paths:** `README.md`, `specs/**`
- **Operational Rule:** Before committing any newly added or completed spec/epic/bugfix/hotfix, update `spechatch%20specs-<N>%20verified` in `README.md` to match `spechatch verify` (`247` as of `v0.138.0`).
