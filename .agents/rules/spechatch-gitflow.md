---
trigger: always_on
---
<!-- managed-by: spechatch -->

Never make implementations directly on `main` or `develop` in `spechatch`.

## Rules:
- Always branch out from `develop` using GitFlow naming (`feature/...`, `bugfix/...`, `hotfix/...`, `chore/...`).
- Keep commits atomic and formatted with Conventional Commits (`feat:`, `fix:`, `chore:`, `docs:`).
