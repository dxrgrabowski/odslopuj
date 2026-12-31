# Decision records, RFCs and design documents

The reader comes back asking why we chose this and what happens if they change it: show the decision, reason, main trade-off and revisit triggers.

## Section by section

| Part | The reader needs | Usual slop | Repair |
|---|---|---|---|
| Title | The decision | A topic: "Message broker evaluation" | "RabbitMQ carries orders to the warehouse", unless other files link here |
| Status, date, deciders | Exact values | Placeholders | Leave them and ask |
| Context | A limit, failure or number behind the choice | Industry or product background, decision told early | Start with what drove the choice |
| Decision | One sentence saying what we do, then why | "After careful analysis we have decided to leverage…" | "We use…" when in force, "We will use…" when proposed |
| Alternatives | What each option offered and what ruled it out | Symmetric pros and cons | One to three sentences per option |
| Consequences | Costs, obligations, failure conditions, expected effects | Repeated reasons, "ensures scalability" | Costs and obligations first, one plain expected effect |
| Evidence | A link, commit or measurement | "Tests confirm" | Keep the pointer; don't strengthen the claim |

Keep section order; the title gives the decision. Drop empty sections unless required.

## One reason, one place

A generated record gives each reason three times: as a constraint in Context, as a pro or a con, and once more as a justification. Say it once, under the decision, where the reader asks why. Context keeps the situation and numbers. An alternative keeps what it offered and what ruled it out.

## Only decisions that somebody made

Models fill templates. From four facts they invent a rollout plan, acceptance criteria, monitoring, a fallback and revisit triggers, each reading like a team decision. Delete those from your own draft. In somebody else's record, leave them and ask whether the team decided them.

- A small decision fits on one screen.
- If no cost is listed, ask what it costs. Don't invent one.
- If an alternative lacks a rejection reason, ask who considered it.

## Decision or implementation

A record explains why. Field lists, flags, constants and control flow change with the code. When a passage repeats them, leave it and say in the report where it belongs. Keep the rule and what breaks if people ignore it.

## Records grow armor

Reviews bury decisions in caveats. Put the rule first and each limit on its own line. Keep reasons and rejected ideas so the team doesn't repeat the debate. Cut the arguing.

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

After checking the project plan:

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

After. The first two items fit any database. Context gives the limit:

```text
Zespół zna SQLite z aplikacji mobilnej. Baza obsługuje jeden zapis naraz, co wystarczy, bo dane
zapisuje do niej tylko nocny import.
```

## Trim facts only on request

Cut true details only on explicit relevance-trim requests (e.g., "usuń z ADR-a nieistotne fakty"). Regular edits keep facts.

- Keep the decision, reasons, constraints, exceptions, revisit triggers, why alternatives lost, material costs, risks, obligations, consequences, evidence, useful context, required metadata and links. Follow project rules for accepted records.
- Cut a detail only if removing it leaves the choice, consequences and revisit context intact (e.g., a scratch filename in backticks). When unsure, keep it.
- Run `odslopuj.py compare` and check meaning. Under "Removed", name each cut fact (value or filename) and why it was safe. Let content set length.

## Make the choice easy to read

Where a sentence is hard to scan, borrow from Simplified Technical English: name who acts when passive voice hides it, split tangled sentences and prefer plain words that keep exact claims. Keep precise technical terms and explain unfamiliar ones.

```text
Before: After each download, the checksum is verified by the importer.
After: The importer checks the checksum after each download.

Przed: Po imporcie następuje weryfikacja liczby rekordów przez operatora.
Po: Po imporcie operator sprawdza liczbę rekordów.
```

## Before you edit an accepted record

Some projects freeze accepted records and supersede them. Check project rules first; if frozen, leave the file alone and report.
