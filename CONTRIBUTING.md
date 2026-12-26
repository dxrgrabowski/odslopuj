# Contributing

People install this skill and let it edit their documents without watching. That sets the bar: a wrong rule damages somebody's decision record, and they may not notice.

For a typo or a broken link, open a pull request. For a new rule or a change in behaviour, open an issue with an example first.

## What gets in

A rule for the skill needs five things:

1. Evidence. Show how often models write the phrase compared with people. `research/measure.py` counts it. A phrase that people use just as often is a matter of taste and stays out.
2. A before and an after. Both made up, both plausible.
3. A limit. Say when the phrase should be left alone.
4. A test. A unit test for the script, or an eval case for an instruction.
5. Room. An agent reads the text on each use. `SKILL.md` has a budget of 1,800 words and a reference file 950, so a new rule usually replaces a weaker one.

We turn down:

- tricks for getting past AI detectors
- rules that add facts, opinions or personality to a document
- text or code under a license that restricts who may use it, even when it is called MIT
- dependencies in the shipped folder `skills/odslopuj/`

## Each commit can be released

- It does one thing and passes the checks below on its own. CI runs them on each commit of a pull request.
- Code, tests, documentation and the changelog entry for one change go together.
- The message follows [Conventional Commits](https://www.conventionalcommits.org/en/v1.0.0/): `feat:`, `fix:`, `docs:`, `test:`, `ci:` or `chore:`. The subject says what changes and the body says why.
- It holds no secrets, no personal data and no text from private or client documents. The sample documents in this repository are made up.
- It credits people, not tools.

## Pull requests

- One topic per pull request. Say what changes for somebody who uses the skill and how you checked it.
- When you change `SKILL.md` or a reference file, run the evals on two models from different vendors, before and after the change, and paste both summaries.
- `README.md` and `README.pl.md` change together. A test compares their structure.
- Somebody other than the author reviews it. A different model counts as a reviewer, and a person merges.

## Checks

```bash
python3 -m unittest discover -s tests
ruff check . && ruff format --check .
```

The tests also run our own checker on the documentation, so the project has to follow its own advice.

Evals call a real agent on your account:

```bash
python3 evals/run.py --agent claude --model claude-sonnet-5-5
python3 evals/run.py --agent codex --model gpt-6.2-sol
```

Models answer differently each time. Repeat a failing case with `--runs 3` before you change a rule because of it.

## Versions

The version describes behaviour, following [Semantic Versioning](https://semver.org):

- Major: the skill may now change something it used to protect, or a command or option disappears.
- Minor: a new rule, signal, document type or language.
- Patch: clearer wording, fewer false alarms.

`SKILL.md`, `.claude-plugin/plugin.json` and the first heading in `CHANGELOG.md` carry the same version. A test compares them.
