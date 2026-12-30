# Changelog

Notable changes, newest first. Versions follow [Semantic Versioning](https://semver.org).

## Unreleased

- When you explicitly ask to trim an ADR by relevance, the skill can remove details that have no bearing on the decision. It checks what the edit lost and explains the cuts.

## 0.1.0

First release.

- The skill edits technical documents in Polish and English: decision records, RFCs, READMEs, runbooks, postmortems, pull request descriptions, release notes and agent instructions.
- `odslopuj.py check` shows where a document uses what models overuse compared with people.
- `odslopuj.py compare` shows which figures, links, code, names, statuses and conditions an edit lost or added.
