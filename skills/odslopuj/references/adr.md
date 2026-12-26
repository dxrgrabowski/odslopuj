# Decision records, RFCs and design documents

The reader comes back in a year with two questions: why is it like this, and what happens if I change it? Text that helps with neither is slop, even when it is true.

## Section by section

| Part | The reader needs | Usual slop | Repair |
|---|---|---|---|
| Title | The decision | A topic: "Message broker evaluation" | "RabbitMQ carries orders to the warehouse", unless other files link to the old title |
| Status, date, deciders | Exact values | Placeholders | Leave them and ask |
| Context | The force behind the choice: a limit, a failure, a number | How the industry works, what the product is, the decision told too early | Start with the force |
| Decision | One sentence that says what we do, and then why | "After careful analysis we have decided to leverage…" | "We use…" when it is in force, "We will use…" when it is proposed |
| Alternatives | What each option offered and which constraint ruled it out | Symmetric pros and cons | One to three sentences per option |
| Consequences | What gets harder, what has to stay true, what breaks, what should improve | The reasons once more, "ensures scalability" | Costs and obligations first, an expected effect in one plain sentence |
| Evidence | A link, a commit, a measurement | "Tests confirm" | Keep the pointer and don't strengthen the claim |

Keep the order of the sections: the title already carries the decision, so nothing has to move to the top. When all the content of a section is gone, its heading goes too, unless the template requires it.

## One reason, one place

A generated record gives each reason three times: as a constraint in the context, as a pro or a con, and once more as a justification. Say it once, right under the decision, because that is where the reader asks why. The context keeps the situation and the numbers. An alternative keeps what it offered and what ruled it out.

## Only decisions that somebody made

Models complete templates. Ask for a record with four facts and you get a rollout plan, acceptance criteria, monitoring, a fallback and conditions for revisiting. Each of them reads like a decision of the team. In your own draft such a passage goes. In somebody else's record it stays, and you ask whether the team decided it.

- A good record of a small decision fits on one screen.
- When no cost is listed, ask what the decision costs. Don't make one up.
- When an alternative has no real reason against it, ask who considered it.

## Decision or implementation

A record explains why. Field lists, flags, limits kept in a constant and control flow live in the code and change without the record. When a passage repeats them, don't delete it on your own. Name it in the report and say where it belongs. The record keeps the rule and what breaks when somebody ignores it.

## Records grow armor

Each review adds a caveat, until the decision disappears under answers to old comments. Put the rule first and give each limit its own line. Keep the reasons and the rejected ideas, because they stop the team from having the same argument again. Cut the arguing.

Before:

```text
- **Strict cache lifetime.** A rendered report is cached for 15 minutes, never longer, and only for finished months,
  not for the current one, whose numbers still change, so nobody can ever see stale totals there. The cache is cleared
  on every deploy instead of being migrated, because a new template would otherwise be mixed with old output. This is
  deliberately a fixed value: a setting per customer was discussed and turned down, since support would have to check
  it in every single ticket.
```

After:

```text
### Report cache

- A rendered report is cached for 15 minutes.
- Reports for the current month are not cached, because their numbers still change.
- A deploy clears the cache. Otherwise old output would mix with a new template.
- The lifetime can't be configured. A setting per customer was rejected, because support would have to check it in
  each ticket.
```

## Shorthand hides who does what

Before:

```text
- Zdjęcia → CDN (P3); miniatury: 2 rozmiary, reszta = na żądanie; stare linki: przekierowanie, patrz pkt 4.
```

After, once `P3` turned out to be a point in the project's plan:

```text
Zdjęcia serwujemy przez CDN (punkt P3 planu). Gotowe miniatury mają 2 rozmiary, a inne powstają na żądanie.
Stare linki przekierowujemy tak, jak opisuje punkt 4.
```

## Padding hides the cost

Before:

```text
**Zalety:**
- Wysoka wydajność i skalowalność rozwiązania.
- Duża społeczność i bogata dokumentacja.
- Zespół zna już SQLite z aplikacji mobilnej.

**Wady:**
- Ograniczona obsługa równoległych zapisów.
```

After. The first two items fit any database. The context of the record said that only the nightly import writes, and that fact settles the last item:

```text
Zespół zna SQLite z aplikacji mobilnej. Baza obsługuje jeden zapis naraz, co wystarczy, bo dane
zapisuje do niej tylko nocny import.
```

## Before you edit an accepted record

Some projects freeze accepted records and write a new one instead. Check the project's rules first. If records are frozen, change nothing and give the author a report.
