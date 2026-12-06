# 000060 — Technical Plan

## 1. Architecture & Modules

1. **`src/spechatch/config.py`**
   - Add `AgentCompilerConfig(BaseModel)` with fields:
     - `enabled: bool = False`
     - `source_dir: str = ".spechatch/agents"`
     - `gitignore_targets: bool = False`
     - `security_gate: bool = True`
   - Attach `compiler: AgentCompilerConfig = Field(default_factory=AgentCompilerConfig)` to `AgentsConfig`.
2. **`src/spechatch/agent_compiler.py`** *(new module)*
   - **IR Models:** `CanonicalScope`, `CanonicalRule`, `CanonicalSkill`, `EmittedFile` (supports UTF-8 text or raw bytes for binary skill assets).
   - **Loader:** `load_canonical_sources(config, cwd)`:
     - Converts bundled SDD rules (`_desired_managed_rules`) and skills (`render_skill`) into `CanonicalRule` / `CanonicalSkill` (parsing their frontmatter `trigger`/`description`/`globs`).
     - Scans `<source_dir>/rules/*.md` and `<source_dir>/skills/<name>/SKILL.md` (+ support files under `scripts/`, `references/`, `assets/`), validating names and `scope`/`globs` invariants.
   - **Security Gate:** `_audit_canonical_sources(rules, skills)` runs `spechatch.security_audit` checks (`_scan_text_for_secrets` + AI-rules prompt-injection / bidi / dangerous-shell checks) across every rule body and skill text file; raises `AgentSyncError` on `high`/`critical` findings before any write.
   - **Adapters (`TargetAdapter` ABC + `ADAPTER_REGISTRY`):**
     - `AntigravityAdapter`, `CursorAdapter`, `ClaudeAdapter`, `CodexAdapter`, `CopilotAdapter`.
     - Shared managed-block updater `_merge_managed_section(existing_text, rendered_block)` preserving user prose outside `<!-- spechatch:start --> ... <!-- spechatch:end -->`.
   - **Compiler Entrypoint:** `compile_and_sync_agents(config, cwd, *, targets=None, dry_run=False, diff=False, force=False) -> SyncReport`.
3. **`src/spechatch/agents.py` & `src/spechatch/cli.py`**
   - In `_cmd_agents` (`spechatch agents sync`): branch cleanly on `config.agents.compiler.enabled` — `False` runs legacy `sync_skills` + `sync_rules` untouched; `True` runs `compile_and_sync_agents(...)`.
4. **`docs/project-config-reference.md`**
   - Document `agents.compiler` (`enabled`, `source_dir`, `gitignore_targets`, `security_gate`) so `test_project_config_reference_covers_all_schema_fields` passes.

## 2. Data Contracts & Dependencies

- **Config Schema:** `AgentsConfig.compiler: AgentCompilerConfig` (YAML `agents.compiler.*`, all optional with safe defaults).
- **Security Audit Reuse:** Reuses existing pure scanning helpers from `src/spechatch/security_audit.py` (no new external dependencies).
- **Sync Output:** Reuses `SyncReport` / `SyncItemResult` from `src/spechatch/agents.py` so CLI output (`created`, `updated`, `unchanged`, `skipped`, `--diff`, `--dry-run`) remains completely consistent.

## 3. Test Strategy

- `tests/test_agent_compiler.py`:
  - Opt-in isolation (`enabled: false` leaves legacy behavior untouched).
  - Canonical rule compilation across all 4 scopes (`always`, `glob`, `model`, `manual`) × all 5 adapters (`antigravity`, `cursor`, `claude`, `codex`, `copilot`).
  - Multi-file skill bundle deterministic copy (verifying `not path.is_symlink()`, helper script content preserved) + `AGENTS.md` pointer entry.
  - Security gate blocking prompt-injection and leaked-secret rules/skills with zero files written.
  - Preserving user prose outside managed markers in `CLAUDE.md`, `AGENTS.md`, and `.github/copilot-instructions.md`.
  - Validation errors (`scope: glob` without `globs`, invalid rule names, target filtering `targets: [cursor]`).
- `tests/test_readme_docs.py`: verifies `docs/project-config-reference.md` documents every new `AgentCompilerConfig` field.
