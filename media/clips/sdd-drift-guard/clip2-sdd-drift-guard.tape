# VHS script for Clip #2: Catch Spec Ambiguity & Code Drift Before Commit
Output "media/clips/sdd-drift-guard/clip2-sdd-drift-guard.gif"
Output "media/clips/sdd-drift-guard/clip2-sdd-drift-guard.mp4"

Set Shell "bash"
Set FontSize 18
Set Width 1200
Set Height 680
Set Padding 24
Set Theme "Catppuccin Mocha"
Set WindowBar Colorful
Set TypingSpeed 38ms

Hide
Type 'export PATH="$PWD/.venv/bin:$PATH"'
Enter
Type "export PS1='$ '"
Enter
Type "rm -rf /tmp/spechatch-clip2 && mkdir -p /tmp/spechatch-clip2/src/api /tmp/spechatch-clip2/tests && cd /tmp/spechatch-clip2"
Enter
Type 'git init -q && git config user.email "dev@acme.io" && git config user.name "Dev"'
Enter
Type "spechatch init --project acme-api >/dev/null && spechatch constitute >/dev/null"
Enter
Type 'spechatch new spec "JWT Auth" >/dev/null && spechatch new spec "Add API Rate Limiting" >/dev/null'
Enter
Type "cat <<'EOF' > specs/000001-jwt-auth/specification.md"
Enter
Type "---"
Enter
Type "id: '000001'"
Enter
Type "kind: spec"
Enter
Type "title: JWT Auth"
Enter
Type "status: done"
Enter
Type "files:"
Enter
Type "  - src/api/auth.py"
Enter
Type "tests:"
Enter
Type "  required: true"
Enter
Type "  files:"
Enter
Type "    - tests/test_auth.py"
Enter
Type "---"
Enter
Type "# 000001 — JWT Auth"
Enter
Type "- [x] **AC-1:** **GIVEN** a valid token, **WHEN** calling `/api/*`, **THEN** access is granted."
Enter
Type "EOF"
Enter
Type "cat <<'EOF' > specs/000002-add-api-rate-limiting/specification.md"
Enter
Type "---"
Enter
Type "id: '000002'"
Enter
Type "kind: spec"
Enter
Type "title: Add API Rate Limiting"
Enter
Type "status: draft"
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
Type "# 000002 — Add API Rate Limiting"
Enter
Type "## Problem Statement"
Enter
Type "Enforce rate limits on `/api/*`. [NEEDS CLARIFICATION: Per-IP or per-API-key?]"
Enter
Type "## Acceptance Criteria"
Enter
Type "- [ ] **AC-1:** **GIVEN** a client under limit, **WHEN** calling `/api/*`, **THEN** 200 OK."
Enter
Type "## Out of Scope"
Enter
Type "- Multi-region Redis sync."
Enter
Type "EOF"
Enter
Type "touch src/api/auth.py src/api/rate_limit.py tests/test_auth.py tests/test_rate_limit.py"
Enter
Type "spechatch roadmap sync >/dev/null && git add . && git commit -q -m init"
Enter
Type "clear"
Enter
Sleep 500ms
Show

Type "# 1. Catch unresolved ambiguity BEFORE an AI agent writes code"
Enter
Sleep 400ms
Type "spechatch clarify 000002"
Enter
Sleep 3400ms

Type "# 2. Resolve ambiguity & promote spec to clarified"
Enter
Sleep 400ms
Type 'spechatch clarify 000002 --answer "1=Per API key (60 req/min)" --mark-clarified'
Enter
Sleep 3400ms

Type "# 3. Block silent code drift on completed specs before commit"
Enter
Sleep 400ms
Type 'echo "# quick hack" >> src/api/auth.py && git add src/api/auth.py && spechatch verify --staged'
Enter
Sleep 4400ms
