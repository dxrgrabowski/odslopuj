# English

English slop in today's technical documents reads like a contract, absolute and guarded on all sides. The old markers are gone. `Delve`, `tapestry` and `seamless` didn't appear once in 134 documents from models and from repositories with agent instructions, and people write `in order to`, `furthermore` and `crucial` more often than models do.

## What models overuse

"Times" says how many times more often a phrase appears in decision records from repositories with agent instructions than in documentation written by people. A single occurrence proves nothing. Look for clusters.

| Phrase | Times | Repair |
|---|---|---|
| `stays`, `unchanged`, `remains` | 49, 14, 9 | Cut it. A document says what changes or what is |
| `keeps`, `owns`, `holds`, `asks`, `refuses` with a program as the subject | 13 and more | Fine for behaviour. For responsibility, name the team or the module |
| `silently`, `drift` | 25, 20 | Name what goes wrong: "the copy goes out of date and no test fails" |
| `, not X` | 12 | Cut the denied half unless a reader would assume it |
| `never`, `nothing`, `every` | 8–10 | The plain sentence: "The page shows the total" |
| `deliberately`, `by design`, `on purpose` | 7–10 | Give the reason, or leave the word out |
| `, so …` | 4 | Keep it where the consequence would surprise the reader |
| `a, b, and c` | 4 | Cut an item that only rounds the list off: "paper, toner and overall condition". Keep a list of facts |
| `---` between sections | 6 | Cut it. The heading already separates them |

## Unpack the guarded sentence

A sentence with a rule, two exceptions, a reason and a rejected idea is five statements. Write the rule. Then the exceptions, then the reason, then the rejected idea in a few words. Each of them stays, and none of them is said twice.

Before:

```text
The importer reads only the first sheet, never the others, so a hidden sheet can't change the totals, and it stops at
the first empty row instead of skipping it, because a gap usually means that the export was cut.
```

After:

```text
The importer reads only the first sheet, so hidden sheets can't change the totals. It stops at the first empty row,
because a gap usually means that the export was cut.
```

## Tails

- `, ensuring …`, `, enabling …`, `, making …`: a fact gets its own sentence. Praise goes.
- `instead of X`, `rather than X`: keep X when the reader has to choose between the two.

## Openers and labels

- "This document describes", "This section covers": start with the content.
- "It is important to note that": say the thing.
- A name coined for one paragraph ("the sediment problem", "the trust gap"): use plain words, unless the project already uses the name.
- "Now", "no longer", "has been updated": right in a changelog. In a reference document, describe what is.

## Leave alone

- Contractions or their absence. Follow the author.
- Passive voice where nobody needs to know who acts: "The file is deleted after 30 days."
- `must`, `only`, `cannot` where they state a real limit.
- A precise technical word that also appears on some list of AI words. `Robust` has a meaning in statistics.
- Short list items that are clear without a verb: names, files, a field with its value (`TTL: 120 s`).
- A plain, slightly clumsy sentence that is clear.
