# 000063 — Technical Plan

## 1. Architecture & Modules

1. **`src/spechatch/incubator/models.py` & `migrations/versions/0009_org_agent_packs.py`**
   - Add `OrgAgentPack` SQLModel table with `UniqueConstraint("name", "version")`, explicit `sa.String(length=...)` lengths for MySQL/InnoDB compatibility, and `0009_org_agent_packs.py` migration.
2. **`src/spechatch/incubator/routes_orgs.py` & `app.py`**
   - Implement `POST /orgs/packs`, `GET /orgs/packs`, `GET /orgs/packs/{name}`, `DELETE /orgs/packs/{name}/{version}` mounted under `/api/spechatch/v1`.
   - Enforce RBAC (`superuser` or `owner`/`maintainer` membership in any project for publish; any authenticated user for list/pull; `superuser` for delete; open in open mode).
   - Run server-side Layer 1 security audit (`_scan_text_block`) and deterministic `compute_pack_sha256(files)`.
3. **`src/spechatch/client.py` & `src/spechatch/agent_compiler.py`**
   - Add `publish_org_pack`, `list_org_packs`, `get_org_pack`, `delete_org_pack` on `IncubatorClient`.
   - Add `compute_pack_sha256`, `collect_pack_files_for_push`, and `install_org_pack_locally` in `agent_compiler.py`.
4. **`src/spechatch/cli.py` (+ `docs/cli-reference.md`)**
   - Add `push`, `pull`, and `registry` subcommands under `spechatch agents` and regenerate `docs/cli-reference.md`.

## 2. Data Contracts & Dependencies

- **Endpoints:**
  - `POST /api/spechatch/v1/orgs/packs` → `OrgPackView` (`201`)
  - `GET /api/spechatch/v1/orgs/packs` → `list[OrgPackSummary]` (`200`)
  - `GET /api/spechatch/v1/orgs/packs/{name}` → `OrgPackView` (`200`)
  - `DELETE /api/spechatch/v1/orgs/packs/{name}/{version}` → `{"deleted": true}` (`200`)
- **No new external dependencies.**

## 3. Test Strategy

- `tests/test_incubator_org_packs.py`: RBAC (`403` for developer/viewer publish, `201` for maintainer/superuser, `200` pull for viewer), server-side security gate (`400`), checksum verification, and end-to-end CLI `push` → `registry` → `pull --sync`.
- `tests/test_incubator_migrations.py`: verifies `0009_org_agent_packs` upgrades cleanly.
- `tests/test_readme_docs.py`: verifies `docs/cli-reference.md` matches `cli.py`.
