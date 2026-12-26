---
id: HF-0030
kind: hotfix
title: Eliminate CodeQL Bad HTML filtering regexp alert in git_pr.py
status: done
version: 0.134.2
created: 2026-12-26 13:41
updated: '2026-12-26 13:45'
tests:
  required: true
  paths:
    - tests/test_git_pr.py
---

# HF-0030 — Eliminate CodeQL Bad HTML filtering regexp alert in git_pr.py

## 1. Incident Summary & Impact

GitHub Advanced Security (CodeQL alert `#26`, High severity) flagged `_HTML_COMMENT_LINE_RE = re.compile(r"^\s*<!--.*?-->\s*$")` in `src/spechatch/git_pr.py` with `CodeQL / Bad HTML filtering regexp` (*"This regular expression does not match comments containing newlines"*).

## 2. Root Cause & Immediate Fix

- **Root Cause:** Matching standalone HTML comment lines in Markdown PR templates used a regular expression containing `<!--.*?-->`, which triggers CodeQL's HTML tag/comment filtering heuristic.
- **Fix:** Remove `_HTML_COMMENT_LINE_RE` entirely and replace it with a constant-complexity string check `_is_html_comment_line(line)` (`stripped.startswith("<!--") and stripped.endswith("-->") and len(stripped) >= 7`).

## 3. Verification & Regression Test

- [x] **AC-1:** **GIVEN** standalone HTML comment placeholder lines and non-comment Markdown lines, **WHEN** `_is_html_comment_line()` and `spechatch git pr --description` run, **THEN** standalone comments are detected deterministically with zero regex and all PR template rendering tests pass.
