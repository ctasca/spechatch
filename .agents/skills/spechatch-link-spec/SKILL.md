---
name: spechatch-link-spec
description: "Link one or more specs to external trackers, PRs, GitHub Projects, or docs via spechatch link and resolve reverse lookups locally or with Incubator."
---
<!-- managed-by: spechatch -->

# External Spec Linking Skill (spechatch)

Link one or more specifications to external issue trackers, pull/merge requests, GitHub Projects, design docs, or incident records using `spechatch link` — works 100% locally in Git Markdown frontmatter (`links:`) with zero external API keys, and synchronizes seamlessly when an Incubator server is connected.

## Workflow
1. **Link One or More Specs:** Run `spechatch link add <spec_id...> <url_or_ref> [--provider ...] [--kind ...] [--relation implements|tracks|fixes|blocks|references] [--title "..."]` (or attach at creation via `spechatch new spec "..." --link <url_or_ref>`). Auto-detects 13 providers (Jira, GitHub issues/PRs/Projects, GitLab, Linear, Azure DevOps, Shortcut, Bitbucket, YouTrack, Confluence, Notion, Figma, Sentry, PagerDuty) plus `custom` URLs.
2. **Configure Tracker Shorthands:** When teams use short ticket keys (e.g. `PROJ-123`), configure `spechatch config set trackers.jira.base_url "https://org.atlassian.net/browse/{ref}"` in `spechatch.project.yml` so shorthands expand deterministically.
3. **Reverse Lookup by External Ref:** Given a ticket key or PR number, run `spechatch link list --ref <ref> --json` or `spechatch search "<ref>"` to locate all owning specs (and `spechatch link remove <spec_id...> <ref_or_url>` to unlink).
4. **Local-Only vs. Incubator Mode:** In local-only repos, links live strictly in Git frontmatter (`links:`) with zero network calls; in Incubator-backed team repos, run `spechatch roadmap sync` (or `--remote` once enabled) so linked references stay synced across branches. Never embed credentials or secret query tokens in link URLs.
