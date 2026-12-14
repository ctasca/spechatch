# VHS script for Clip #8: Guided 0-to-Hero Setup Wizard (`spechatch setup`)
Output "media/clips/setup-wizard/clip8-setup-wizard.gif"
Output "media/clips/setup-wizard/clip8-setup-wizard.mp4"

Set Shell "bash"
Set FontSize 18
Set Width 1200
Set Height 680
Set Padding 24
Set Theme "Catppuccin Mocha"
Set WindowBar Colorful
Set TypingSpeed 36ms

Hide
Type 'export PATH="$PWD/.venv/bin:$PATH"'
Enter
Type "export SPECHATCH_INCUBATOR_AUTO_SYNC=false"
Enter
Type "export PS1='$ '"
Enter
Type "rm -rf /tmp/acme-service && mkdir -p /tmp/acme-service/src /tmp/acme-service/tests && cd /tmp/acme-service"
Enter
Type 'git init -q && git config user.email "dev@acme.io" && git config user.name "Dev"'
Enter
Type 'printf "[project]\nname = \"acme-service\"\nversion = \"0.1.0\"\n" > pyproject.toml'
Enter
Type 'printf "test:\n\tpytest\n" > Makefile'
Enter
Type "clear"
Enter
Sleep 500ms
Show

# Screen 1: Interactive 7-step 0-to-hero setup wizard
Type "# 1. Zero-to-hero interactive setup wizard (constitution + blueprint + IDEs + hooks + MCP)"
Enter
Sleep 350ms
Type "spechatch setup"
Enter
Sleep 1200ms

# Step 1: Project name, locale, enforcement mode (accept defaults)
Enter
Sleep 500ms
Enter
Sleep 500ms
Enter
Sleep 700ms

# Step 2: Generate constitution + scaffold Architecture Blueprint
Type "y"
Enter
Sleep 500ms
Type "y"
Enter
Sleep 500ms
Enter
Sleep 500ms
Enter
Sleep 800ms

# Step 3: Select AI IDEs (Antigravity, Cursor, Claude) & keep standard sync
Type "1,2,3"
Enter
Sleep 600ms
Type "n"
Enter
Sleep 700ms

# Step 4: Optional packs (accept core defaults)
Enter
Sleep 1100ms

# Step 5: Install Git pre-commit hook & MCP profile (full)
Type "y"
Enter
Sleep 600ms
Enter
Sleep 1400ms

# Step 6: Skip optional Incubator for local-first setup
Type "n"
Enter
Sleep 3600ms

Hide
Type "clear"
Enter
Sleep 250ms
Show

# Screen 2: Shareable, secret-free onboarding summary
Type "# 2. Generate a secret-free onboarding summary (text, markdown, or json)"
Enter
Sleep 350ms
Type "spechatch setup summarize"
Enter
Sleep 3800ms

Hide
Type "clear"
Enter
Sleep 250ms
Show

# Screen 3: Morning status cockpit confirming everything is healthy
Type "# 3. Ready to build — check your repo health anytime with spechatch status"
Enter
Sleep 350ms
Type "spechatch status"
Enter
Sleep 3600ms
