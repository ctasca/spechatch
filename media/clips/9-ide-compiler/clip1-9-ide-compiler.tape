# VHS script for Clip #1: Universal Agent Compiler (1 rule -> 9 AI IDEs + drift check)
Output "media/clips/9-ide-compiler/clip1-9-ide-compiler.gif"
Output "media/clips/9-ide-compiler/clip1-9-ide-compiler.mp4"

Set Shell "bash"
Set FontSize 18
Set Width 1180
Set Height 680
Set Padding 24
Set Theme "Catppuccin Mocha"
Set WindowBar Colorful
Set TypingSpeed 40ms

Hide
Type 'export PATH="$PWD/.venv/bin:$PATH"'
Enter
Type "export PS1='$ '"
Enter
Type "rm -rf /tmp/spechatch-clip1 && mkdir -p /tmp/spechatch-clip1/.spechatch/agents/rules && cd /tmp/spechatch-clip1"
Enter
Type "spechatch init --project acme-api >/dev/null"
Enter
Type "spechatch config set agents.compiler.enabled true >/dev/null"
Enter
Type "spechatch config set agents.targets antigravity,cursor,claude,codex,copilot,windsurf,cline,roo,continue >/dev/null"
Enter
Type "spechatch config set agents.skills '[]' >/dev/null && spechatch config set agents.rule_packs '[]' >/dev/null"
Enter
Type "cat <<'EOF' > .spechatch/agents/rules/python-typing.md"
Enter
Type "---"
Enter
Type "name: python-typing"
Enter
Type "kind: rule"
Enter
Type "scope: glob"
Enter
Type 'globs: ["**/*.py"]'
Enter
Type "description: Enforce strict mypy typing and pydantic-settings"
Enter
Type "priority: 10"
Enter
Type "---"
Enter
Type ""
Enter
Type "Always annotate function signatures with Python 3.11+ types."
Enter
Type 'Read environment variables via `get_settings()`, never raw `os.getenv`.'
Enter
Type "EOF"
Enter
Type "clear"
Enter
Sleep 500ms
Show

Type "# 1. Write your rule ONCE (canonical source)"
Enter
Sleep 400ms
Type "cat .spechatch/agents/rules/python-typing.md"
Enter
Sleep 3200ms

Type "# 2. Compile deterministically to 9 AI IDEs (+ security gate)"
Enter
Sleep 400ms
Type "spechatch agents sync"
Enter
Sleep 3800ms

Type "# 3. Catch manual edits / IDE drift before committing"
Enter
Sleep 400ms
Type 'echo "# manual edit" >> .cursor/rules/python-typing.mdc && spechatch agents check'
Enter
Sleep 4200ms
