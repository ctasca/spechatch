.PHONY: help test lint format typecheck check bump-version build-wheel refresh-completion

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
SPECHATCH ?= uv run --all-extras spechatch

.PHONY: sh-help sh-init sh-constitute sh-new sh-test sh-test-run sh-verify sh-doctor sh-roadmap sh-roadmap-diff sh-step sh-agents sh-hooks sh-secret-list sh-blueprint sh-man sh-mcp sh-serve sh-ping sh-bootstrap sh-sync sh-context sh-claim sh-approve sh-revise sh-epic

sh-help:
	@printf "spechatch Makefile shortcuts (SPECHATCH=$(SPECHATCH)):\n\n"
	@printf "  Local SDD Shortcuts:\n"
	@printf "    %-22s %s\n" "make sh-init" "Generate spechatch.project.yml (ARGS=--scan)"
	@printf "    %-22s %s\n" "make sh-constitute" "Generate specs/constitution.md (ARGS=--scan)"
	@printf "    %-22s %s\n" "make sh-new" "Create spec (KIND=spec TITLE=\"...\" [REMOTE=1])"
	@printf "    %-22s %s\n" "make sh-test" "Validate spec frontmatter, links & clarify markers"
	@printf "    %-22s %s\n" "make sh-test-run" "Run configured test runners ([REMOTE=1] [RUNNER=...])"
	@printf "    %-22s %s\n" "make sh-verify" "Verify specs, roadmap & drift ([STAGED=1])"
	@printf "    %-22s %s\n" "make sh-doctor" "Audit config, specs, hooks, agents, secrets & DB"
	@printf "    %-22s %s\n" "make sh-roadmap" "Sync specs/ROADMAP.md ([REMOTE=1])"
	@printf "    %-22s %s\n" "make sh-roadmap-diff" "Check specs/ROADMAP.md for drift"
	@printf "    %-22s %s\n" "make sh-step" "Report tasks.md progress (ID=000001 [REMOTE=1])"
	@printf "    %-22s %s\n" "make sh-agents" "Sync bundled AI agent skills & rules"
	@printf "    %-22s %s\n" "make sh-hooks" "Install .git/hooks/pre-commit verification shim"
	@printf "    %-22s %s\n" "make sh-secret-list" "List stored spechatch secrets (masked)"
	@printf "    %-22s %s\n" "make sh-blueprint" "Scaffold blueprint (NAME=\"...\")"
	@printf "    %-22s %s\n" "make sh-man" "Open Unix man page ([CMD=new])"
	@printf "    %-22s %s\n" "make sh-mcp" "Start native MCP server (stdio)"
	@printf "\n  Incubator & Team Shortcuts:\n"
	@printf "    %-22s %s\n" "make sh-serve" "Start FastAPI Incubator server"
	@printf "    %-22s %s\n" "make sh-ping" "Healthcheck server & DB ([DB=1] [JSON=1])"
	@printf "    %-22s %s\n" "make sh-bootstrap" "Seed Incubator counters & ledger from specs/"
	@printf "    %-22s %s\n" "make sh-sync" "Reconcile offline DRAFT-* specs with Incubator"
	@printf "    %-22s %s\n" "make sh-context" "Fetch project orientation context ([ID=000001])"
	@printf "    %-22s %s\n" "make sh-claim" "Claim or release TTL lease (ID=000001 [RELEASE=1])"
	@printf "    %-22s %s\n" "make sh-approve" "Record human approval (ID=000001 PHASE=plan)"
	@printf "    %-22s %s\n" "make sh-revise" "Open living revision (ID=000001 SUMMARY=\"...\")"
	@printf "    %-22s %s\n" "make sh-epic" "Show epic roll-up status (ID=E-0001)"

sh-init:
	$(SPECHATCH) init $(ARGS)

sh-constitute:
	$(SPECHATCH) constitute $(ARGS)

sh-new:
	$(SPECHATCH) new $(or $(KIND),spec) "$(TITLE)" $(if $(REMOTE),--remote,) $(ARGS)

sh-test:
	$(SPECHATCH) test $(ARGS)

sh-test-run:
	$(SPECHATCH) test run $(if $(RUNNER),--runner $(RUNNER),) $(if $(REMOTE),--remote,) $(ARGS)

sh-verify:
	$(SPECHATCH) verify $(if $(STAGED),--staged,) $(ARGS)

sh-doctor:
	$(SPECHATCH) doctor $(if $(SKIP_REMOTE),--skip-remote,) $(if $(STRICT),--strict,) $(if $(JSON),--json,) $(ARGS)

sh-roadmap:
	$(SPECHATCH) roadmap sync $(if $(REMOTE),--remote,) $(ARGS)

sh-roadmap-diff:
	$(SPECHATCH) roadmap diff $(ARGS)

sh-step:
	$(SPECHATCH) step $(ID) $(if $(REMOTE),--remote,) $(ARGS)

sh-agents:
	$(SPECHATCH) agents sync $(ARGS)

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
	$(SPECHATCH) serve $(ARGS)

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
	$(SPECHATCH) epic status $(ID) $(ARGS)

# --- spechatch:end ---
