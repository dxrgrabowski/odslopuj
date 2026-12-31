# odslopuj

An agent skill that edits technical documents in Polish and English. It removes the slop that models add, and a script checks that the facts survived.

*Odslopuj* is Polish for "take the slop out". [Wersja polska](README.pl.md)

## Before and after

A paragraph from a made-up decision record, edited by the skill in Claude Code with Sonnet 5.5:

> **Bounded retries.** The worker retries a failed image at most 5 times, never more, and only when storage answers 503 or the connection times out, not on any other error, so a corrupt file is never retried, which could not succeed anyway and would only occupy the queue. The delay starts at 2 seconds and doubles instead of staying constant, because with a constant delay every worker would hit a recovering bucket at exactly the same moment. This is deliberately not configurable: a per-bucket setting was considered in review and rejected, so every bucket behaves the same and nobody has to look up which value applies.

becomes

> - The worker retries a failed image up to 5 times.
> - It retries only when storage answers 503 or the connection times out. A corrupt file would fail again and only occupy the queue.
> - The delay starts at 2 seconds and doubles. With a constant delay all workers would hit a recovering bucket at the same moment.
> - The values are not configurable, so every bucket behaves the same and nobody has to look up which value applies. A per-bucket setting was rejected in review.

## What it does

The skill edits decision records, RFCs, readmes, runbooks, postmortems, pull request descriptions, release notes and agent instructions. It tells three kinds of slop apart, because each needs a different repair:

| Kind | Example | Repair |
|---|---|---|
| Padding | "Kafka offers high throughput and scalability" | Tie it to the project or cut it |
| Armor | The paragraph above | Put the rule first, then each limit with its reason |
| Shorthand | "Export → queue (T4); no limit = full disk" | Write it out, even if the text gets longer |

A document that is fine stays as it is. Reasons, warnings and rejected options stay too. When a model has filled a document with decisions that nobody made, the skill asks you about them.

Regular editing keeps the facts. To remove details that have no bearing on an architecture decision, ask the skill to trim the ADR by relevance. It checks what the edit lost and explains why each cut was safe.

## Does it work?

We gave five documents to three agents, with the skill and without it. Models had written the documents. The script counted the numbers, links, pieces of code and status lines that changed. Claude Opus 5.5 and GPT-6.3-Astra also compared the edits of the first two agents in pairs, without knowing which one came from the skill.

| | Facts changed per edit, without the skill | with it | Judges preferred the skill |
|---|---|---|---|
| Claude Code, Sonnet 5.5 | 2.7 | 0.6 | 30 of 40 times |
| Codex, GPT-6.2-Sol | 12.2 | 0.1 | 37 of 40 times |
| Antigravity, Gemini 4 Neon | 12.6 | 0.4 | not compared |

The judges disagreed about Sonnet: Opus chose the skill in 10 of 20 comparisons, Astra in all 20.

The price is length. Without the skill the agents cut these documents to 70% of their length, and with it to 88%. Padded documents lose more: a readme full of praise went from 204 words to 72. [research/README.md](research/README.md) has the method and the limits of this test.

## Install

In Claude Code:

```text
/plugin marketplace add dxrgrabowski/odslopuj
/plugin install odslopuj@odslopuj
```

In Codex:

```bash
codex plugin marketplace add dxrgrabowski/odslopuj
codex plugin add odslopuj@odslopuj
```

In other agents, or in both at once:

```bash
npx skills add dxrgrabowski/odslopuj
```

You can also copy the folder `skills/odslopuj` to `~/.claude/skills/` or `~/.agents/skills/`. The checker needs Python 3.9 or later and nothing else. It reads Markdown.

## Use

Ask in your own words:

```text
This record sounds like ChatGPT. Fix docs/adr/0012-queue.md.
Review docs/runbook.md for slop, but don't change it.
Odchudź README.md, bo leje wodę.
Trim docs/adr/0012-queue.md by relevance. Remove facts that don't help readers understand or revisit the decision.
```

To have the agent clean up its own documents, add a line to the project's `AGENTS.md` or `CLAUDE.md`:

```text
After you write or change a document, use the odslopuj skill on it before you hand it over.
```

In Codex this line matters more. By default Codex shows the model [only the names of the skills](https://developers.openai.com/codex/skills), without their descriptions.

Read the diff before you commit. The skill lowers the risk of a lost fact but can't rule it out.

## The checker

The script also works without an agent:

```bash
python3 skills/odslopuj/scripts/odslopuj.py check docs/adr/0009-thumbnail-retries.md
git show HEAD:docs/adr/0009-thumbnail-retries.md | python3 skills/odslopuj/scripts/odslopuj.py compare - docs/adr/0009-thumbnail-retries.md
```

`check` shows where a document goes beyond 95% of the human-written documents that we measured:

```text
docs/adr/0009-thumbnail-retries.md: en, 499 words, 5 signals
  bold        layout    bold phrases: 8 per 1000 words, people up to 7 (lines 15, 21, 26, 31)
  contrast    armor     denied alternatives such as ", not…": 16 per 1000 words, people up to 4.5 (lines 16, 17, 21, 24, 26, 28, 32)
  chain       armor     consequence tails such as ", so…": 20 per 1000 words, people up to 5 (lines 10, 16, 19, 22, 23, 27, 28, 29, 31)
  emphasis    armor     emphatic words such as "never": 38.1 per 1000 words, people up to 7 (lines 10, 11, 15, 16, 18, 19, 22, 23, 27, 28, …)
  long        armor     sentences over 35 words: 35%, people up to 12 (lines 9, 15, 21, 24, 26, 29, 31)
A signal is a place to look, not a verdict. The project's own conventions come first.
```

`check` also reports leaked citation tokens such as `oaicite`, stray `<thinking>` tags, `utm_source=chatgpt.com` in links, and invisible characters such as `U+200B`. It gives the line and reason and leaves the file untouched. It skips YAML front matter, code examples and HTML comments. It allows backslash-escaped tags, the opening byte order mark and joiners that form emoji or occur in scripts that use them, such as Arabic.

`compare` shows what an edit lost or added:

```text
499 → 492 words (-1%)
  LOST  figure           503 (original, line 15)
  LOOK  heading          Evidence is gone (line 43)
1 fact differs. Restore each one, or say in your report why the reader can do without it.
Read both texts at each LOOK line. The meaning may have changed.
```

It compares numbers with their units, links, code and status lines, and it points out missing names, conditions, headings and comments. It can't tell when a sentence keeps its words and changes its meaning.

## Optional Claude Code hook

The hook is off after installation. Enable it to give Claude the checker's findings after a successful `Write`, `Edit` or `MultiEdit` of a `.md` or `.markdown` file. The hook leaves the file as saved and lets Claude continue.

If you installed the plugin, copy `skills/odslopuj/scripts/` to a folder outside Claude Code's plugin cache, such as `~/.claude/hooks/odslopuj/scripts/`. Keep `post_write_hook.py` and `odslopuj.py` together. Claude Code can delete old versions from its cache after a plugin update. Replace both copies when you want to use a newer checker.

Add this entry to `.claude/settings.json` for one project or `~/.claude/settings.json` for all your projects. Use the absolute path to `post_write_hook.py` outside the plugin cache. If you already have hooks, add this entry to the existing `PostToolUse` array.

```json
{
  "hooks": {
    "PostToolUse": [
      {
        "matcher": "Write|Edit|MultiEdit",
        "hooks": [
          {
            "type": "command",
            "command": "python3 \"/absolute/path/to/odslopuj/scripts/post_write_hook.py\""
          }
        ]
      }
    ]
  }
}
```

To disable the hook, remove its entry from `PostToolUse` in the same settings file. Remove the entry before you uninstall the plugin or delete the scripts folder.

## What it is not for

- Getting past AI detectors. A signal says that a text is tiring, not who wrote it.
- Translation, marketing copy and fiction.
- Lists of forbidden words. "Delve" and "seamless" didn't appear once in 134 English documents from models and from repositories with agent instructions. People use "in order to" and "furthermore" more often.

## Contributing

[CONTRIBUTING.md](CONTRIBUTING.md) says what gets in and how we check it. The most useful report is a text that the skill damaged.

## Credits

The ADR readability advice draws on [ste-plain-writing](https://github.com/Ryuketsukami/ste-plain-writing).

We learned from [humanizer](https://github.com/blader/humanizer), [stop-slop](https://github.com/hardikpandya/stop-slop), [skill-deslop](https://github.com/stephenturner/skill-deslop), [deslop-text](https://github.com/adamdunkels/deslop-text) and [humanizer-pl](https://github.com/pielas-activy/humanizer-pl), and wrote our own text. The license of [de-slopify](https://github.com/Dicklesworthstone/agent_flywheel_clawdbot_skills_and_integrations) shuts out Anthropic and OpenAI, so a Google model read it and described its ideas. We measured six and kept two.

The artifact checks draw on [blue-pencil](https://github.com/danjdewhurst/blue-pencil).

The optional hook was inspired by [humanize](https://github.com/kimhons/humanize).

## License

[MIT](LICENSE)
