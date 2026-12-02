# 000012 — Atomic Tasks

- [x] **T1 — Migration `0005` & `ProjectSettings` Model:** Add `migrations/versions/0005_project_settings.py` and `ProjectSettings` + schemas in `src/spechatch/incubator/models.py`.
- [x] **T2 — Security Hardening & DB Project Settings Routes:** Block prefixed `auth_enabled` override in `settings.py`, add `GET/PATCH /settings` + `max_lease_ttl_seconds` enforcement, and seed defaults on `POST /projects`.
- [x] **T3 — `spechatch admin init`, `serve` Guard, Client & README:** Add non-loopback open-mode guard on `serve`, add `spechatch admin init`, add client methods, and update `README.md`.
- [x] **T4 — Tests & Verification:** Add `tests/test_incubator_security_and_settings.py`, expand migration tests, and verify `make check` & `spechatch verify`.
