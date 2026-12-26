# Instructions for agents

This repository ships one agent skill, `skills/odslopuj/`. Everything outside that folder supports it and never reaches the user.

[CONTRIBUTING.md](CONTRIBUTING.md) applies to you as well: evidence for each rule, commits that can be released one by one, checks, versions. In addition:

- Write the skill, the code and the documentation in English. `README.pl.md` is Polish, and so are the examples about Polish.
- Run the checks from `CONTRIBUTING.md` before each commit. If you couldn't run one, say so.
- After you change a document, use the skill on it: read `skills/odslopuj/SKILL.md` and follow it.
- Work on a branch and open a pull request. The owner merges, tags releases and changes repository settings.
- Invent the sample documents. Don't copy from the owner's other projects, from client work or from pages you found, and scan the diff for names before you push.
- Don't copy from other skills. Learn from them, write your own text and name them under "Credits" in the README. Don't open `de-slopify` from the Flywheel collection in Claude Code or Codex. Its license forbids showing it to Anthropic and OpenAI, and each copy has to carry that condition. A model from another company may read it and describe the ideas in its own words.
- Don't add yourself or another tool as an author of commits, pull requests or files.
