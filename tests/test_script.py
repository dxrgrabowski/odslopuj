"""Tests for skills/odslopuj/scripts/odslopuj.py. All sample documents are made up."""

from __future__ import annotations

import io
import json
import os
import re
import subprocess
import sys
import tempfile
import textwrap
import time
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from typing import ClassVar

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "skills" / "odslopuj" / "scripts"))

import odslopuj  # noqa: E402


def document(text: str) -> odslopuj.Document:
    return odslopuj.Document(textwrap.dedent(text).lstrip("\n"))


def signals(text: str, language: str) -> dict[str, odslopuj.Signal]:
    return {signal.name: signal for signal in odslopuj.find_signals(document(text), language)}


def differences(before: str, after: str) -> list[tuple[str, str, str]]:
    found = odslopuj.compare_documents(document(before), document(after))
    return [(item.level, item.kind, item.text) for item in found]


class ReadingMarkdown(unittest.TestCase):
    def test_prose_keeps_offsets_and_hides_protected_text(self) -> None:
        doc = document(
            """
            ---
            title: Kolejka
            ---
            # Kolejka `orders`

            Opis [umowy](https://example.com/a_(b)), zob. https://example.com/c.

            <!-- notatka -->
            """
        )
        self.assertEqual(len(doc.prose), len(doc.raw))
        self.assertEqual(doc.prose.count("\n"), doc.raw.count("\n"))
        for hidden in ("title", "orders", "example.com", "notatka"):
            self.assertNotIn(hidden, doc.prose)
        self.assertEqual(doc.front_matter, "---\ntitle: Kolejka\n---")
        self.assertEqual([item.text for item in doc.links], ["https://example.com/a_(b)", "https://example.com/c"])
        self.assertEqual(doc.code_spans, [odslopuj.Item("orders", 4)])

    def test_front_matter_counts_only_at_the_top(self) -> None:
        self.assertEqual(document("Tekst\n\n---\na: b\n---\n").front_matter, "")
        empty = document("---\n---\n# Runbook\n\nStop `orders` within 5 minutes.\n\n---\n\n## Next\n")
        self.assertEqual(empty.front_matter, "---\n---")
        self.assertIn("Stop", empty.prose)
        divider = document("---\n# Runbook\n\nStop `orders` within 5 minutes.\n\n---\n\n## Next\n")
        self.assertEqual(divider.front_matter, "")
        self.assertIn("Stop", divider.prose)

    def test_indented_fence_or_blockquote_fence_inside_code_does_not_close_outer_fence(self) -> None:
        nested = document('```python\ndef f():\n    return """\n    ```\n    """\n```\n\nWe retry 5 times. [TBD]\n')
        self.assertEqual(len(nested.code_blocks), 1)
        self.assertIn("We retry 5 times", nested.prose)
        quoted = document("```md\n> ```\n```\n\nWe retry 5 times.\n")
        self.assertEqual(len(quoted.code_blocks), 1)
        self.assertIn("We retry 5 times", quoted.prose)
        trailing = document("```\na\n```>\nb\n```\n\nKeep 99 retries.\n")
        self.assertEqual(len(trailing.code_blocks), 1)
        self.assertIn("Keep 99 retries", trailing.prose)
        indented_fence = document("Example:\n\n    ```\n    echo hi\n\nImportant rule: keep 50 retries.\n")
        self.assertEqual(len(indented_fence.code_blocks), 1)
        self.assertIn("keep 50 retries", indented_fence.prose)

    def test_comment_or_pre_inside_code_span_and_fence_inside_comment(self) -> None:
        doc = document("Escape `<!--` and `<pre>` here.\n\nWe retry 5 times. [TBD]\n\n<!-- note -->\n</pre>\n")
        self.assertIn("We retry 5 times", doc.prose)
        self.assertEqual([item.text for item in doc.code_spans], ["<!--", "<pre>"])
        self.assertEqual(len(doc.comments), 1)
        commented = document("<!--\n```\n-->\n\nWe retry 5 times.\n")
        self.assertEqual(commented.code_blocks, [])
        self.assertIn("We retry 5 times", commented.prose)
        pre_comment = document("<pre>\n<!-- keep me -->\nrm -rf /tmp/x\n</pre>\n")
        self.assertEqual(pre_comment.comments, [])
        self.assertEqual(pre_comment.code_blocks[0].text, "<pre>\n<!-- keep me -->\nrm -rf /tmp/x\n</pre>")

    def test_unmatched_backticks_do_not_cross_fences_lists_or_table_rows(self) -> None:
        cases = (
            ("Open a block with ``` like this:\n```sh\nrm -rf /data\n```\nDone.\n", "/data", "/srv"),
            ("Press the ` key.\n```sh\necho `date`\nrm -rf /data\n```\n", "/data", "/srv"),
            ("- Press the ` key.\n  ```sh\n  echo `date`\n  rm -rf /data\n  ```\n", "/data", "/srv"),
        )
        for before, old, new in cases:
            with self.subTest(before[:30]):
                found = differences(before, before.replace(old, new))
                self.assertIn(("lost", "code block"), {(level, kind) for level, kind, _ in found})
        table = document("| Col |\n|---|\n| stray ` tick |\n| keep 42 |\n| other ` tick |\n")
        self.assertIn("keep 42", table.prose)
        items = document("- item with ` stray tick\n- keep 42 retries\n- another ` stray tick\n")
        self.assertIn("keep 42 retries", items.prose)
        # Multi-line code spans inside one paragraph must not break on pipes, lazy quote lines or "30.",
        # while a ">" blank line inside a blockquote still ends the paragraph.
        for before in (
            "Run `cat x\n| grep y` then `rm -rf /data` now.\n",
            "> Run `make\nbuild` then `rm -rf /data` now.\n",
            "Set `retry\n30. max` then run `rm -rf /data` now.\n",
            "> Press the ` key.\n>\n> Run `rm -rf /data` now.\n",
        ):
            with self.subTest(before[:25]):
                found = differences(before, before.replace("/data", "/srv"))
                self.assertIn(("lost", "code", "rm -rf /data"), found)

    def test_unmatched_backticks_stop_at_ordered_items_table_rows_and_headings(self) -> None:
        cases = (
            ("1. Open.\n2. Press the ` key.\n3. Run `rm -rf /data` now.", 3),
            ("2. Line one\n   line two with ` key.\n3. Run `rm -rf /data` now.", 3),
            ("2) Line one\nline two with ` key.\n3) Run `rm -rf /data` now.", 3),
            ("1. Open the editor.\n   - Press the ` key.\n2. Run `rm -rf /data` now.", 3),
            ("1. Open.\n   - Type.\n\n   Press the ` key.\n2. Run `rm -rf /data` now.", 5),
            ("> 1. Open.\n>\n>    Press the ` key.\n> 2. Run `rm -rf /data` now.", 4),
            ("Key | Meaning\n--- | ---\n` | backtick key\n`rm -rf /data` | deletes", 4),
            ("` | Meaning\n--- | ---\n`rm -rf /data` | deletes", 3),
            ("> Key | Meaning\n> --- | ---\n> ` | backtick key\n> `rm -rf /data` | deletes", 4),
            ("Press the ` key.\nKey | `rm -rf /data`\n--- | ---\nKey | deletes", 2),
            ("## The ` key\nRun `rm -rf /data` now.", 2),
            ("> ## The ` key\n> Run `rm -rf /data` now.", 2),
            ("> Press the ` key.\n> ## Run `rm -rf /data` now", 2),
            ("- ## The ` key\n  Run `rm -rf /data` now.", 2),
            ("10. Open.\n\n    ## The ` key\n    Run `rm -rf /data` now.", 4),
            ("10. Open.\n    ## The ` key\n    Run `rm -rf /data` now.", 3),
        )
        for before, line in cases:
            with self.subTest(before=before):
                after = before.replace("/data", "/")
                self.assertEqual(document(before).code_spans, [odslopuj.Item("rm -rf /data", line)])
                self.assertEqual(document(after).code_spans, [odslopuj.Item("rm -rf /", line)])
                found = differences(before, after)
                self.assertIn(("lost", "code", "rm -rf /data"), found)

    def test_wrapped_number_in_prose_does_not_start_ordered_list(self) -> None:
        doc = document("Set `retry\n30. max` and use `next\n40. max`.")
        self.assertEqual(doc.code_spans, [odslopuj.Item("retry 30. max", 1), odslopuj.Item("next 40. max", 2)])
        doc = document("Show the limit of\n30. max `retry\n40. max`.")
        self.assertEqual(doc.code_spans, [odslopuj.Item("retry 40. max", 2)])

    def test_wrapped_number_inside_ordered_item_stays_in_code_span(self) -> None:
        for before in (
            "1. Set `retry\n   30. max` and use `rm -rf /data` now.",
            "1.\tSet `retry\n\t30. max` and use `rm -rf /data` now.",
        ):
            with self.subTest(before=before):
                after = before.replace("/data", "/")
                self.assertEqual(
                    document(before).code_spans, [odslopuj.Item("retry 30. max", 1), odslopuj.Item("rm -rf /data", 2)]
                )
                self.assertEqual(
                    document(after).code_spans, [odslopuj.Item("retry 30. max", 1), odslopuj.Item("rm -rf /", 2)]
                )
                self.assertIn(("lost", "code", "rm -rf /data"), differences(before, after))

    def test_list_marker_with_pipe_ends_table(self) -> None:
        before = "Key | M\n--- | ---\na | b\n- Run `x |\n  y` and `rm -rf /data` now."
        after = before.replace("/data", "/")
        self.assertEqual(document(before).code_spans, [odslopuj.Item("x | y", 4), odslopuj.Item("rm -rf /data", 5)])
        self.assertEqual(document(after).code_spans, [odslopuj.Item("x | y", 4), odslopuj.Item("rm -rf /", 5)])
        self.assertIn(("lost", "code", "rm -rf /data"), differences(before, after))

    def test_table_header_and_rows_stay_at_the_same_quote_depth(self) -> None:
        for text in (
            "> Key | Meaning\n--- | ---\n> Run `make |\nbuild` now.",
            "> Key | Meaning\n> --- | ---\nRun `make |\nbuild` now.",
        ):
            with self.subTest(text=text):
                self.assertEqual(document(text).code_spans, [odslopuj.Item("make | build", 3)])

    def test_fenced_table_text_stays_in_code_block(self) -> None:
        fence = "```text | Example\nKey | Meaning\n--- | ---\n` | backtick key\n`rm -rf /data` | deletes\n```"
        before = f"Key | Meaning\n--- | ---\n{fence}\nRun `make |\nbuild` now."
        doc = document(before)
        self.assertEqual(doc.code_blocks, [odslopuj.Item(fence, 3)])
        self.assertEqual(doc.code_spans, [odslopuj.Item("make | build", 9)])
        changed_fence = fence.replace("/data", "/")
        after = before.replace(fence, changed_fence)
        found = differences(before, after)
        self.assertIn(("lost", "code block", fence), found)
        self.assertIn(("added", "code block", changed_fence), found)

    def test_code_blocks_in_lists_with_tildes_and_unclosed(self) -> None:
        doc = document(
            """
            - krok

              ```sh
              echo "**nie**"
              ```

            ~~~
            ```
            ~~~

            ```
            bez końca
            """
        )
        self.assertEqual([item.line for item in doc.code_blocks], [3, 7, 11])
        self.assertNotIn("nie", doc.prose)
        self.assertNotIn("końca", doc.prose)

    def test_longer_fence_is_not_closed_by_a_shorter_one(self) -> None:
        doc = document("````\n```\nkod\n```\n````\n\nproza\n")
        self.assertEqual(len(doc.code_blocks), 1)
        self.assertIn("proza", doc.prose)

    def test_code_span_with_backtick_inside_and_no_span_across_paragraphs(self) -> None:
        self.assertEqual(document("``a ` b``").code_spans, [odslopuj.Item("a ` b", 1)])
        self.assertEqual(document("koszt ` jeden\n\ndrugi ` akapit").code_spans, [])

    def test_code_keeps_its_own_indentation(self) -> None:
        doc = document("- krok\n\n  ```yaml\n  a:\n    b: 1\n  ```\n")
        self.assertEqual(doc.code_blocks[0].text, "```yaml\na:\n  b: 1\n```")

    def test_indented_and_preformatted_code(self) -> None:
        doc = document("Uruchom:\n\n    rm -rf /var/data\n\nPotem:\n\n<pre>\na -> b\n</pre>\n")
        self.assertEqual([item.text for item in doc.code_blocks], ["    rm -rf /var/data", "<pre>\na -> b\n</pre>"])
        self.assertNotIn("->", doc.prose)

    def test_indented_console_prompt_is_code(self) -> None:
        for before, code in (
            ("Clear the disk:\n\n    > rm -rf /data\n    > exit\n\nDone.", "    > rm -rf /data\n    > exit"),
            ("Clear the disk:\n\n\t> rm -rf /data\n\nDone.", "\t> rm -rf /data"),
            ("> Clear:\n>\n>     > rm -rf /data\n>     > exit\n> > Backup", ">     > rm -rf /data\n>     > exit"),
            ("1. Clear:\n\n       > rm -rf /data", "       > rm -rf /data"),
            ("> 1. Clear:\n>\n>        > rm -rf /data", ">        > rm -rf /data"),
        ):
            with self.subTest(before=before):
                self.assertEqual(document(before).code_blocks, [odslopuj.Item(code, 3)])
                self.assertIn(("lost", "code block", code), differences(before, before.replace("/data", "/")))

    def test_indented_code_starts_four_columns_into_list_content(self) -> None:
        for marker, prose_indent, code_indent in (
            ("1.", "\t", "\t\t"),
            ("1.", "   ", "       "),
            ("-", "\t", "\t\t"),
            ("-", "  ", "      "),
        ):
            with self.subTest(marker=marker, code_indent=code_indent):
                code = f"{code_indent}rm -rf /data\n{code_indent}> exit"
                next_marker = "2." if marker == "1." else marker
                before = (
                    f"{marker} Stop.\n\n{prose_indent}Clear:\n\n{code}\n\n{prose_indent}Check.\n{next_marker} Start."
                )
                doc = document(before)
                self.assertEqual(doc.code_blocks, [odslopuj.Item(code, 5)])
                self.assertIn("Check.", doc.prose)
                self.assertIn(("lost", "code block", code), differences(before, before.replace("/data", "/")))

    def test_quote_at_list_content_column_is_a_blockquote(self) -> None:
        before = "10. Step\n\n    > quoted note with `rm -rf /data`"
        doc = document(before)
        self.assertEqual(doc.code_blocks, [])
        self.assertEqual(doc.code_spans, [odslopuj.Item("rm -rf /data", 3)])
        self.assertIn(("lost", "code", "rm -rf /data"), differences(before, before.replace("/data", "/")))

    def test_html_block_after_list_closes_list_before_code(self) -> None:
        for html_line in ("<!-- list ends -->", "<div>list ends</div>", "<hr>", "<section>"):
            with self.subTest(html_line=html_line):
                before = f"- Stop the server.\n- Clear the disk:\n{html_line}\n\n    rm -rf /data"
                doc = document(before)
                self.assertEqual(doc.code_blocks, [odslopuj.Item("    rm -rf /data", 5)])
                self.assertIn(
                    ("lost", "code block", "    rm -rf /data"),
                    differences(before, before.replace("/data", "/")),
                )

    def test_html_block_inside_list_item_stops_outdented_continuation(self) -> None:
        for html_line in ("  <!-- needs root -->", "  <div>x</div>"):
            with self.subTest(html_line=html_line):
                before = f"- Stop the server.\n- Clear the disk:\n{html_line}\nThen run:\n\n    rm -rf /data"
                doc = document(before)
                self.assertEqual(doc.code_blocks, [odslopuj.Item("    rm -rf /data", 6)])
                self.assertIn(
                    ("lost", "code block", "    rm -rf /data"),
                    differences(before, before.replace("/data", "/")),
                )

    def test_non_block_html_and_indented_tag_keep_inline_code_span(self) -> None:
        for line in ("<table-name>", "</pre>", "<br>", "<span>", "    <p>"):
            with self.subTest(line=line):
                before = f"Restore one table with `pg_restore --table\n{line} --dbname /data` as root."
                span = f"pg_restore --table {line.lstrip()} --dbname /data"
                self.assertEqual(document(before).code_spans, [odslopuj.Item(span, 1)])
                self.assertIn(("lost", "code", span), differences(before, before.replace("/data", "/")))

    def test_list_markers_inside_html_block_do_not_open_a_list(self) -> None:
        for before, code_line in (
            ("</details>\n2. Stop the server, then\nclear the disk:\n\n    rm -rf /data", 5),
            ("</details>\n- Stop the server, then\nclear the disk:\n\n    rm -rf /data", 5),
            ("<p>Keep the limit below\n30. Then clear the disk:</p>\n\n    rm -rf /data", 4),
        ):
            with self.subTest(before=before):
                doc = document(before)
                self.assertEqual(doc.code_blocks, [odslopuj.Item("    rm -rf /data", code_line)])
                self.assertIn(
                    ("lost", "code block", "    rm -rf /data"),
                    differences(before, before.replace("/data", "/")),
                )

    def test_continued_list_item_is_not_code(self) -> None:
        doc = document("1. Krok\n\n    Dalszy ciąg kroku.\n\n    - punkt\n")
        self.assertEqual(doc.code_blocks, [])
        self.assertIn("Dalszy", doc.prose)

    def test_blockquote_outside_list_allows_following_indented_code(self) -> None:
        for before in (
            "1. Stop the server.\n2. Clear the disk.\n\n> Back up first.\n\n    rm -rf /data",
            "- Stop.\n\n> Back up.\n\n    rm -rf /data",
            "- Stop.\n> Back up.\n\n    rm -rf /data",
            "1. Step\n   > 1. More\n> Back up.\n\n    rm -rf /data",
            "> 1. Step\n> > quote\n>\n>     rm -rf /data",
            "> 1. Step\n>\t> quote\n>\n>     rm -rf /data",
        ):
            with self.subTest(before=before):
                after = before.replace("/data", "/")
                command_line = before.split("\n")[-1]
                self.assertEqual(document(before).code_blocks, [odslopuj.Item(command_line, before.count("\n") + 1)])
                self.assertIn(("lost", "code block", command_line), differences(before, after))

    def test_blockquote_inside_list_keeps_outer_item_open(self) -> None:
        for before in (
            "1. Step\n   > note\n\n   Still item\n2. Run `rm -rf /data`",
            "1. Step\n   > note\n\n    Still item with ` key.\n2. Run `rm -rf /data`",
            "> 1. Step\n>    > inner quote\n>\n>     Still item with ` key.\n> 2. Run `rm -rf /data`",
            "> 1. Step\n>\t > inner quote\n>\n>     Still item with ` key.\n> 2. Run `rm -rf /data`",
        ):
            with self.subTest(before=before):
                after = before.replace("/data", "/")
                doc = document(before)
                self.assertEqual(doc.code_blocks, [])
                self.assertEqual(doc.code_spans, [odslopuj.Item("rm -rf /data", before.count("\n") + 1)])
                self.assertIn(("lost", "code", "rm -rf /data"), differences(before, after))

    def test_reference_links_and_footnotes(self) -> None:
        doc = document("Zob. [umowę][1] i pomiar[^1].\n\n[1]: https://example.com/u\n[^1]: Zmierzone na 40 hostach.\n")
        self.assertEqual([item.text for item in doc.links], ["https://example.com/u"])
        self.assertIn("40 hostach", doc.prose)

    def test_links_in_html(self) -> None:
        doc = document('<a href="https://example.com/a"><img src="b.png"></a>')
        self.assertEqual({item.text for item in doc.links}, {"https://example.com/a", "b.png"})

    def test_windows_line_endings_and_byte_order_mark(self) -> None:
        doc = odslopuj.Document("\ufeff# Tytuł\r\n\r\nTekst\r\n")
        self.assertEqual(doc.raw, "# Tytuł\n\nTekst\n")
        self.assertEqual(doc.headings(), [odslopuj.Item("Tytuł", 1)])

    def test_language(self) -> None:
        self.assertEqual(
            odslopuj.detect_language("Zamówienia trafiają do kolejki, która działa przez całą dobę."), "pl"
        )
        self.assertEqual(odslopuj.detect_language("Kolejka nie dziala, bo nie ma jej w konfiguracji dla testow."), "pl")
        self.assertEqual(odslopuj.detect_language("Orders go to the queue that runs all day for the warehouse."), "en")


class FindingSignals(unittest.TestCase):
    CLEAN: ClassVar[dict[str, str]] = {
        "pl": """
            # ADR 7 — RabbitMQ przekazuje zamówienia do magazynu

            Status: przyjęty

            Sklep wysyła do magazynu ok. 40 zamówień na minutę. RabbitMQ już u nas działa i obsługuje maile.
            Kafki nikt w zespole nie prowadził, a jej utrzymanie spadłoby na trzy osoby.

            - Awaria brokera zatrzyma jednocześnie maile i zamówienia.
            - Z brokera nie odtworzymy historii zamówień.
            """,
        "en": """
            # ADR 7 — RabbitMQ carries orders to the warehouse

            Status: accepted

            The shop sends about 40 orders per minute to the warehouse. RabbitMQ already runs here for email.
            Nobody on the team has operated Kafka, and three people would have to keep it alive.

            - A broker outage stops email and orders at the same time.
            - We can't replay past orders from the broker.
            """,
    }

    def test_clean_documents_are_silent(self) -> None:
        for language, text in self.CLEAN.items():
            with self.subTest(language):
                self.assertEqual(signals(text, language), {})

    def test_each_rate_fires_in_both_languages(self) -> None:
        samples = {
            "bold": ("**Zysk:** a. **Koszt:** b. **Ryzyko:** c.", "**Gain:** a. **Cost:** b. **Risk:** c."),
            "fragment": (
                "- Brak kosztu licencji\n- Brak migracji\n- **Wydajność:** Brak danych",
                "- No license cost\n- No migration\n- **Speed:** No data",
            ),
            "arrow": ("kod → test → wdrożenie -> alarm", "code → test → deploy -> alert"),
            "dash": (
                "Kolejka — trwała — czeka na magazyn — zawsze.",
                "The queue — durable — waits for the warehouse—even at night.",
            ),
            "contrast": (
                "Liczymy wiersze, a nie pliki. Czytamy różnicę, nie całe repo. To nie test, ale próba.",
                "It counts rows, not files. It reads the diff instead of the repo. It's a trial rather than a test.",
            ),
            "chain": (
                "Test trwa krócej, więc CI nie czeka, dzięki czemu wydanie wychodzi, co pozwala spać.",
                "The test is faster, so CI is idle, which means we ship, making it cheap.",
            ),
            "emphasis": (
                "Wyłącznie hub, świadoma decyzja, twardy limit, realny koszt.",
                "Every push, exactly one owner, never twice, always logged.",
            ),
        }
        self.assertEqual(set(samples), set(odslopuj.RATES))
        for name, texts in samples.items():
            for language, text in zip(("pl", "en"), texts):
                with self.subTest(name, language=language):
                    self.assertIn(name, signals(text, language))

    def test_code_is_never_a_signal(self) -> None:
        self.assertEqual(signals("```\na → b → c -> d\n```\nUżyj `a -> b`, `b -> c` i `c -> d`.", "pl"), {})

    def test_dash_that_only_separates_a_label_is_layout(self) -> None:
        text = (
            "# A — b\n\n- [Runbook](r.md) — uruchamianie\n- **Port** — 8080\n- `run` — start\n- [ADR](a.md) — decyzje\n"
        )
        self.assertNotIn("dash", signals(text, "pl"))

    def test_status_marks_are_not_a_signal(self) -> None:
        self.assertEqual(
            signals("| Decyzja | Status |\n|---|---|\n| Kolejka | 🟢 |\n| Baza | 🟡 |\n| API | 🟢 |", "pl"), {}
        )

    def test_lists(self) -> None:
        text = "# Plan\n\n" + "\n".join(f"- Serwis {name} dostaje własną kolejkę" for name in "abcdefghij")
        self.assertEqual(signals(text, "pl")["lists"].value, 91)

    def test_long_sentences(self) -> None:
        sentence = "The worker reads " + "one more record and " * 9 + "stops there."
        self.assertEqual(signals("\n\n".join([sentence] * 3), "en")["long"].lines, [1, 3, 5])

    def test_long_table_rows_are_not_sentences(self) -> None:
        row = "| " + "one more word " * 15 + "| and " + "one more word " * 5 + "|\n"
        self.assertNotIn("long", signals("| a | b |\n|---|---|\n" + row * 4, "en"))

    def test_repeated_figure(self) -> None:
        text = "# A\n\n40 zamówień\n\n# B\n\nprzy 40 zamówieniach\n\n# C\n\ntylko 40 zamówień\n\n# D\n\nport 8080\n"
        repeated = signals(text, "pl")["repeat"]
        self.assertEqual((repeated.text, repeated.lines), ("40", [3, 7, 11]))

    def test_years_identifiers_and_numbering_do_not_count_as_repeated(self) -> None:
        text = "".join(
            f"## {n}. Część\n\nADR-0012 z 2026 roku, uint16, wersja v18, 100 sztuk\n\n" for n in range(11, 15)
        )
        self.assertNotIn("repeat", signals(text, "pl"))

    def test_residue(self) -> None:
        samples = {
            "placeholder": ("Autor: [do uzupełnienia], kopia w <ZESPÓŁ>, klucz <ID>.", "Owner: [your team]"),
            "chat": ("Oczywiście! Oto dokument.", "I hope this helps with the rollout."),
        }
        self.assertEqual(set(samples), set(odslopuj.RESIDUE))
        for name, texts in samples.items():
            for language, text in zip(("pl", "en"), texts):
                with self.subTest(name, language=language):
                    self.assertIn(name, signals(text, language))
        self.assertIn("placeholder", signals("Właściciel: <ZESPÓŁ>, ścieżka: <ŚCIEŻKA>, klucz: <ID>.", "pl"))

    def test_ordinary_phrases_are_not_residue(self) -> None:
        text = "Of course, the cache can be cold. See the [name](n.md) field, [add a user][1] or write YYYY-MM-DD."
        self.assertEqual(signals(text, "en"), {})

    def test_artifacts_in_prose(self) -> None:
        samples = {
            "oaicite": ("citation", "oaicite"),
            "[oaicite:1]": ("citation", "oaicite:1"),
            "contentReference": ("citation", "contentReference"),
            "`Header`oaicite:2": ("citation", "oaicite:2"),
            "<thinking>": ("thinking", "<thinking>"),
            "</thinking>": ("thinking", "</thinking>"),
            "<antThinking>": ("thinking", "<antThinking>"),
            "</antThinking>": ("thinking", "</antThinking>"),
        }
        for sample, (name, excerpt) in samples.items():
            with self.subTest(sample=sample):
                found = signals(f"Export the report.\n\n{sample}\n", "en")
                self.assertEqual(set(found), {name})
                self.assertEqual((found[name].kind, found[name].text, found[name].lines), ("artifact", excerpt, [3]))

    def test_chatgpt_tracking_in_links(self) -> None:
        samples = (
            ("[Report](https://example.com/report?utm_source=chatgpt.com)", 2, "utm_source=chatgpt.com"),
            ("[Report](\nhttps://example.com/report?utm_source=chatgpt.com\n)", 3, "utm_source=chatgpt.com"),
            ("https://example.com/report?year=2025&UTM_Source=ChatGPT.Com&format=csv.", 2, "UTM_Source=ChatGPT.Com"),
            ("[report]: https://example.com/report?utm_source=chatgpt.com#totals", 2, "utm_source=chatgpt.com"),
            ('<a href="report?year=2025&amp;utm_source=chatgpt.com">Report</a>', 2, "utm_source=chatgpt.com"),
        )
        for sample, line, excerpt in samples:
            with self.subTest(sample=sample):
                found = signals(f"Read the report.\n{sample}\n", "en")
                self.assertEqual(set(found), {"tracking"})
                self.assertEqual((found["tracking"].text, found["tracking"].lines), (excerpt, [line]))

    def test_other_urls_and_identifiers_are_silent(self) -> None:
        samples = (
            "https://example.com/?utm_source=chatgpt.company.com",
            "https://example.com/?my_utm_source=chatgpt.com",
            "https://example.com/#?utm_source=chatgpt.com",
            "https://example.com/?next=?utm_source=chatgpt.com",
            "https://example.com/utm_source=chatgpt.com",
            "[it](https://hl7.org/fhir/elementdefinition-definitions.html#ElementDefinition.contentReference)",
            "https://example.com/oaicite",
            "The contentReferenceId and oaicite_parser fields.",
        )
        for sample in samples:
            with self.subTest(sample=sample):
                self.assertEqual(signals(sample, "en"), {})

    def test_full_citation_fragment_in_link_target_is_reported(self) -> None:
        fragment = ":contentReference[oaicite:0]{index=0}"
        found = signals(f"Read the [report](https://example.com/#{fragment}).", "en")
        self.assertEqual(found["citation"].text, fragment)

    def test_invisible_artifacts(self) -> None:
        for char in "\u200b\u200c\u200d\u2060\ufeff\ue200\ue201\ue202":
            code_point = f"U+{ord(char):04X}"
            with self.subTest(code_point=code_point):
                found = signals(f"Export the report.\n\nThe to{char}tal is ready.", "en")
                self.assertEqual(set(found), {"invisible"})
                self.assertEqual((found["invisible"].text, found["invisible"].lines), (code_point, [3]))
                self.assertEqual(
                    found["invisible"].what,
                    "private-use citation marker" if code_point.startswith("U+E") else "unexpected invisible character",
                )

    def test_leading_bom_and_emoji_joiners_are_silent(self) -> None:
        text = "\ufeffTeam icons include 👨‍💻, 🧑‍🔧, 👩‍❤️‍👨, 🏴‍☠️, 👩🏽‍🚒, 🐈‍⬛, 🐦‍⬛, 🙂‍↔️ and 🙂‍↕️."
        self.assertEqual(signals(text, "en"), {})

    def test_joiners_in_persian_and_hindi_are_silent(self) -> None:
        self.assertEqual(signals("The examples include می\u200cخواهد and क्\u200dष.", "en"), {})
        for sample in ("a\u200cb", "a\u200db", "१\u200dक", "ی\u200c,"):
            with self.subTest(sample=sample):
                self.assertIn("invisible", signals(sample, "en"))

    def test_only_unescaped_thinking_tags_are_reported(self) -> None:
        tag = "<thinking>"
        for count in range(4):
            with self.subTest(count=count):
                found = signals("\\" * count + tag, "en")
                self.assertEqual(set(found), set() if count % 2 else {"thinking"})

    def test_html_code_stays_in_prose_and_only_masks_artifact_checks(self) -> None:
        text = "<code>oaicite</code>"
        self.assertEqual(document(text).prose, "      oaicite       ")
        self.assertEqual(signals(text, "en"), {})

    def test_front_matter_is_silent(self) -> None:
        text = "---\ntitle: a\u200bb\nlink: https://example.com/?utm_source=chatgpt.com\n---\n\nExport the report."
        self.assertEqual(signals(text, "en"), {})

    def test_artifact_examples_in_code_and_comments_are_silent(self) -> None:
        example = (
            ":contentReference[oaicite:0]{index=0} <thinking></antThinking> "
            "https://example.com/?utm_source=chatgpt.com \u200b\u200c\u200d\u2060\ufeff\ue200\ue201\ue202"
        )
        for sample in (
            f"Example: `{example}`.",
            "The query is `?utm_source=chatgpt.com`.",
            f"```text\n{example}\n```",
            f"Example:\n\n    {example}",
            f"<!--\n{example}\n-->",
            f'<code class="example">{example}</code>',
        ):
            with self.subTest(sample=sample):
                self.assertEqual(signals(sample, "en"), {})


class ComparingDocuments(unittest.TestCase):
    BEFORE = """
        ---
        id: 7
        ---
        # ADR 7: Kolejka zamówień

        - **Status:** 🟢 Przyjęty
        - **Data:** 2026-12-01

        ## Kontekst

        Sklep wysyła 40 zamówień na minutę do Kafki. Klient MUST ponowić wysyłkę 3 razy.
        Zob. [umowę](https://example.com/umowa) i `orders.v1`.

        ```sh
        rabbitmqctl list_queues
        ```
        """

    def edit(self, old: str, new: str) -> list[tuple[str, str, str]]:
        self.assertIn(old, self.BEFORE)
        return differences(self.BEFORE, self.BEFORE.replace(old, new))

    def test_same_document_has_no_differences(self) -> None:
        self.assertEqual(differences(self.BEFORE, self.BEFORE), [])

    def test_each_sample_document_equals_itself(self) -> None:
        samples = [path.read_text(encoding="utf-8") for path in (ROOT / "evals" / "cases").glob("*/workspace/**/*.md")]
        for text in [*samples, "Pasmo 2.4-GHz i moduł ESP-IDF, GOV.UK's API z 03T12."]:
            with self.subTest(text[:40]):
                self.assertEqual(differences(text, text), [])

    def test_lost_and_added_facts(self) -> None:
        cases = {
            ("40 zamówień", "wiele zamówień"): ("lost", "figure", "40"),
            ("na minutę", "na minutę przez 24 godziny"): ("added", "figure", "24"),
            ("`orders.v1`", "kolejkę"): ("lost", "code", "orders.v1"),
            ("example.com/umowa", "example.com/inna"): ("lost", "link", "https://example.com/umowa"),
            ("Przyjęty", "Odrzucony"): ("lost", "metadata", "Status: 🟢 Przyjęty"),
            ("list_queues", "list_exchanges"): ("lost", "code block", "```sh\nrabbitmqctl list_queues\n```"),
            ("id: 7", "id: 8"): ("lost", "front matter", "front matter changed"),
        }
        for (old, new), expected in cases.items():
            with self.subTest(new):
                self.assertIn(expected, self.edit(old, new))

    def test_metadata_formats(self) -> None:
        samples = (
            "# A\n\n## Status\n\n{}\n",
            "# A\n\n## 1. Status\n\n{}\n",
            "*Status*: {}\n",
            "- **Status:** {}\n",
            "| Status | {} |\n",
            "Deciders: {}\n",
            "Właściciel: {}\n",
            "**Supersedes:** {}\n",
        )
        for sample in samples:
            with self.subTest(sample):
                found = differences(sample.format("proposed"), sample.format("accepted"))
                self.assertIn(("lost", "metadata"), {(level, kind) for level, kind, _ in found})

    def test_data_is_a_date_only_with_a_number(self) -> None:
        self.assertEqual(differences("**Data:** the rows we keep.\n", "**Data:** rows that stay.\n"), [])

    def test_units_signs_and_currencies(self) -> None:
        changed = {
            ("limit 30 minutes", "limit 30 seconds"): "30 min",
            ("limit 30 ms", "limit 30 s"): "30 ms",
            ("limit 5s", "limit 5m"): "5 s",
            ("limit 512 MiB", "limit 512 MB"): "512 MiB",
            ("temperatura -18 stopni", "temperatura 18 stopni"): "-18",
            ("koszt $40", "koszt €40"): "40 USD",
            ("koszt 40 zł", "koszt 40 EUR"): "40 PLN",
        }
        for (before, after), lost in changed.items():
            with self.subTest(after):
                self.assertIn(("lost", "figure", lost), differences(before, after))
        for before, after in (
            ("czeka 30 s", "czeka 30 sekund"),
            ("waits 1 hour", "waits 1 h"),
            ("timeout 5m", "timeout 5 minutes"),
            ("koszt $40", "koszt 40 USD"),
            ("spadek o 40 %", "spadek o 40%"),
            ("jest 12 000 wierszy", "jest 12000 wierszy"),
            # Unit moved to a table header or shared range still shares sentence context ("limit").
            ("limit 30 minut", "limit 30"),
        ):
            with self.subTest(after):
                self.assertEqual(differences(before, after), [])
        # Moving a unit from table cells to the column header leaves no lost or added facts.
        moved_unit = differences("| Krok | 0–5 min |\n", "| Minuty | Krok |\n|---|---|\n| 0–5 | Krok |\n")
        self.assertEqual([item for item in moved_unit if item[0] != "look"], [])

    def test_unrelated_unitless_number_and_stopwords_do_not_hide_changes(self) -> None:
        before = "Date: 2026-11-30\n\nKeep audit logs for 30 days.\n"
        after = "Date: 2026-11-30\n\nKeep audit logs for 30 hours.\n"
        self.assertIn(("lost", "figure", "30 days"), differences(before, after))
        added = differences(
            "The client retries the request 3 times.\n",
            "The client retries the request 3 times. Delete the archive after 3 years.\n",
        )
        self.assertIn(("added", "figure", "3 years"), added)

    def test_backticked_metadata_conditions_and_headings_compare_real_text(self) -> None:
        status_diff = differences(
            "Status: `proposed`\n\nThis cost is accepted by the team.\n",
            "Status: `accepted`\n\nThis cost is proposed by the team.\n",
        )
        self.assertIn(("lost", "metadata", "Status: proposed"), status_diff)
        cond_diff = differences(
            "Do not promote unless `pg_is_in_recovery()` is false.\nSkip cleanup unless `DRY_RUN` is zero.\n",
            "Skip cleanup unless `DRY_RUN` is zero.\n",
        )
        self.assertIn(("look", "condition", "unless `pg_is_in_recovery()` is false is gone"), cond_diff)
        heading_diff = differences("## Rules (`AGENTS.md`)\n", "## Rules (`CLAUDE.md`)\n")
        self.assertIn(("look", "heading", "Rules (`AGENTS.md`) is gone"), heading_diff)
        self.assertEqual(
            [
                kind
                for _, kind, _ in differences("## See the [guide](a.md)\n", "## See the guide\n")
                if kind == "heading"
            ],
            [],
        )
        comment_removed = differences("Status: accepted <!-- proposed, accepted -->\n", "Status: accepted\n")
        self.assertEqual([item for item in comment_removed if item[0] != "look"], [])
        commented_status = differences(
            "## Status\n\n<!-- proposed | accepted -->\n\nAccepted\n",
            "## Status\n\n<!-- proposed | accepted -->\n\nProposed\n",
        )
        self.assertIn(("lost", "metadata", "Status: Accepted"), commented_status)

    def test_short_code_spans_use_token_boundaries_and_numeric_code_spans_match_prose(self) -> None:
        before = "Check `f`, `id` and `-p`. Use `--process-max` for valid backups. Storage answers 503.\n"
        after = "Use `--process-max` for valid backups. Storage answers `503`.\n"
        found = differences(before, after)
        for lost in ("f", "id", "-p"):
            self.assertIn(("lost", "code", lost), found)
        self.assertNotIn(("lost", "figure", "503"), found)

    def test_table_data_column_and_table_header_metadata(self) -> None:
        before = "## 1. Setup\n\n## 2. Limits\n\n| Workers | Queue |\n|---|---|\n| 2 | orders |\n"
        after = "## 1. Setup\n\n## 2. Limits\n\n| Workers | Queue |\n|---|---|\n| 1 | orders |\n"
        found = differences(before, after)
        self.assertIn(("lost", "figure", "2"), found)
        self.assertIn(("added", "figure", "1"), found)
        dissolved = differences("| Status | Meaning |\n|---|---|\n| 200 | OK |\n", "HTTP 200 means OK.\n")
        self.assertNotIn("metadata", [kind for _, kind, _ in dissolved])

    def test_indentation_of_code_is_a_fact(self) -> None:
        found = differences("```yaml\na:\n  b: 1\n  c: 2\n```\n", "```yaml\na:\n  b: 1\nc: 2\n```\n")
        self.assertEqual({level for level, _, _ in found}, {"lost", "added"})
        moved = differences("```sh\nls\n```\n", "- krok\n\n  ```sh\n  ls\n  ```\n")
        self.assertEqual([level for level, _, _ in moved if level != "look"], [])

    def test_names_and_answers_in_table_cells(self) -> None:
        found = differences("| Rotacja kluczy | Marek |\n", "| Rotacja kluczy | Piotr |\n")
        self.assertEqual({text for _, _, text in found}, {"Marek is gone", "Piotr is new"})

    def test_lost_comment_needs_a_look(self) -> None:
        found = differences("<!-- BEGIN_TF_DOCS -->\nOpis.\n", "Opis.\n")
        self.assertEqual([(level, kind) for level, kind, _ in found], [("look", "comment")])

    def test_each_number_counts_wherever_it_stands(self) -> None:
        places = """
            - 40 na minutę
            - czekamy najwyżej
              41 razy
            > 42 zgłoszenia

            43 klientów i **44** firmy, (45), „46”, 47% i 48.

            | 49 | tekst 50 |
            |---|---|
            | 51 | 52 dni |

            1. 53 próby
            * **54 MB** pamięci

            ## Limit 55 zapytań
            """
        for number in range(40, 56):
            with self.subTest(number):
                changed = textwrap.dedent(places).replace(str(number), "7391")
                self.assertIn(("lost", "figure"), {(level, kind) for level, kind, _ in differences(places, changed)})

    def test_each_number_in_the_sample_documents_counts(self) -> None:
        numbered = re.compile(r"^\s*(?:\|\s*\d+[.)]|(?:#+\s*)?(?:\d+(?:\.\d+)*[.)]?|\w+ \d+:))\s")
        for path in sorted((ROOT / "evals" / "cases").glob("*/workspace/**/*.md")):
            original = odslopuj.Document(path.read_text(encoding="utf-8"))
            counts = odslopuj.Counter(figure.text for figure in odslopuj._figures(original))
            for match in re.finditer(r"(?<![\w.,:/#`{<-])\d+%?(?![\w.:,/-]*\w)", original.prose):
                start = original.prose.rfind("\n", 0, match.start()) + 1
                if numbered.match(original.prose[start : match.end() + 2]):
                    continue
                number = match.group(0)
                self.assertGreater(
                    counts[number],
                    0,
                    f"{path.name}:{original.line_of(match.start())}: {number} missing from _figures",
                )
                changed = odslopuj.Document(original.raw[: match.start()] + "7391" + original.raw[match.end() :])
                diffs = odslopuj.compare_documents(original, changed)
                if counts[number] == 1:
                    ok = any((d.level == "lost" and d.kind == "figure") or d.kind == "reference" for d in diffs)
                else:
                    ok = any(d.level == "added" and d.kind == "figure" and d.text.startswith("7391") for d in diffs)
                if not ok:
                    self.fail(f"{path.name}:{original.line_of(match.start())}: {number} changed unnoticed")

    def test_known_number_with_unknown_neighbours_needs_a_look(self) -> None:
        # Adding a unitless known number in new context asks for a look; adding a new unit is an added fact.
        self.assertEqual(
            self.edit("do Kafki.", "do Kafki. Wdrożenie obejmuje 3 serwery."),
            [("look", "figure", "3 serwery is new")],
        )
        self.assertEqual(
            self.edit("do Kafki.", "do Kafki. Wdrożenie potrwa 3 tygodnie."),
            [("added", "figure", "3 weeks")],
        )

    def test_abbreviations_do_not_cut_the_context_of_a_number(self) -> None:
        before = "W szczycie ok. 40 zamówień na minutę.\n\nPrzy 40 zam./min wystarczy jeden broker.\n"
        self.assertEqual(differences(before, "Jeden broker wystarczy, bo w szczycie jest ok. 40 na minutę.\n"), [])

    def test_repeating_a_fact_less_often_is_fine(self) -> None:
        self.assertEqual(
            differences("Limit to 40 na minutę. Przy 40 na minutę wystarczy.", "Limit to 40 na minutę."), []
        )

    def test_labels_are_names_and_not_numbers(self) -> None:
        self.assertEqual(differences("Zadanie T4 trwa 4 dni.", "Zadanie trwa 4 dni."), [("look", "name", "T4 is gone")])
        found = differences("Pole ma typ uint16.", "Pole ma typ uint32.")
        self.assertEqual({text for _, _, text in found}, {"uint16 is gone", "uint32 is new"})
        found = differences("Działa od v2.4.", "Działa od v2.5.")
        self.assertEqual(found, [("lost", "figure", "2.4"), ("added", "figure", "2.5")])

    def test_inflected_name_is_the_same_name(self) -> None:
        self.assertEqual(self.edit("do Kafki", "przez Kafkę"), [])

    def test_new_and_missing_names_need_a_look(self) -> None:
        self.assertEqual(
            self.edit("do Kafki", "do Redisa"), [("look", "name", "Kafki is gone"), ("look", "name", "Redisa is new")]
        )

    def test_marks_requirement_words_headings_and_quotations_need_a_look(self) -> None:
        cases = {
            ("🟢", "🟡"): ("look", "status mark", "🟢 1 → 0"),
            ("MUST", "SHOULD"): ("look", "requirement word", "MUST 1 → 0"),
            ("## Kontekst", "## Tło"): ("look", "heading", "Kontekst is gone"),
        }
        for (old, new), expected in cases.items():
            with self.subTest(new):
                self.assertIn(expected, self.edit(old, new))
        found = differences("Klient napisał: „paczka nie doszła na czas”.", "Klient napisał, że paczka się spóźniła.")
        self.assertEqual([kind for _, kind, _ in found], ["quotation"])

    def test_status_column_of_a_schema_is_not_the_status_of_the_document(self) -> None:
        row = "| status | text | pending or sent |\n"
        self.assertEqual([kind for _, kind, _ in differences(row, "")], [])
        self.assertIn("metadata", [kind for _, kind, _ in differences("| Status | accepted |\n", "")])

    def test_lost_condition_needs_a_look(self) -> None:
        cases = {
            "Usunięcia nie da się cofnąć nawet na prośbę klienta.": (
                "Dane usuwamy, także na prośbę klienta.",
                ["nawet na prośbę klienta is gone"],
            ),
            "Don't restart it unless the replica is down.": (
                "Don't restart it.",
                ["unless the replica is down is gone"],
            ),
            "It can't be undone, even on request.": ("Nobody can undo it, even on a client's request.", []),
            "Until now it was dropped, even though it was valid.": ("It was dropped. It was valid.", []),
        }
        for before, (after, expected) in cases.items():
            with self.subTest(before):
                found = differences(before, after)
                self.assertEqual([text for _, kind, text in found if kind == "condition"], expected)

    def test_estimate_that_becomes_exact_needs_a_look(self) -> None:
        rough, exact = "Storage costs about 35 EUR.", "Storage costs 35 EUR."
        self.assertEqual(differences(rough, exact), [("look", "figure", "35 EUR is now exact")])
        self.assertEqual(differences(exact, rough), [("look", "figure", "35 EUR is now approximate")])
        self.assertEqual(differences("Trwa ok. 40 s.", "Zajmuje to trwale około 40 s."), [])

    def test_numbers_of_sections_are_not_facts(self) -> None:
        before = "## 4. Propozycja\n\n### 4.1 Algorytm\n\nLimit to 100.\n\n### 4.2 Redis\n\nWygasa po 120 s.\n"
        after = "## Propozycja\n\n### Algorytm\n\nLimit to 100.\n\n### Redis\n\nWygasa po 120 s.\n"
        self.assertEqual([level for level, _, _ in differences(before, after) if level != "look"], [])

    def test_references_inside_the_document_need_a_look(self) -> None:
        found = differences("Zob. sekcja 6 i [kontakty](#kontakty).\n", "Zob. sekcja 5 i [kontakty](#kto-pomoze).\n")
        self.assertEqual({(level, kind) for level, kind, _ in found}, {("look", "reference")})
        self.assertEqual(len(found), 4)
        for text in ("Zob. sekcje 1.2, 4 i 7.", "See sections 1.2, 4 and 7.", "Zob. pkt 1.2, 4–7.", "Tak (zob. 4.7)."):
            with self.subTest(text):
                found = differences("Tak.", text)
                self.assertEqual({(level, kind) for level, kind, _ in found}, {("look", "reference")})
        self.assertIn(("lost", "figure", "40"), differences("We see 40 errors a day.", "We see errors each day."))

    def test_numbering_is_not_a_fact(self) -> None:
        self.assertEqual(
            differences("1. Zatrzymaj\n2. Włącz\n\n### Opcja 5\n", "Zatrzymaj, włącz\n\n### Opcja\n"),
            [("look", "heading", "Opcja 5 is gone")],
        )

    def test_number_of_a_table_row_can_get_its_own_column(self) -> None:
        together, apart, without = "| 1. Kopia | 5 min |\n", "| 1 | Kopia | 5 min |\n", "| Kopia | 5 min |\n"
        for before, after in ((together, apart), (apart, together), (together, without)):
            with self.subTest(after):
                self.assertEqual(differences(before, after), [])


class CommandLine(unittest.TestCase):
    def run_command(self, *args: str) -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = odslopuj.main(list(args))
        return code, out.getvalue(), err.getvalue()

    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)

    def file(self, name: str, text: str) -> str:
        path = self.folder / name
        path.write_text(text, encoding="utf-8")
        return str(path)

    def test_check(self) -> None:
        clean = self.file("clean.md", "Zamówienia trafiają do kolejki, a magazyn je odbiera.\n")
        sloppy = self.file("sloppy.md", "Autor: [do uzupełnienia]\n")
        self.assertEqual(self.run_command("check", clean)[0], 0)
        code, out, _ = self.run_command("check", clean, sloppy)
        self.assertEqual(code, 1)
        self.assertIn('not filled in: "[do uzupełnienia]" (line 1)', out)

    def test_compare_explains_a_lost_condition(self) -> None:
        before = self.file("before.md", "Usunięcia nie da się cofnąć nawet na prośbę klienta.\n")
        after = self.file("after.md", "Dane usuwamy, także na prośbę klienta.\n")
        code, out, _ = self.run_command("compare", before, after)
        self.assertEqual(code, 0)
        self.assertIn("LOOK  condition        nawet na prośbę klienta is gone (line 1)", out)
        self.assertIn('"not even on request" doesn\'t mean "also on request"', out)

    def test_check_json(self) -> None:
        sloppy = self.file("sloppy.md", "Owner: [your team]\n")
        code, out, _ = self.run_command("check", "--json", "--lang", "en", sloppy)
        report = json.loads(out)
        self.assertEqual(code, 1)
        self.assertEqual((report[0]["language"], report[0]["signals"][0]["name"]), ("en", "placeholder"))

    def test_check_reports_artifacts_without_editing(self) -> None:
        citation = ":contentReference[oaicite:0]{index=0}"
        contents = (
            f"Export the headers. {citation}\n"
            "<thinking>\n"
            "[Report](https://example.com/report?utm_source=chatgpt.com)\n"
            "The to\u200btal is ready.\n"
        )
        path = self.file("report.md", contents)
        expected = [
            ("citation", "AI citation fragment", citation, 1),
            ("thinking", "stray thinking tag", "<thinking>", 2),
            ("tracking", "ChatGPT tracking parameter", "utm_source=chatgpt.com", 3),
            ("invisible", "unexpected invisible character", "U+200B", 4),
        ]
        code, out, err = self.run_command("check", path)
        self.assertEqual((code, err), (1, ""))
        for _, reason, excerpt, line in expected:
            self.assertIn(f'{reason}: "{excerpt}" (line {line})', out)
        code, out, err = self.run_command("check", "--json", path)
        self.assertEqual((code, err), (1, ""))
        found = json.loads(out)[0]["signals"]
        self.assertEqual(
            [(item["name"], item["what"], item["text"], item["lines"]) for item in found],
            [(name, reason, excerpt, [line]) for name, reason, excerpt, line in expected],
        )
        self.assertEqual(Path(path).read_bytes(), contents.encode("utf-8"))

    def test_compare(self) -> None:
        before = self.file("before.md", "Limit to 40 na minutę.\n")
        after = self.file("after.md", "Limit to 50 na minutę.\n")
        self.assertEqual(self.run_command("compare", before, before)[0], 0)
        code, out, _ = self.run_command("compare", before, after)
        self.assertEqual(code, 1)
        self.assertRegex(out, r"LOST\s+figure\s+40 \(original, line 1\)")
        self.assertRegex(out, r"ADDED\s+figure\s+50 \(edited, line 1\)")
        report = json.loads(self.run_command("compare", "--json", before, after)[1])
        self.assertFalse(report["facts_kept"])

    def test_only_a_look_is_not_an_error(self) -> None:
        before = self.file("before.md", "# Tło\n\nLimit to 40.\n")
        after = self.file("after.md", "# Kontekst\n\nLimit to 40.\n")
        code, out, _ = self.run_command("compare", before, after)
        self.assertEqual(code, 0)
        self.assertIn("LOOK", out)
        self.assertIn("all there", out)

    def test_standard_input(self) -> None:
        after = self.file("after.md", "Limit to 50.\n")
        script = ROOT / "skills" / "odslopuj" / "scripts" / "odslopuj.py"
        process = subprocess.run(
            [sys.executable, str(script), "compare", "-", after],
            input="Limit to 40 → stop.\n".encode(),
            capture_output=True,
            env={**os.environ, "PYTHONIOENCODING": "cp1252"},
            check=False,
        )
        self.assertEqual(process.returncode, 1, process.stderr.decode())
        self.assertIn("40 (original, line 1)", process.stdout.decode("utf-8"))

    def test_missing_file(self) -> None:
        code, _, err = self.run_command("check", str(self.folder / "none.md"))
        self.assertEqual(code, 2)
        self.assertIn("cannot read", err)

    def test_duplicate_stdin_is_rejected(self) -> None:
        for argv in (("check", "-", "-"), ("compare", "-", "-")):
            with self.subTest(argv):
                code, _, err = self.run_command(*argv)
                self.assertEqual(code, 2)
                self.assertIn("only be read once", err)


class HostileInput(unittest.TestCase):
    """A document can come from anywhere, so no input may stall the script."""

    def test_repeated_marks_are_fast(self) -> None:
        for piece in ("**a ", "__a ", "]](x)", "[", "[a](", "<!-- ", "<pre>", "` ", "`` ` ", "~~~\n", "<a ", "(", "| ", "- ", "1. ",
                      "#", " ", "\n", "„a ", ", nie a", "http://", "**[", "to nie ", "1 000 ", "A"):  # fmt: skip
            text = piece * (40_000 // len(piece))
            with self.subTest(piece):
                started = time.perf_counter()
                document = odslopuj.Document(text)
                for language in ("pl", "en"):
                    odslopuj.find_signals(document, language)
                odslopuj.compare_documents(document, odslopuj.Document(text[: len(text) // 2]))
                self.assertLess(time.perf_counter() - started, 5)

    def test_long_paragraph_with_code_spans_is_linear(self) -> None:
        text = "Run `cmd` now.\n" * 4000
        started = time.perf_counter()
        doc = odslopuj.Document(text)
        self.assertEqual(len(doc.code_spans), 4000)
        self.assertLess(time.perf_counter() - started, 2)


if __name__ == "__main__":
    unittest.main()
