# VHS script for Clip #3: Multi-Agent Coordination via Incubator + Auto-Sync
Output "media/clips/incubator-team-sync/clip3-incubator-team-sync.gif"
Output "media/clips/incubator-team-sync/clip3-incubator-team-sync.mp4"

Set Shell "bash"
Set FontSize 18
Set Width 1200
Set Height 680
Set Padding 24
Set Theme "Catppuccin Mocha"
Set WindowBar Colorful
Set TypingSpeed 38ms

Hide
Type 'unset http_proxy https_proxy HTTP_PROXY HTTPS_PROXY ALL_PROXY all_proxy'
Enter
Type 'export PATH="$PWD/.venv/bin:$PATH"'
Enter
Type "export PS1='$ '"
Enter
Type "rm -rf /tmp/spechatch-clip3 && mkdir -p /tmp/spechatch-clip3/repo && cd /tmp/spechatch-clip3/repo"
Enter
Type "export SPECHATCH_DATABASE_URL=sqlite:////tmp/spechatch-clip3/incubator.db"
Enter
Type "export SPECHATCH_AUTH_ENABLED=false"
Enter
Type "export SPECHATCH_URL=http://127.0.0.1:18787"
Enter
Type "export SPECHATCH_INCUBATOR_AUTO_SYNC=true"
Enter
Type "spechatch init --project acme-api >/dev/null && spechatch constitute >/dev/null"
Enter
Type "spechatch serve --host 127.0.0.1 --port 18787 >/tmp/spechatch-clip3/server.log 2>&1 &"
Enter
Type "SRV_PID=$!; trap 'kill $SRV_PID 2>/dev/null || true' EXIT"
Enter
Sleep 2500ms
Type 'spechatch incubator project create acme-api --name "Acme API" >/dev/null'
Enter
Sleep 500ms
Type "clear"
Enter
Sleep 500ms
Show

Type "# 1. Check live Incubator health (works across CLI + 19-tool MCP server)"
Enter
Sleep 400ms
Type "spechatch healthcheck"
Enter
Sleep 2400ms

Type "# 2. Allocate atomic cross-branch epic & child spec (auto-synced)"
Enter
Sleep 400ms
Type 'spechatch new epic "Payments" --remote && spechatch new spec "Stripe Checkout" --epic E-0001 --remote'
Enter
Sleep 3600ms

Type "# 3. Acquire an advisory lease so parallel AI agents never collide"
Enter
Sleep 400ms
Type "spechatch claim 000001 --ttl 1800"
Enter
Sleep 2800ms

Type "# 4. Query live epic roll-up progress & unblocked next specs"
Enter
Sleep 400ms
Type "spechatch epic status E-0001"
Enter
Sleep 4000ms
