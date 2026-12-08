# VHS script for Clip #5: Brownfield Migration (Scattered IDE Rules -> 1 Canonical Source)
Output "media/clips/brownfield-import/clip5-brownfield-import.gif"
Output "media/clips/brownfield-import/clip5-brownfield-import.mp4"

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
Type "rm -rf /tmp/spechatch-clip5 && mkdir -p /tmp/spechatch-clip5/.cursor/rules /tmp/spechatch-clip5/.github && cd /tmp/spechatch-clip5"
Enter
Type "spechatch init --project acme-api >/dev/null"
Enter
Type "cat <<'EOF' > .cursor/rules/python-style.mdc"
Enter
Type "---"
Enter
Type "description: Python style conventions"
Enter
Type 'globs: ["**/*.py"]'
Enter
Type "alwaysApply: false"
Enter
Type "---"
Enter
Type "Always use ruff and mypy strict typing."
Enter
Type "EOF"
Enter
Type "cat <<'EOF' > CLAUDE.md"
Enter
Type "# Project Conventions"
Enter
Type "Always run pytest before committing changes."
Enter
Type "EOF"
Enter
Type "cat <<'EOF' > .github/copilot-instructions.md"
Enter
Type "Always use ruff and mypy strict typing."
Enter
Type "EOF"
Enter
Type "clear"
Enter
Sleep 500ms
Show

Type "# 1. Existing repo with scattered (and duplicated) AI IDE rules"
Enter
Sleep 400ms
Type "ls -1 .cursor/rules/python-style.mdc CLAUDE.md .github/copilot-instructions.md"
Enter
Sleep 2600ms

Type "# 2. Preview migration + automatic cross-IDE deduplication"
Enter
Sleep 400ms
Type "spechatch agents import --dry-run"
Enter
Sleep 3600ms

Type "# 3. Import into one canonical source (.spechatch/agents/)"
Enter
Sleep 400ms
Type "spechatch agents import && ls -1 .spechatch/agents/rules/"
Enter
Sleep 4200ms
