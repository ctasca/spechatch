---
name: spechatch-ask
description: "Answer questions about spechatch CLI commands, configuration, workflows, and Incubator grounded in spechatch ask (spechatch.dev/guides)."
---
<!-- managed-by: spechatch -->

# SpecHatch Docs & Guides Q&A Skill (spechatch)

Answer questions about `spechatch` CLI commands, `spechatch.project.yml` configuration, IDE sandboxes, skills/rules, MCP tools, or the Incubator server using deterministic retrieval from `spechatch.dev/guides` instead of guessing.

## Workflow
1. **Query Official Guides First:** Run `spechatch ask "<question>" --locale en-US --json` (or pass the user's requested locale such as `it-IT`, `es-ES`, `fr-FR`; optional `--limit N`, `--offline`, `--no-cache`).
2. **Respect Offline & Fallback Behavior:** If network access is restricted, pass `--offline` (or let `spechatch ask` fall back automatically to local cache / built-in `spechatch man` reference).
3. **Synthesize Strictly From Grounded Results:** Answer the user's question clearly in their language using **only** verified commands, flags, and config keys from the returned excerpts (or `spechatch <cmd> --help` if deeper flag verification is needed).
4. **Always Cite Official Guide Links:** Include the exact `https://spechatch.dev/...` section URLs returned in `results[].url` so the user can jump directly to the full guide.
5. **Never Hallucinate Flags:** If `results` is empty, refine the query with shorter keywords or run `spechatch man <command>` rather than inventing options.
