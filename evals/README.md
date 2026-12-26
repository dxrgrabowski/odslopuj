# Evals

An eval gives a real agent a made-up document and a request, and then checks the result. It shows whether the instructions work, which the unit tests can't.

```bash
python3 evals/run.py --agent claude --model claude-sonnet-5-5
python3 evals/run.py --agent codex --model gpt-6.2-sol --case pl-readme --runs 3
python3 evals/run.py --agent claude --model claude-sonnet-5-5 --without-skill
```

You need the `claude` or `codex` command, signed in. The runs count against your plan. Each one gets a fresh folder with a copy of the skill. Claude Code skips your personal instructions. Codex always reads `~/.codex/AGENTS.md`, so keep it neutral while you compare.

The edited documents, the replies and the transcripts land in `evals/results/`. Read them, because a passing run can still hold a bad sentence.

## A case

`cases/NAME/workspace/` is the repository that the agent sees. `cases/NAME/case.json` holds the request and what a good result looks like:

| Field in `expect` | Meaning |
|---|---|
| `facts_kept` | `odslopuj.py compare` finds no lost or added fact, except those in `may_lose` and `may_add` |
| `nothing_added` | the document is new, and all its figures, links and names come from the request |
| `unchanged` | the file is byte for byte the same |
| `words`, `max_words` | length as a share of the original, or a limit |
| `similarity` | how close the text has to stay to the original, from 0 to 1 |
| `fewer` | the edit removes at least half of these signals |
| `contains`, `lacks`, `reply_contains` | regular expressions, upper and lower case are the same |

Write expectations about facts, not about wording. A good editor finds sentences that you didn't think of.

Cases that say "Held out" in `about` never served to tune the skill. When you change an instruction because of such a case, delete that note and add a new held-out case.
