# Plan — 000075: `ROADMAP.md` Architectural Decisions Ledger & `roadmap summarize`

## Architecture & Module Changes

1. **`src/spechatch/locales/{en-US,es-ES,it-IT,fr-FR,de-DE}.json`**:
   - Add localized keys: `roadmap.decisions.heading`, `roadmap.decisions.retired_summary`, `roadmap.decisions.col.date`, `roadmap.decisions.col.choice`, `roadmap.decisions.col.rejected`, `roadmap.decisions.col.specs`, `roadmap.decisions.col.scope`.
2. **`src/spechatch/roadmap.py`**:
   - Update `render_roadmap_markdown(config, cwd, *, locale=None)` to collect unified decisions (`collect_decisions(specs, status="all", config=config, cwd=cwd)`).
   - When non-empty, append the localized `## Architectural Decisions` active table + collapsible `<details>` block for superseded/deprecated entries with relative Markdown links computed from `roadmap_file.parent`.
3. **`src/spechatch/roadmap_summary.py`**:
   - Add `SummaryDecision` model and `decisions: list[SummaryDecision]` field to `RoadmapSummary`.
   - Filter decisions by date window (`--since` / `--until`) and `--epic` (matching linked spec IDs), and render an `Architectural Decisions` block in `markdown`, `html`, `text`, and `json` outputs when non-empty.
4. **`tests/test_roadmap_decisions.py`**:
   - Cover active table, collapsible superseded/deprecated block, 0-decision omission, all 5 locales, roadmap drift detection on decision change, and `roadmap summarize` across `markdown`, `html`, `json`, and `text`.
