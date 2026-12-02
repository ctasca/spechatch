# Tasks — 000031: Tier 3 Custom and Team-Owned Agent Packs

- [x] Add `pack_dirs` to `AgentsConfig` in `src/spechatch/config.py`
- [x] Update `_LOCAL_DIR_GITIGNORE` in `src/spechatch/secrets.py` to un-ignore `!packs/` and `!packs/**` (and upgrade older auto-generated local `.gitignore`)
- [x] Implement custom pack discovery, token substitution, marker injection, and override resolution in `src/spechatch/agents.py`
- [x] Wire `--tier custom` and custom pack support into `src/spechatch/cli.py`
- [x] Document `agents.pack_dirs` and Tier 3 packs in `README.md`
- [x] Add comprehensive tests in `tests/test_custom_agent_packs.py`
