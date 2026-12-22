# Project Governance

## Maintainer Model

`spechatch` is currently maintained under a **Benevolent Maintainer** governance model led by Carlo Tasca (`@ctasca`), with transparent, spec-driven decision-making recorded in Git.

## Architectural & Feature Decisions

- **Specifications (`specs/`):** All non-trivial features, bugfixes, hotfixes, and epics are proposed, clarified, and approved as versioned Markdown specifications before implementation.
- **Architectural Decisions (`DEC-*`):** Significant technical choices and rejected alternatives are recorded in `specs/decisions/` (`spechatch decisions list`) and preserved in `specs/ROADMAP.md`.
- **Human Checkpoints:** AI agents may draft, clarify, implement, and test bounded changes, but human maintainers hold exclusive authority to approve specifications (`approved`), mark work complete (`done`), merge pull requests, and cut releases.

## Becoming a Maintainer

Contributors who consistently submit well-tested, spec-compliant pull requests and participate constructively in issue triage and code review may be invited to become co-maintainers with commit and release privileges.

## Continuity & Succession

- All source code, specifications, decisions, documentation, and release workflows live openly in Git under the [MIT License](LICENSE).
- If the primary maintainer becomes unavailable, active co-maintainers or community forks may continue development cleanly under the MIT License without proprietary lock-in.

## Code of Conduct

All maintainers and contributors are bound by our [Code of Conduct](CODE_OF_CONDUCT.md).
