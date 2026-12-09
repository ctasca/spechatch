# Plan — 000069: Audience-Aware Roadmap Summary Reports (`spechatch roadmap summarize`)

1. **New Pure-Logic Module — `src/spechatch/roadmap_summary.py`**
   - Pydantic models: `SummaryItem`, `SummaryMetrics`, `RoadmapSummaryReport`.
   - `parse_iso_date(value: str, flag_name: str) -> date` + date-range validation (`from_date <= to_date`).
   - `extract_spec_excerpt(primary_file: Path, max_chars: int = 220) -> str`: strips frontmatter, finds `Problem Statement`/`Summary`/`Overview`/`Incident` paragraph (or first narrative paragraph), strips Markdown links/inline code/emphasis cleanly.
   - `build_roadmap_summary(config, cwd, *, audience, date_from, date_to, statuses, epic_id) -> RoadmapSummaryReport`.
   - Renderers:
     - `render_summary_markdown(report) -> str`
     - `render_summary_html(report) -> str` (clean embedded CSS, KPI cards, XSS-safe `html.escape`)
     - `render_summary_json(report) -> str`
     - `render_summary_text(report) -> str`
     - `render_summary_csv(report) -> str`
   - Dispatcher `render_roadmap_summary(report, fmt) -> str`.

2. **CLI Integration — `src/spechatch/cli.py`**
   - Add `summarize` subparser under `roadmap_sub` with `--audience`, `--format`, `--from`, `--to`, `--status`, `--epic`, `-o/--output`.
   - Wire `args.subcommand == "summarize"` in `_cmd_roadmap`.

3. **Docs & Manpage Sync**
   - Update `"roadmap"` `CommandDoc` in `src/spechatch/manpage.py`.
   - Regenerate `docs/cli-reference.md`.
   - Document `spechatch roadmap summarize` in `README.md`.

4. **Tests — `tests/test_roadmap_summarize.py`**
   - Cover `AC-1`–`AC-6`: `engineering` vs `stakeholders`, all 5 formats (`markdown`, `html`, `json`, `text`, `csv`), HTML XSS escaping, `--from`/`--to` inclusive bounds & invalid-date errors, `--status`, `--epic`, `-o/--output`, and empty-result handling.
