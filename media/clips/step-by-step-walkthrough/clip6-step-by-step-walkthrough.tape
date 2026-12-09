# VHS script for Clip #6: Zero to Shipped Feature — Complete Step-by-Step Walkthrough
Output "media/clips/step-by-step-walkthrough/clip6-step-by-step-walkthrough.gif"
Output "media/clips/step-by-step-walkthrough/clip6-step-by-step-walkthrough.mp4"

Set Shell "bash"
Set FontSize 18
Set Width 1200
Set Height 680
Set Padding 24
Set Theme "Catppuccin Mocha"
Set WindowBar Colorful
Set TypingSpeed 34ms

Hide
Type 'export PATH="$PWD/.venv/bin:$PATH"'
Enter
Type "export PS1='$ '"
Enter
Type "rm -rf /tmp/acme-api && mkdir -p /tmp/acme-api/src/api /tmp/acme-api/tests && cd /tmp/acme-api"
Enter
Type 'git init -q && git config user.email "dev@acme.io" && git config user.name "Dev"'
Enter
Type 'printf "[project]\nname = \"acme-api\"\nversion = \"0.1.0\"\n" > pyproject.toml'
Enter
Type 'printf "test:\n\tpytest\n" > Makefile'
Enter
Type "touch src/api/rate_limit.py tests/test_rate_limit.py"
Enter
Type "clear"
Enter
Sleep 500ms
Show

# Screen 1: Stage 1-2 — Bootstrap, Constitution & CLI Config
Type "# Stage 1-2: Bootstrap repo, constitution & schema-validated config"
Enter
Sleep 350ms
Type "spechatch init --scan && spechatch constitute --scan"
Enter
Sleep 2200ms

Type "spechatch config set agents.compiler.enabled true"
Enter
Sleep 1400ms

Type "spechatch config add agents.targets cursor claude copilot"
Enter
Sleep 2600ms

Hide
Type "clear"
Enter
Sleep 250ms
Show

# Screen 2: Stage 3 — Compile Rules & Skills to Every AI IDE
Type "# Stage 3: Compile rules & skills across Antigravity, Cursor, Claude & Copilot"
Enter
Sleep 350ms
Type "spechatch agents sync"
Enter
Sleep 3600ms

Hide
Type "clear"
Enter
Sleep 250ms
Show

# Screen 3: Stage 4-6 — Author Spec, Catch Ambiguity & Inspect Next Step
Type "# Stage 4-5: Author spec & catch ambiguities BEFORE an agent writes code"
Enter
Sleep 350ms
Type 'spechatch new spec "Add API rate limiting"'
Enter
Sleep 1800ms

Type "spechatch clarify 000001"
Enter
Sleep 2600ms

Type "spechatch step 000001"
Enter
Sleep 2400ms

# Simulate agent completing implementation & updating spec/tasks to done
Hide
Type "cat <<'EOF' > specs/000001-add-api-rate-limiting/specification.md"
Enter
Type "---"
Enter
Type "id: '000001'"
Enter
Type "kind: spec"
Enter
Type "title: Add API rate limiting"
Enter
Type "status: done"
Enter
Type "version: 0.1.0"
Enter
Type "authors:"
Enter
Type "  - ctasca"
Enter
Type "created: '2026-12-09 13:20'"
Enter
Type "updated: '2026-12-09 13:25'"
Enter
Type "files:"
Enter
Type "  - src/api/rate_limit.py"
Enter
Type "tests:"
Enter
Type "  required: true"
Enter
Type "  files:"
Enter
Type "    - tests/test_rate_limit.py"
Enter
Type "---"
Enter
Type "# 000001 — Add API rate limiting"
Enter
Type "## Problem Statement"
Enter
Type "Protects public API endpoints with per-API-key token bucket rate limiting (60 req/min) and standard 429 Retry-After headers."
Enter
Type "## Acceptance Criteria"
Enter
Type "- [x] **AC-1:** **GIVEN** a client exceeding 60 req/min, **WHEN** calling /api/*, **THEN** HTTP 429 with Retry-After is returned."
Enter
Type "EOF"
Enter
Type "cat <<'EOF' > specs/000001-add-api-rate-limiting/tasks.md"
Enter
Type "# Tasks — 000001"
Enter
Type "- [x] **T-1:** Implement token bucket rate limiter in src/api/rate_limit.py"
Enter
Type "- [x] **T-2:** Add unit tests in tests/test_rate_limit.py"
Enter
Type "EOF"
Enter
Type "clear"
Enter
Sleep 300ms
Show

# Screen 4: Stage 7-8 — Sync Roadmap, Verify Zero Drift & Stakeholder Digest
Type "# Stage 7-8: Sync roadmap, verify zero drift & generate stakeholder summary"
Enter
Sleep 350ms
Type "spechatch roadmap sync && spechatch verify"
Enter
Sleep 2400ms

Type "spechatch roadmap summarize --audience stakeholders --format text"
Enter
Sleep 4800ms
