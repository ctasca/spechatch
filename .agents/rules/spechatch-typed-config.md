---
trigger: always_on
---
<!-- managed-by: spechatch -->

Centralize runtime environment variables in a typed configuration module in `spechatch`.

## Rules:
- Never scatter raw environment reads (`os.environ`, `os.getenv`, `process.env`) across business logic.
- Define every runtime environment variable as a typed field in a single settings/config module (e.g., `pydantic-settings`, `zod`/`t3-env`, `envconfig`).
- Keep `.env.example` and configuration documentation synchronized whenever adding or renaming environment variables.
