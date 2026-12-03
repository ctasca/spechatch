# 000051 — Plan

1. **Renderer (`src/spechatch/manpage.py`)**:
   - Add `render_markdown_reference(parser, command=None, *, local_commands=None, incubator_commands=None) -> str`.
   - Update `COMMAND_DOCS["man"]` with `--markdown` and `-o / --output` examples.
2. **CLI (`src/spechatch/cli.py`)**:
   - Add `--markdown` to `man_mode` group and `-o / --output` to `man_parser`.
   - Handle `--markdown` in `_cmd_man()`, writing to `-o` (UTF-8 LF) when provided or printing to stdout.
3. **Dogfooding, Docs & Tests**:
   - Run `uv run --all-extras spechatch man --markdown -o docs/cli-reference.md`.
   - Update `README.md` (`spechatch man` table).
   - Add tests in `tests/test_cli_help_and_man.py` and zero-drift check in `tests/test_readme_docs.py`.
