# Changelog

Notable changes, newest first. Versions follow [Semantic Versioning](https://semver.org).

## Unreleased

- When you explicitly ask to trim an ADR by relevance, the skill can remove details that have no bearing on the decision. It checks what the edit lost and explains the cuts.
- Claude Code users can enable a hook that reports checker findings after saving a Markdown file.
- `odslopuj.py compare` detects command changes after a stray backtick in an ordered list item, table row or heading.
- `odslopuj.py compare` protects indented code blocks inside list items and blockquotes, including lines that start with `>`.
- `odslopuj.py check` reports leftover citation tokens, thinking tags, ChatGPT tracking parameters and unexpected invisible characters with their line numbers.

## 0.1.0

First release.

- The skill edits technical documents in Polish and English: decision records, RFCs, READMEs, runbooks, postmortems, pull request descriptions, release notes and agent instructions.
- `odslopuj.py check` shows where a document uses what models overuse compared with people.
- `odslopuj.py compare` shows which figures, links, code, names, statuses and conditions an edit lost or added.
