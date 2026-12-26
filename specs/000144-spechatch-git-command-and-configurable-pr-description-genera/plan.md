# 000144 — Technical Plan

## 1. Architecture & Modules

### 1.1 Configuration (`src/spechatch/config.py` & `spechatch.project.yml`)
- Add `GitConfig(BaseModel)` to `src/spechatch/config.py`:
  ```python
  class GitConfig(BaseModel):
      default_base_branch: str | None = None
      default_from_branch: str | None = None
      pr_template: str | None = None
      include_diff_stat: bool = True
      include_spec_ac: bool = True
      auto_check_checklist: bool = True
  ```
- Attach `git: GitConfig = Field(default_factory=GitConfig)` to `ProjectConfig`.
- Update `spechatch.project.yml` with the repo's `git:` defaults (`default_base_branch: develop`, `pr_template: .github/PULL_REQUEST_TEMPLATE.md`) per `LL-0001`.

### 1.2 Core Generator (`src/spechatch/git_pr.py`)
Create a dedicated, offline-first, strongly typed module using Pydantic models and Python stdlib (`subprocess`, `re`, `pathlib`):
- **Data contracts:** `GitCommitInfo`, `PrSpecSummary`, `DiffStatSummary`, `PrGenerationResult`.
- **Branch resolution:**
  - `resolve_from_branch(repo_root, explicit, config)` → CLI flag → `config.git.default_from_branch` → `git rev-parse --abbrev-ref HEAD` (falling back to short SHA on detached `HEAD`).
  - `resolve_to_branch(repo_root, explicit, config)` → CLI flag → `config.git.default_base_branch` → `git symbolic-ref --short refs/remotes/origin/HEAD` (stripping `origin/`) → `develop` if local ref exists → `main`.
- **Git inspection (safe UTF-8 subprocesses):**
  - Validate refs with `git rev-parse --verify <ref>^{commit}`.
  - Collect non-merge (or structured) commits in `<to_branch>..<from_branch>` via `git log --format=...`.
  - Collect changed file paths via `git diff --name-only <to_branch>...<from_branch>` and diffstat via `git diff --stat <to_branch>...<from_branch>`.
  - Parse Conventional Commit types (`feat`, `fix`, `docs`, `refactor`, `test`, `chore`, etc.) and extract spec IDs (`000144`, `BUG-0019`, `HF-0011`, `E-0001`, `BS-0009`) + SemVer tags (`v0.132.0`) from both commit subjects and changed spec file paths.
- **SDD enrichment:**
  - Scan local specs via existing `spechatch.specs` / `spechatch.scanner` helpers.
  - For each matched spec ID, extract `id`, `kind`, `title`, `status`, `version`, relative POSIX path, and `AC-*` checked/total counts.
  - Detect governed active `DEC-*` decisions whose `scope` globs match changed files (reusing `spechatch.decisions` helpers if available).
- **Title synthesis:**
  - Release PR (`from_branch == "develop"` and `to_branch == "main"`, or multiple specs with version range): e.g., `chore(release): merge develop into main (v0.126.0 -> v0.131.1)` or `feat: release v0.132.0 (...)`.
  - Single-spec PR: derive from primary Conventional Commit / spec kind + spec title + `(<spec_id>, v<version>)` when versioned.
  - Generic branch PR: derive from latest commit subject or branch name.
- **Dual-mode template resolution & rendering:**
  - Resolution order: `--template` (error if missing) → `config.git.pr_template` (error if missing) → `.spechatch/templates/pr-description.md` (if exists) → `.github/PULL_REQUEST_TEMPLATE.md` / `.github/pull_request_template.md` (if exists) → built-in localized fallback template.
  - **Placeholder mode** (detected via `re.search(r"\{\{[a-z0-9_]+\}\}", template_text)`): regex-replace known `{{key}}` tokens safely (never using `str.format()`).
  - **Smart Markdown mode** (no `{{...}}` tokens):
    - Replace HTML comment placeholder under `## Summary` with generated summary paragraph.
    - Populate inline bullet fields matching `Related Spec / Bugfix / Hotfix ID:` (or similar spec ID line) with formatted spec IDs (or `` `N/A` ``).
    - Replace placeholder bullet (`- ...`) under `## Changes` with generated change bullets (grouped by spec / Conventional Commit type, plus optional `AC-*` and diffstat lines).
    - When `auto_check_checklist` is `True`, transform `- [ ] ` lines into `- [x] `; when `False`, preserve `- [ ] `.

### 1.3 CLI Integration (`src/spechatch/cli.py`)
- Add `git` top-level subparser with `pr` subcommand:
  - `--title` (`action="store_true"`)
  - `--description` (`action="store_true"`)
  - `--from-branch` (`type=str`, default `None`)
  - `--to-branch` (`type=str`, default `None`)
  - `--template` (`type=str`, default `None`)
  - `--no-auto-check` (`action="store_true"`)
  - `-o` / `--output` (`type=str`, default `None`)
  - `--json` (`action="store_true"`)
- Output selection:
  - `show_title = args.title or (not args.title and not args.description)`
  - `show_description = args.description or (not args.title and not args.description)`
  - Pure UTF-8 stdout (`sys.stdout.write` / `print` without ANSI), errors to `sys.stderr`, exit `1` on `GitPrError` / `ConfigError`.

### 1.4 Localization (`src/spechatch/locales/*.yml`)
- Add `git_pr` keys (`summary_heading`, `changes_heading`, `verification_heading`, `related_specs_label`, `diff_stat_heading`, `no_commits`, `group_feat`, `group_fix`, `group_docs`, `group_other`, etc.) across all 5 locale files (`en-US`, `it-IT`, `es-ES`, `fr-FR`, `de-DE`).

### 1.5 Bundled Agent Skill (`src/spechatch/agents.py`)
- Add `spechatch-pull-request` to `SKILL_CATALOG` (core tier) and add 5-locale skill renderer in `src/spechatch/agents.py`.
- Register `spechatch-pull-request` in `spechatch.project.yml` under `agents.skills` and run `spechatch agents sync` to materialize `.agents/skills/spechatch-pull-request/SKILL.md`.

### 1.6 Documentation & Completions
- Update `docs/cli-reference.md`, `docs/project-config-reference.md`, and `src/spechatch/completion.py` (add `git` / `pr` completions if enumerated).

## 2. Data Contracts & Dependencies

- **Zero new third-party dependencies** (uses Python stdlib `subprocess`, `re`, `json`, `pathlib` + existing `pydantic` & `pyyaml`).
- **Zero new MCP tools** (preserves `11 full / 5 core` MCP tool budget and Glama TDQS schema limits).
- **JSON output schema (`--json`):**
  ```json
  {
    "from_branch": "feat/spechatch-git-pr",
    "to_branch": "develop",
    "template_source": ".github/PULL_REQUEST_TEMPLATE.md",
    "render_mode": "markdown",
    "title": "feat(git): ...",
    "description": "## Summary\n...",
    "version_range": "v0.132.0",
    "specs": [{"id": "000144", "kind": "spec", "title": "...", "status": "in_progress", "version": "0.132.0", "ac_done": 9, "ac_total": 9}],
    "commits": [{"sha": "abc1234", "subject": "...", "commit_type": "feat"}],
    "diff_stat": {"files_changed": 6, "insertions": 420, "deletions": 12, "summary": "..."}
  }
  ```

## 3. Test Strategy

- `tests/test_git_pr.py`:
  - Unit & end-to-end tests using temporary `git init` repositories (no gitignored files):
    - Default `spechatch git pr` (both title & description), `--title` only, `--description` only, `--title --description`
    - Branch default resolution (`--from-branch`/`--to-branch` CLI overrides, `git.default_base_branch`, auto-detection, detached `HEAD`)
    - Smart Markdown template rendering against `.github/PULL_REQUEST_TEMPLATE.md` (with `auto_check_checklist=True` and `--no-auto-check`)
    - Custom `{{placeholder}}` template rendering (including unknown placeholder safety)
    - Multi-spec release range (`develop -> main`) with version range and spec/AC enrichment
    - `--json` schema validation and `-o/--output` UTF-8 file writing
    - Clean stdout (no ANSI codes) and stderr-only error handling for invalid refs, missing templates, non-git dir, and empty commit ranges
    - All 5 bundled locales for built-in fallback template vs. verbatim custom template
- `tests/test_agents.py` (or dedicated assertion in `tests/test_git_pr.py`):
  - Verify `spechatch-pull-request` skill renders cleanly in all 5 locales and stays in sync.
- Run `make lint`, `make typecheck`, and `spechatch_test_run` (or `make test`) to verify 0 errors and spec attribution.
