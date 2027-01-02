---
id: NTH-0006
kind: nice-to-have
title: Expand Opt-In Methodology and Tooling Catalog Packs (API Design, Migrations,
  Docker, Observability, Enterprise Stacks)
status: draft
created: 2027-01-02 12:41
updated: 2027-01-02 12:41
tests:
  required: false
---

# NTH-0006 — Expand Opt-In Methodology and Tooling Catalog Packs (API Design, Migrations, Docker, Observability, Enterprise Stacks)

## 1. Desire

After `E-0015` (`v0.147.0`), SpecHatch's `core` skill tier is feature-complete (~97% Zero-CLI coverage). The next high-value expansion is adding **opt-in** `methodology` and `tooling` catalog packs (0 default token overhead) across all 5 locales (`en-US`, `it-IT`, `es-ES`, `fr-FR`, `de-DE`) to address the top real-world AI coding agent failure modes and broaden enterprise stack support:

### Wave 1 — Highest Production Impact (Opt-In)
- **`spechatch-api-design` (skill) + `api-contracts` (rule):** Contract-first REST/GraphQL/RPC design in `plan.md`, backward-compatibility guardrails, RFC 7807 error envelopes, idempotency keys, pagination, and `DEC-*` for breaking changes.
- **`spechatch-migration-plan` (skill):** Counterpart workflow skill for the existing `sql-migrations` rule pack — zero-downtime expand-and-contract migrations, lock-safe indexing (`CONCURRENTLY`), idempotent backfills, and rollback verification.
- **`docker-hardening` (`tooling` rule + `scanner.py` auto-detect on `Dockerfile`):** Multi-stage builds, non-root `USER`, digest-pinned base images (`@sha256:...`), `.dockerignore` hygiene, and zero secrets in build args/layers.

### Wave 2 — Reliability & Enterprise Stacks (Opt-In)
- **Methodology rules:**
  - `observability`: structured logging with correlation/request IDs, no bare `print()`/`console.log()`, no PII/secrets in logs.
  - `async-concurrency`: no blocking I/O in async loops, release DB sessions before external HTTP/SSE calls, idempotent handlers/webhooks.
  - `error-handling`: typed domain vs. infrastructure errors, explicit timeouts on outbound HTTP/DB/subprocess calls, fail-closed auth checks.
- **Methodology skills:**
  - `spechatch-performance-audit`: measure-first profiling workflow (baseline latency/query count → fix N+1, missing indexes, unbounded queries → before/after evidence).
  - `spechatch-dependency-upgrade`: safe major runtime/framework upgrades with CVE scan (`spechatch security scan`), lockfile sync, characterization tests, and `DEC-*` rationale.
- **Tooling rules (`scanner.py` auto-detect):**
  - `php-composer` (PHP 8.2+ `strict_types`, Composer lockfile, PHPStan/Psalm, PHPUnit — aligns with SpecHatch's existing PHP anti-fake-green linter).
  - `java-jvm` (Java/Kotlin `./mvnw`/`./gradlew`, Spotless/Checkstyle, JUnit 5, immutability/null-safety).

### Non-Goals
- Do **not** add more `core` default skills or fast-churn framework micro-packs (`nextjs-app-router`, `tailwind-v4`, `prisma-v6`) to the built-in 5-locale catalog (those belong in Tier 3 custom packs and `spechatch agents market`).

## 2. Why Later

The `v0.147.0` catalog (`34` skills + `20` rule packs) already delivers near-complete Zero-CLI coverage and healthy token budgets. Keeping these opt-in packs in `nice-to-have` avoids premature 5-locale maintenance overhead while capturing the exact prioritized roadmap.

## 3. Trigger to Promote

Promote Wave 1 (or individual packs) to a `spec` or `epic` via `spechatch promote NTH-0006 --to spec|epic` when expanding catalog breadth for enterprise adoption, onboarding PHP/JVM/Docker teams, or publishing a major "Production Guardrails" release.
