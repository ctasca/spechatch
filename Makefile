.PHONY: help test lint format typecheck check bump-version build-wheel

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

test:
	@printf "$(BLUE)==> Running pytest...$(RESET)\n"
	uv run --extra incubator pytest

lint:
	@printf "$(BLUE)==> Checking with ruff...$(RESET)\n"
	uv run --extra incubator ruff check
	uv run --extra incubator ruff format --check

format:
	@printf "$(BLUE)==> Formatting and fixing with ruff...$(RESET)\n"
	uv run --extra incubator ruff check --fix
	uv run --extra incubator ruff format

typecheck:
	@printf "$(BLUE)==> Running mypy type checking...$(RESET)\n"
	uv run --extra incubator mypy src/spechatch

check: lint typecheck test
	@printf "$(GREEN)==> All checks passed!$(RESET)\n"

bump-version:
	@printf "$(BLUE)==> Bumping version across manifests...$(RESET)\n"
	uv run python scripts/bump_version.py $(if $(VERSION),$(VERSION),$(if $(PART),$(PART),patch))

build-wheel:
	@printf "$(BLUE)==> Building spechatch Python wheel in $(WHEELS_DIR)/...$(RESET)\n"
	rm -rf $(WHEELS_DIR)
	mkdir -p $(WHEELS_DIR)
	uv build --wheel --out-dir $(WHEELS_DIR)
