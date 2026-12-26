# Polish

Polish slop in technical documents is mostly grammar: verbs turn into nouns, sentences lose their subject, and statements collect caveats. Lists of forbidden words catch little of it. "Kompleksowy", "holistyczny" and "krajobraz" didn't appear once in 136 documents from models and from repositories with agent instructions.

## What models overuse

"Times" says how many times more often a phrase appears in decision records from repositories with agent instructions than in Polish documentation written by people. A single occurrence proves nothing. Look for clusters.

| Phrase | Times | Repair |
|---|---|---|
| `realny`, `świadomy`, `twardy` | 12–50 | Drop the adjective. For "świadomy kompromis" name what you gave up |
| `bez zmian`, `pozostaje` | 17, 11 | "Zostaje", or cut it: a record says what changes |
| `Brak …` as a whole sentence | 13 | Say what is missing and to whom: "Formularz nie zapisuje szkicu" |
| `wyłącznie`, `spójny` | 7 | "Tylko" or no word at all. For "spójny" say what agrees with what |
| `bez …` | 6 | Keep it when the absence matters to the reader |
| `wymaga` with a noun | 4 | Say who does what: "Przed wydaniem tester sprawdza eksport" |
| `, nie X` closing a sentence | 3 | Cut the denied half unless a reader would assume it |
| `a, b i c` | 3 | Cut an item that only rounds the list off: "papier, toner i ogólny stan". Keep a list of facts |
| `konieczność`, `w zakresie`, `pod kątem` | 8–19 when a model writes from a short request | A verb: "trzeba", "sprawdź, czy" |
| `---` between sections | 5 when a model writes from a short request | Cut it. The heading already separates them |

## Verbs, not nouns

A chain of nouns hides who acts. Turn it back into a sentence.

| Before | After |
|---|---|
| Konieczność ręcznego zatwierdzania zwrotów przez księgowość. | Księgowość zatwierdza zwroty ręcznie. |
| Przeprowadzenie weryfikacji poprawności kopii. | Sprawdź, czy kopia jest poprawna. |
| Zapewnienie czytelności raportu wymaga ograniczenia liczby kolumn. | Żeby raport był czytelny, trzeba ograniczyć liczbę kolumn. |
| Brak możliwości edycji wysłanej faktury. | Wysłanej faktury nie da się zmienić. |

When the document doesn't say who acts, don't guess. Write "trzeba" or the team's "usuwamy", and ask in the report if responsibility matters.

## Contrast and consequence

- `, a nie X`: keep it when the reader would really assume X. "Kopia obejmuje bazę, a nie pliki użytkowników" warns about something. "Liczymy wiersze, a nie pliki" usually doesn't.
- `to nie X, to Y` (or two short sentences `To nie X. To Y.`): say Y.
- `nawet` after a negation carries a warning, so keep both. "Paczki w drodze nie zatrzymamy nawet na prośbę klienta" doesn't mean "paczkę wysyłamy, także na prośbę klienta".
- `, co pozwala…`, `, dzięki czemu…`, `, zapewniając…`: if the effect is a fact, give it its own sentence. If it is praise, cut it.
- `, więc` in sentence after sentence: keep it where the consequence isn't obvious.
- Two short sentences that explain each other read better as one: "Import trwa godzinę, bo czyta plik linia po linii."

## Calques and officialese

People write these too, so they prove nothing about the author. Fix them when you rewrite the sentence anyway.

| Instead of | Write |
|---|---|
| adresować problem | rozwiązać, zająć się |
| wspierać format | obsługiwać format |
| dedykowany serwis | osobny serwis, serwis do … |
| w oparciu o | na podstawie |
| w celu zapewnienia | żeby |
| jest w stanie | może, potrafi |
| posiada | ma |
| funkcjonalność | funkcja |
| na ten moment, na koniec dnia | teraz, ostatecznie |

## Terms

Keep the English terms the team uses: endpoint, worker, payload, merge, deploy, pull request. Inflect them the way the document does. Translate a word only when the document already uses the Polish one. Don't call one thing by two names for variety.

## Punctuation and layout

- The Polish dash is `—` or `–` with a space on both sides. A hyphen is not a substitute. To have fewer dashes, rebuild the sentence with a comma, a colon or a full stop. Leave ranges such as `17–19`.
- Headings take a capital letter in the first word only: "Kluczowe decyzje projektowe".
- Follow the document's quotation marks and its way of starting list items.

## Leave alone

- Impersonal and first-person plural forms in procedures: "należy zatrzymać usługę", "uruchamiamy skrypt".
- Formal wording in contracts and official documents.
- A blunt or colloquial phrase that the author chose.
- Short list items that are clear without a verb: names, files, a field with its value (`TTL: 120 s`).
