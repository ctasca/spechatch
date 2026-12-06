# 000063 — Tasks

- [x] **T1:** Add `OrgAgentPack` model in `src/spechatch/incubator/models.py` and Alembic migration `0009_org_agent_packs.py`.
- [x] **T2:** Implement `src/spechatch/incubator/routes_orgs.py` (`POST/GET/DELETE /api/spechatch/v1/orgs/packs`) and mount it in `src/spechatch/incubator/app.py`.
- [x] **T3:** Add org-pack client methods in `src/spechatch/client.py`, pack collect/install helpers in `src/spechatch/agent_compiler.py`, CLI `agents push|pull|registry` in `src/spechatch/cli.py`, and regenerate `docs/cli-reference.md`.
- [x] **T4:** Add tests in `tests/test_incubator_org_packs.py` covering AC-1 through AC-4.
