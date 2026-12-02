# 000047 — Technical Plan

1. Add `UpdateUserRequest` and `UpdateProjectRequest` in `src/spechatch/incubator/models.py`.
2. Add `PATCH /api/spechatch/v1/users/{user_id}` (with last-active-superuser guard + audit log) and `PATCH /api/spechatch/v1/projects/{slug}` (`min_role="owner"` + audit log) in `src/spechatch/incubator/routes_auth.py`.
3. Add user, API key, project, member, and audit client methods (plus `resolve_user_id`) to `IncubatorClient` in `src/spechatch/client.py`.
4. Extend `spechatch incubator` in `src/spechatch/cli.py` with `user`, `key`, `project`, `member`, and `audit` subcommands, and update `src/spechatch/manpage.py` and `README.md`.
5. Add unit tests in `tests/test_incubator_mgmt_cli.py`.
