.PHONY: help test test-incubator-concurrency lint format typecheck check bump-version build-wheel refresh-zsh-completion

WHEELS_DIR ?= dist/wheels

# ANSI color codes
CYAN    := \033[1;36m
GREEN   := \033[0;32m
YELLOW  := \033[1;33m
BLUE    := \033[1;34m
RESET   := \033[0m

help:
	@printf "$(YELLOW)spechatch$(RESET) - Available commands:\n\n"
	@printf "  $(CYAN)%-24s$(RESET) %s\n" "make test" "Run unit tests with pytest"
	@printf "  $(CYAN)%-24s$(RESET) %s\n" "make test-incubator-concurrency" "Run 5-dev MCP/Incubator/Board simulation on SQLite, Postgres, MySQL & MariaDB (Docker)"
	@printf "  $(CYAN)%-24s$(RESET) %s\n" "make lint" "Check code style and lint with ruff"
	@printf "  $(CYAN)%-24s$(RESET) %s\n" "make format" "Auto-fix lint issues and format code with ruff"
	@printf "  $(CYAN)%-24s$(RESET) %s\n" "make typecheck" "Run type checking with mypy"
	@printf "  $(CYAN)%-24s$(RESET) %s\n" "make check" "Run linting, type checking, and tests"
	@printf "  $(CYAN)%-24s$(RESET) %s\n" "make bump-version" "Bump SemVer version across manifests (PART=patch|minor|major or VERSION=x.y.z)"
	@printf "  $(CYAN)%-24s$(RESET) %s\n" "make build-wheel" "Build spechatch Python wheel in dist/wheels/"
	@printf "  $(CYAN)%-24s$(RESET) %s\n" "make refresh-zsh-completion" "Install and reload zsh autocompletion"
	@printf "  $(CYAN)%-24s$(RESET) %s\n" "make sh-help" "List all spechatch sh-* CLI shortcuts"

test:
	@printf "$(BLUE)==> Running pytest...$(RESET)\n"
	uv run --all-extras pytest

test-incubator-concurrency:
	@printf "$(BLUE)==> Starting ephemeral Postgres, MySQL & MariaDB containers (docker-compose.test.yml)...$(RESET)\n"
	@docker compose -f docker-compose.test.yml up -d --wait && \
	  INCUBATOR_TEST_POSTGRES_URL="postgresql://spechatch:spechatch_test_password@127.0.0.1:15432/spechatch_sim" \
	  INCUBATOR_TEST_MYSQL_URL="mysql://spechatch:spechatch_test_password@127.0.0.1:13306/spechatch_sim?charset=utf8mb4" \
	  INCUBATOR_TEST_MARIADB_URL="mariadb://spechatch:spechatch_test_password@127.0.0.1:13307/spechatch_sim?charset=utf8mb4" \
	  uv run --all-extras pytest tests/test_concurrent_mcp_incubator_simulation.py -v; \
	  status=$$?; \
	  printf "$(BLUE)==> Tearing down ephemeral test containers...$(RESET)\n"; \
	  docker compose -f docker-compose.test.yml down -v; \
	  exit $$status

lint:
	@printf "$(BLUE)==> Checking with ruff...$(RESET)\n"
	uv run --all-extras ruff check
	uv run --all-extras ruff format --check

format:
	@printf "$(BLUE)==> Formatting and fixing with ruff...$(RESET)\n"
	uv run --all-extras ruff check --fix
	uv run --all-extras ruff format

typecheck:
	@printf "$(BLUE)==> Running mypy type checking...$(RESET)\n"
	uv run --all-extras mypy src/spechatch

check: lint typecheck test
	@printf "$(GREEN)==> All checks passed!$(RESET)\n"

bump-version:
	@printf "$(BLUE)==> Bumping version across manifests...$(RESET)\n"
	uv run --all-extras spechatch version bump $(if $(VERSION),$(VERSION),$(if $(PART),$(PART),patch))

build-wheel:
	@printf "$(BLUE)==> Building spechatch Python wheel in $(WHEELS_DIR)/...$(RESET)\n"
	rm -rf $(WHEELS_DIR)
	mkdir -p $(WHEELS_DIR)
	uv build --wheel --out-dir $(WHEELS_DIR)

refresh-zsh-completion:
	zsh -c 'uv run --all-extras spechatch completion zsh --install && unfunction _spechatch 2>/dev/null; autoload -Uz _spechatch && exec zsh'

# --- spechatch:begin ---
# Managed by `spechatch create makefile` — edit outside these markers freely.
SPECHATCH ?= uv run spechatch

.PHONY: sh-help sh-init sh-constitute sh-setup-summarize sh-new sh-hatch sh-clarify sh-inspect sh-promote sh-status sh-understand sh-ask sh-decisions sh-test sh-test-run sh-verify sh-doctor sh-security sh-security-scan sh-sandbox sh-roadmap sh-roadmap-diff sh-roadmap-summarize sh-changelog sh-version sh-version-bump sh-ci-summary sh-resolve sh-step sh-agents sh-config sh-hooks sh-secret-list sh-blueprint sh-man sh-mcp sh-serve sh-ping sh-bootstrap sh-sync sh-context sh-claim sh-approve sh-revise sh-epic

sh-help:
	@printf "spechatch Makefile shortcuts (SPECHATCH=$(SPECHATCH)):\n\n"
	@printf "  Local SDD Shortcuts:\n"
	@printf "    %-26s %s\n" "make sh-init" "Generate spechatch.project.yml (ARGS=--scan)"
	@printf "    %-26s %s\n" "make sh-constitute" "Generate specs/constitution.md (ARGS=--scan)"
	@printf "    %-26s %s\n" "make sh-setup-summarize" "Print secret-free onboarding summary"
	@printf "    %-26s %s\n" "make sh-new" "Create spec (KIND=spec TITLE=\"...\" [REMOTE=1])"
	@printf "    %-26s %s\n" "make sh-hatch" "Discover brownfield surfaces ([DRY_RUN=1] [WRITE=1])"
	@printf "    %-26s %s\n" "make sh-clarify" "Audit/resolve ambiguities (ID=000001)"
	@printf "    %-26s %s\n" "make sh-inspect" "Check template conformance ([ID=000001])"
	@printf "    %-26s %s\n" "make sh-promote" "Promote BS-*/NTH-* to spec/epic (ID=BS-0001)"
	@printf "    %-26s %s\n" "make sh-status" "Morning cockpit ([BOARD=1] [GRAPH=1])"
	@printf "    %-26s %s\n" "make sh-understand" "Explain what shipped (ID=000001 [AUDIENCE=non-technical])"
	@printf "    %-26s %s\n" "make sh-ask" "Zero-LLM docs Q&A (Q=\"how do I...\")"
	@printf "    %-26s %s\n" "make sh-decisions" "Manage DEC-* memory ([ACTION=list])"
	@printf "    %-26s %s\n" "make sh-test" "Validate spec frontmatter, links & clarify markers"
	@printf "    %-26s %s\n" "make sh-test-run" "Run configured test runners ([REMOTE=1] [RUNNER=...])"
	@printf "    %-26s %s\n" "make sh-verify" "Verify specs, roadmap & drift ([STAGED=1])"
	@printf "    %-26s %s\n" "make sh-doctor" "Audit workspace, auth & tokens ([TOKENS=1] [SKIP_REMOTE=1])"
	@printf "    %-26s %s\n" "make sh-security" "Run Layer 1 static SDD & IDE sandbox security audit"
	@printf "    %-26s %s\n" "make sh-security-scan" "Run Layer 2 external security scanners (SARIF)"
	@printf "    %-26s %s\n" "make sh-sandbox" "Compile IDE sandbox policies ([CHECK=1] [DRY_RUN=1])"
	@printf "    %-26s %s\n" "make sh-roadmap" "Sync specs/ROADMAP.md ([REMOTE=1])"
	@printf "    %-26s %s\n" "make sh-roadmap-diff" "Check specs/ROADMAP.md for drift"
	@printf "    %-26s %s\n" "make sh-roadmap-summarize" "Summarize roadmap ([AUDIENCE=stakeholders])"
	@printf "    %-26s %s\n" "make sh-changelog" "Generate Keep a Changelog output"
	@printf "    %-26s %s\n" "make sh-version" "Show current project version"
	@printf "    %-26s %s\n" "make sh-version-bump" "Bump project version ([PART=patch|minor|major])"
	@printf "    %-26s %s\n" "make sh-ci-summary" "Generate CI PR spec summary"
	@printf "    %-26s %s\n" "make sh-resolve" "Resolve duplicate spec IDs & ROADMAP conflicts"
	@printf "    %-26s %s\n" "make sh-step" "Report tasks.md progress (ID=000001 [REMOTE=1])"
	@printf "    %-26s %s\n" "make sh-agents" "Sync bundled AI agent skills & rules"
	@printf "    %-26s %s\n" "make sh-config" "Inspect spechatch.project.yml"
	@printf "    %-26s %s\n" "make sh-hooks" "Install .git/hooks/pre-commit verification shim"
	@printf "    %-26s %s\n" "make sh-secret-list" "List stored spechatch secrets (masked)"
	@printf "    %-26s %s\n" "make sh-blueprint" "Scaffold blueprint (NAME=\"...\")"
	@printf "    %-26s %s\n" "make sh-man" "Open Unix man page ([CMD=new])"
	@printf "    %-26s %s\n" "make sh-mcp" "Start native MCP server (stdio)"
	@printf "\n  Incubator & Team Shortcuts:\n"
	@printf "    %-26s %s\n" "make sh-serve" "Start FastAPI Incubator server ([AUTH=1])"
	@printf "    %-26s %s\n" "make sh-ping" "Healthcheck server & DB ([DB=1] [JSON=1])"
	@printf "    %-26s %s\n" "make sh-bootstrap" "Seed Incubator counters & ledger from specs/"
	@printf "    %-26s %s\n" "make sh-sync" "Reconcile offline DRAFT-* specs with Incubator"
	@printf "    %-26s %s\n" "make sh-context" "Fetch project orientation context ([ID=000001])"
	@printf "    %-26s %s\n" "make sh-claim" "Claim or release TTL lease (ID=000001 [RELEASE=1])"
	@printf "    %-26s %s\n" "make sh-approve" "Record human approval (ID=000001 PHASE=plan)"
	@printf "    %-26s %s\n" "make sh-revise" "Open living revision (ID=000001 SUMMARY=\"...\")"
	@printf "    %-26s %s\n" "make sh-epic" "Show epic roll-up status (ID=E-0001 [LOCAL=1])"

sh-init:
	$(SPECHATCH) init $(ARGS)

sh-constitute:
	$(SPECHATCH) constitute $(ARGS)

sh-setup-summarize:
	$(SPECHATCH) setup summarize $(ARGS)

sh-new:
	$(SPECHATCH) new $(or $(KIND),spec) "$(TITLE)" $(if $(REMOTE),--remote,) $(ARGS)

sh-hatch:
	$(SPECHATCH) hatch $(if $(DRY_RUN),--dry-run,) $(if $(WRITE),--write,) $(ARGS)

sh-clarify:
	$(SPECHATCH) clarify $(ID) $(ARGS)

sh-inspect:
	$(SPECHATCH) inspect $(ID) $(ARGS)

sh-promote:
	$(SPECHATCH) promote $(ID) $(ARGS)

sh-status:
	$(SPECHATCH) status $(if $(BOARD),--board,) $(if $(GRAPH),--graph,) $(ARGS)

sh-understand:
	$(SPECHATCH) understand $(ID) $(if $(AUDIENCE),--audience $(AUDIENCE),) $(ARGS)

sh-ask:
	$(SPECHATCH) ask "$(Q)" $(ARGS)

sh-decisions:
	$(SPECHATCH) decisions $(or $(ACTION),list) $(ARGS)

sh-test:
	$(SPECHATCH) test $(ARGS)

sh-test-run:
	$(SPECHATCH) test run $(if $(RUNNER),--runner $(RUNNER),) $(if $(REMOTE),--remote,) $(ARGS)

sh-verify:
	$(SPECHATCH) verify $(if $(STAGED),--staged,) $(ARGS)

sh-doctor:
	$(SPECHATCH) doctor $(if $(TOKENS),--tokens,) $(if $(SKIP_REMOTE),--skip-remote,) $(if $(STRICT),--strict,) $(if $(JSON),--json,) $(ARGS)

sh-security:
	$(SPECHATCH) security audit $(ARGS)

sh-security-scan:
	$(SPECHATCH) security scan $(ARGS)

sh-sandbox:
	$(SPECHATCH) sandbox compile $(if $(CHECK),--check,) $(if $(DRY_RUN),--dry-run,) $(ARGS)

sh-roadmap:
	$(SPECHATCH) roadmap sync $(if $(REMOTE),--remote,) $(ARGS)

sh-roadmap-diff:
	$(SPECHATCH) roadmap diff $(ARGS)

sh-roadmap-summarize:
	$(SPECHATCH) roadmap summarize $(if $(AUDIENCE),--audience $(AUDIENCE),) $(ARGS)

sh-changelog:
	$(SPECHATCH) changelog $(ARGS)

sh-version:
	$(SPECHATCH) version show $(ARGS)

sh-version-bump:
	$(SPECHATCH) version bump $(or $(PART),patch) $(ARGS)

sh-ci-summary:
	$(SPECHATCH) ci summary $(ARGS)

sh-resolve:
	$(SPECHATCH) resolve $(ARGS)

sh-step:
	$(SPECHATCH) step $(ID) $(if $(REMOTE),--remote,) $(ARGS)

sh-agents:
	$(SPECHATCH) agents sync $(ARGS)

sh-config:
	$(SPECHATCH) config show $(ARGS)

sh-hooks:
	$(SPECHATCH) install-hooks $(ARGS)

sh-secret-list:
	$(SPECHATCH) secret list $(ARGS)

sh-blueprint:
	$(SPECHATCH) create blueprint --name "$(NAME)" $(ARGS)

sh-man:
	$(SPECHATCH) man $(CMD) $(ARGS)

sh-mcp:
	$(SPECHATCH) mcp $(ARGS)

sh-serve:
	$(SPECHATCH) serve $(if $(AUTH),--auth,) $(ARGS)

sh-ping:
	$(SPECHATCH) ping $(if $(DB),--db,) $(if $(JSON),--json,) $(ARGS)

sh-bootstrap:
	$(SPECHATCH) bootstrap $(ARGS)

sh-sync:
	$(SPECHATCH) sync $(ARGS)

sh-context:
	$(SPECHATCH) context $(if $(ID),--spec $(ID),) $(ARGS)

sh-claim:
	$(SPECHATCH) claim $(ID) $(if $(RELEASE),--release,) $(ARGS)

sh-approve:
	$(SPECHATCH) approve $(ID) --phase $(or $(PHASE),plan) $(ARGS)

sh-revise:
	$(SPECHATCH) revise $(ID) --summary "$(SUMMARY)" $(ARGS)

sh-epic:
	$(SPECHATCH) epic status $(ID) $(if $(LOCAL),--local,) $(ARGS)

# --- spechatch:end ---
