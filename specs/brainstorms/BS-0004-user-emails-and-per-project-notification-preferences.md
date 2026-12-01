---
id: BS-0004
kind: brainstorm
title: User Emails and Per-Project Notification Preferences
status: deferred
authors:
- ctasca
created: '2026-12-01 12:24'
updated: '2026-12-01 14:15'
tests:
  required: false
---

# BS-0004 — User Emails and Per-Project Notification Preferences

## 1. Problem

Currently, `User` accounts in the Incubator (`src/spechatch/incubator/models.py`) only store `username`, `password_hash`, and `is_superuser` — there is **no `email` field** and **no per-project user notification configuration**.

For teams using the multi-project Incubator, project maintainers and developers may want direct human notifications (e.g., via email) when important events happen in projects they belong to — such as:
- A shipped spec regresses in CI (`spec.regressed`).
- A spec is awaiting human approval (`spec.ready_for_review` / `approve`).
- A spec they own or watch is claimed, approved, revised, or unblocked (`epic.unblocked`).

Because this introduces user PII (`email`), Alembic database migrations, opt-in/opt-out preferences, and an outbound email transport (SMTP / transactional email API), it is intentionally decoupled from machine-to-machine HTTP webhooks (`BS-0003`) while subscribing to the same `IncubatorEvent` bus.

---

## 2. Options Considered

1. **Option A — Optional `User.email` + Project-Level Broadcast Toggle + Pluggable Email Transport (Recommended)**
   - **Data Model (Alembic migration)**:
     - Add nullable, validated `email: str | None` to `User` (optional so existing CLI/solo setups remain zero-friction).
     - Add project-level notification config (`Project.notify_members_enabled: bool = False`, default event filter list) **and** per-membership opt-in/opt-out (`ProjectMembership.notify_enabled: bool = True`, `notify_events_json: str | None`) so users can mute noisy projects or subscribe only to `spec.regressed` / `spec.approved`.
   - **Configuration (`SpechatchSettings` via `pydantic-settings`)**:
     - Typed `SPECHATCH_SMTP_HOST`, `SPECHATCH_SMTP_PORT`, `SPECHATCH_SMTP_USERNAME`, `SPECHATCH_SMTP_PASSWORD`, `SPECHATCH_SMTP_FROM`, `SPECHATCH_SMTP_TLS` (or optional provider webhook/Resend API adapter).
     - Completely disabled when unconfigured (graceful no-op, zero runtime errors in local/solo mode).
   - **CLI & Admin UX**:
     - `spechatch admin create-user <username> [--email user@example.com]` and `spechatch admin update-user <username> --email ...`.
     - `spechatch project notify --enable|--disable --events ...` (project-level toggle for maintainers/owners).
     - Per-user preference endpoint (`PATCH /api/spechatch/v1/projects/{slug}/notifications/me`).
   - **Delivery**:
     - Dispatched asynchronously via FastAPI `BackgroundTasks` from the same `IncubatorEvent` lifecycle hook as `BS-0003`, skipping the actor who triggered the event (no self-spam) and skipping users without a configured email.

2. **Option B — Delegate All Human Notifications to Webhooks (Slack / Email Bridge)**
   - Do not add `User.email` or SMTP to `spechatch`; expect teams to route `BS-0003` webhooks into Slack, PagerDuty, or Zapier/n8n for email alerts.
   - *Pros*: Zero PII in Incubator DB, zero SMTP configuration or deliverability maintenance.
   - *Cons*: Less turnkey for teams that don't run external automation bridges and want built-in email alerts per project member.

3. **Option C — Full Digest & Notification Center (Email + In-App Inbox + Scheduled Digests)**
   - Add a persistent per-user notification inbox table, read/unread state, and scheduled daily/weekly email digests.
   - *Pros*: Rich UX once the Web Board (Phase 7) ships.
   - *Cons*: Heavy scope before Phase 7 exists; requires a background scheduler.

---

## 3. Recommendation

Start with **Option A** (keeping `User.email` strictly optional and notifications opt-in per project), sequenced **after `BS-0003`** so both webhooks and email notifications share a single unified `IncubatorEvent` dispatch pipeline.

---

## 4. Open Questions

- Should project-level member notifications be **opt-in** per project (`notify_members_enabled=False` by default) to prevent unexpected email bursts when SMTP is configured?
- Should v1 support **SMTP only** (stdlib `smtplib` + `email.message.EmailMessage`, zero new dependencies) or also a hosted API adapter (e.g., Resend / SendGrid)?
- Should the actor who triggered an event (e.g., the developer who ran `spechatch approve`) be excluded from receiving an email for their own action?
- Should `User.email` enforce uniqueness across users or allow duplicate emails (e.g., shared team/bot accounts)?
