# How people and models write technical documents

The skill says which phrases to look at. This page says how we know.

## Question

Lists of "AI words" go back to the models of 2023. Which habits separate today's models from people in technical documents, in Polish and in English?

## Documents

| Group | What it is | Polish | English |
|---|---|---|---|
| people | Documentation from before the models: translations of the React, JavaScript and Kubernetes docs, decision records of the UK government, Rust RFCs | 85 | 280 |
| control | Kubernetes enhancement proposals and Ember RFCs. We looked at them after the limits were set | | 211 |
| asked | Records, readmes, runbooks and release notes that four models wrote from the requests in [prompts.json](prompts.json) | 34 | 38 |
| agents | Decision records from public repositories that carry `CLAUDE.md`, `AGENTS.md` or a similar file | 102 | 96 |

The counts cover documents of 150 words or more. [corpora.json](corpora.json) pins the commits of the human documents. The Polish translations of React are from April 2023, the rest is older than June 2022.

The models were Claude Haiku 5.5, Claude Sonnet 5.5, GPT-6-Luna and GPT-6.2-Sol, in December 2026, without personal instructions. We don't publish the records of the last group or the list of repositories, because the point is not to grade anybody. The search was `Context Decision Consequences path:docs/adr` and its variants in both languages.

## Results

Layout separates models from people best. The table shows the share of documents above the limit that 95% of the human documents stay under.

| Signal | people, pl | agents, pl | people, en | control, en | agents, en |
|---|---|---|---|---|---|
| bold phrases | 5% | 67% | 5% | 17% | 73% |
| emphatic words | 2% | 32% | 5% | 2% | 57% |
| dashes between clauses | 0% | 38% | 0% | 0% | 23% |
| mostly list items | 2% | 33% | 5% | 32% | 30% |
| denied alternatives | 0% | 13% | 2% | 1% | 25% |
| arrows | 0% | 21% | 1% | 3% | 8% |
| sentences over 35 words | 0% | 15% | 5% | 2% | 19% |
| consequence tails | 4% | 15% | 2% | 2% | 11% |
| two signals or more | 0% | 72% | 3% | 26% | 75% |
| three signals or more | 0% | 45% | 0% | 11% | 53% |

Documents that models wrote on request look different. They are mostly lists (50% of the Polish ones, 37% of the English ones), they repeat a figure in three sections or more (29% and 18%), and they leave placeholders (18% and 11%).

The famous words are gone. "Delve", "tapestry" and "seamless" didn't appear once in the 134 English documents of the last two groups. The same goes for "kompleksowy", "holistyczny" and "krajobraz" in the 136 Polish ones. People use some of the usual suspects more often than models do:

| Phrase, per 10,000 words | people | agents |
|---|---|---|
| in order to | 2.7 | 0.0 |
| acts as, serves as | 1.1 | 0.0 |
| best practice, industry standard, experts | 0.6 | 0.0 |
| a question in the text | 15.1 | 0.9 |
| furthermore, moreover, additionally | 2.9 | 0.2 |
| crucial | 0.2 | 0.0 |
| posiada | 7.5 | 0.3 |
| funkcjonalność | 10.5 | 0.3 |
| stays | 0.3 | 13.3 |
| never | 2.2 | 21.7 |
| every | 3.8 | 32.1 |
| a, b, and c | 11.2 | 41.1 |
| `---` between sections | 0.6 | 3.9 |
| bez zmian | 0.4 | 7.6 |
| wyłącznie | 1.6 | 10.6 |
| a, b i c | 17.6 | 48.0 |

## Does the skill help

Two agents edited five documents that models had written: a postmortem, an RFC, an architecture description, a runbook and a readme. Nobody had tuned the skill on them. Each agent edited each document twice with the skill and twice without it, from requests such as "This is bloated. Clean it up." A third agent, Gemini 4 Neon in Antigravity, joined when the skill was finished and edited each document once each way.

`odslopuj.py compare` counted the numbers, links, pieces of code and status lines that got lost or appeared:

| | Changed, without the skill | Changed, with it | Edits that changed nothing, without | with |
|---|---|---|---|---|
| Claude Code, Sonnet 5.5 | 27 in 10 edits | 1 in 10 | 3 of 10 | 9 of 10 |
| Codex, GPT-6.2-Sol | 122 in 10 | 1 in 10 | 0 of 10 | 9 of 10 |
| Antigravity, Gemini 4 Neon | 63 in 5 | 2 in 5 | 0 of 5 | 4 of 5 |

More than half of the changes without the skill are in the runbook, where the agents rewrote commands and dropped thresholds. Gemini named both of its two changes in the report and gave the reason.

Two models then compared the edits of the first two agents, each pair in both orders. They saw the original and the request, and they didn't know which edit came from the skill. We asked them to put facts first, then how fast a reader finds the decision and the next step, then the language, and to ignore length.

| Preferred the edit made with the skill | Claude Opus 5.5 | GPT-6.3-Astra |
|---|---|---|
| Sonnet 5.5 | 10 of 20 | 20 of 20 |
| GPT-6.2-Sol | 17 of 20 | 20 of 20 |

Read these numbers with care:

- Five documents are a small sample, and the judges are models too.
- We kept changing the skill after the first test. Sonnet edited the documents again with four later versions (twice with the first, once with each of the other three: 25 edits in total). 20 items changed in those 25 edits, all of them in the runbook, where it reworded the draft note and the comments in the code. The skill now tells the agent to put both back, so the runbook no longer counts as unseen. With the last version nothing changed in five edits. The readme averages the first ten edits and these 25. We didn't repeat the test in Codex.
- With the skill the agents cut less: to 88% of the length on average, compared with 70%.

Two early versions of the skill made Sonnet worse. The judges preferred their edits in 13 and then in 8 of 32 comparisons. The skill told the agent to drop reasons, rejected options and "generic" benefits, and one of its examples taught the agent to lose a prohibition. That is why the skill now says "cut words, not information".

## Why some rules live in the script

Sonnet kept turning "can't be undone, even at the customer's request" into "deleted, also at the customer's request" in one Polish record. We tried four things:

| What the agent had | Edits that lost the condition |
|---|---|
| general rules and an English example | 4 of 4 |
| a Polish rule with an example | 2 of 3 |
| `compare` pointing at the line | 1 of 4 |
| `compare` also saying why the word matters | 0 of 4 |

An agent reads the instructions once, before it edits. The script speaks after the edit and about one line. So when a program can find a mistake, we let it.

## Why the skill has no score

We planned to let the agent rate its text on five scales, 50 points in total, and to edit again below 35. We tried it before we built it in.

- The score is stable. Two models rated four texts six times each. The same text moved by 6 points at most. Three sloppy texts landed below 35 each time and the clean one at 35 or more.
- The score doesn't see lost facts. We rated five edits of one runbook. The edit that had lost a prohibition and the link that goes with it got 36 points, and the four that kept them got 32 to 35.
- The score doesn't see shorthand. A note full of arrows and unexplained labels got 36 before anybody edited it.

So the skill asks questions that need a quote, and a script compares the facts.

## Limits

- The Polish human documents are translations of tutorials. Decision records by Polish authors from before 2022 are hard to find.
- A repository with agent instructions can still hold records written by hand.
- Models change. The numbers describe December 2026.
- A limit says that a document is unusual. It doesn't say who wrote it, and it is no proof of anything about the author.

## Repeat it

```bash
python3 research/measure.py fetch
python3 research/measure.py limits
python3 research/measure.py signals
python3 research/measure.py words
```

`fetch` downloads the human documents into `research/corpora/`. To add the other groups, put Markdown files into `research/corpora/asked/en/`, `research/corpora/agents/pl/` and so on.
