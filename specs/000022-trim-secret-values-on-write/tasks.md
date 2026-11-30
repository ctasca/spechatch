# 000022 — Atomic Tasks

- [x] **T1 — Trim secret values in `put_secret` (`src/spechatch/secrets.py`):** Strip leading/trailing whitespace before empty check and `.env` serialization (covering both `put_secret` and `edit_secret`).
- [x] **T2 — Add unit tests (`tests/test_secrets.py`):** Cover leading/trailing whitespace/newlines, internal whitespace preservation, `edit_secret` trimming, and whitespace-only rejection.
