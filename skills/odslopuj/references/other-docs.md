# Other technical documents

Find the document's type below. "First" is what the reader should meet on the first screen. "Slop" is what models add. "Leave" is what an eager editor breaks.

## README

- First: what the thing does, for whom, and the shortest command that shows it working.
- Slop: adjectives in place of a capability ("blazingly fast", "production-ready"), a feature list that repeats the introduction, an emoji on every heading, a table of contents for two screens of text, a badge nobody clicks.
- Leave: install commands, version requirements, limits, the license, headings that other sites link to.
- A claim about speed or quality needs a number or a link. Without one, say what the thing does and ask for the evidence.

## Runbook

- First: when to use it, what you need, how long it takes.
- Slop: an explanation of the technology between two steps, "simply" and "just", a step that says to verify but doesn't say what a good result looks like.
- Leave: the steps and their order, the commands, the warnings. Somebody reads this at 3 a.m., so repeating a warning next to the dangerous step is useful.
- Passive voice and imperative are both fine here. "Ask" and "decide" need a person: name the role when the document gives it.

## Postmortem

- First: what users couldn't do, from when to when, and why.
- Slop: a second timeline in prose, "human error", lessons that fit any outage ("improve monitoring"), action items with no owner.
- Leave: times, the order of events, uncertainty about the cause. Don't assign blame that the document doesn't assign.
- An action item without an owner or a date goes to the report as a question.

## Pull request description

- First: what changes for the user or the caller, and why now.
- Slop: a tour of the diff file by file, one change described under "Summary", "Changes" and "Impact", ticked boxes for checks that nobody ran.
- Leave: how it was tested, known gaps, linked issues, breaking changes, anything a reviewer has to decide.
- Keep a claim such as "all tests pass" only as strong as the author wrote it.

## Release notes and changelog

- First: what the reader can do now, or what they must do before upgrading.
- Slop: "various improvements", excitement, the internal name of a refactoring.
- Leave: version numbers, dates, issue links, the words that mark a breaking change. "Now" and "no longer" belong here.

## Reference and architecture documents

- First: what the component is responsible for and where its limits are.
- Slop: the history of the change ("now supports", "has been updated to"), a sentence that announces the next section, a diagram described again in prose.
- Leave: terms that the code uses, even when a nicer word exists. One thing has one name.
- Describe what is. What was belongs in the changelog.

## Agent instructions (`AGENTS.md`, `CLAUDE.md`, `SKILL.md`)

- First: what the agent has to do differently in this project.
- Slop: advice that any agent already follows ("write clean code"), one rule stated three times with growing capitals, a rule without a reason that the agent can't apply to a new case.
- Leave: exact commands, paths, the strength of a rule. Weakening "must" to "should" changes behaviour.
- An agent reads the whole file in each session, so a line has to earn its place.

## Commit message

- First: what the commit does, in the project's format.
- Slop: a tail that praises the change: "to improve readability and maintainability".
- Leave: the type prefix, issue references, sign-offs.
