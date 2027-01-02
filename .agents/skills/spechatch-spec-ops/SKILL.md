---
name: spechatch-spec-ops
description: "Zero-CLI spec maintenance & recovery: promote BS-*/NTH-* specs, open living revisions (revise), clear needs_revalidation (revalidate), resolve duplicate ID/ROADMAP merge conflicts (resolve), and sync offline DRAFT-* specs."
---
<!-- managed-by: spechatch -->

# Zero-CLI Spec Maintenance & Recovery Skill (spechatch)

Handle spec promotions, post-merge living revisions, upstream revalidations, merge conflict recovery, and offline Incubator sync in `spechatch` without memorizing CLI flags.

## Workflow
1. **Promote Brainstorms & Nice-to-Haves (`spechatch promote`):** Convert an approved `BS-*` or `NTH-*` document under `specs` into a full `spec` or `epic` via `spechatch promote <ID> --to spec|epic`, then fill in BDD `GIVEN / WHEN / THEN` ACs and run `spechatch_clarify`.
2. **Open Living Revisions (`spechatch revise`):** For post-merge behavioral changes on a shipped spec, open a revision with a Change Delta via `spechatch revise <ID>` (or `spechatch_spec_lifecycle(action="revise", spec_id=...)`) before modifying code.
3. **Review Upstream Invalidations (`spechatch revalidate`):** When a downstream spec is flagged `needs_revalidation`, inspect the upstream spec diff, confirm downstream ACs/tests still hold, and clear the flag via `spechatch revalidate <ID>`.
4. **Resolve Merge Conflicts Deterministically (`spechatch resolve`):** Never hand-edit `specs/ROADMAP.md` or renumber colliding IDs after a merge — run `spechatch resolve` to reallocate duplicate IDs and regenerate `specs/ROADMAP.md` cleanly.
5. **Reconcile Offline Specs (`spechatch sync` / `spechatch bootstrap`):** Reconcile offline `DRAFT-*` specs with the Incubator via `spechatch sync`, or seed a fresh Incubator ledger from existing specs on disk via `spechatch bootstrap`.
