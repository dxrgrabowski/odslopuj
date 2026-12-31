#!/usr/bin/env python3
"""Find slop signals in a Markdown document and check that an edit kept its facts.

    odslopuj.py check FILE...            where to look: signals with line numbers
    odslopuj.py compare ORIGINAL EDITED  what an edit lost or added

Reads files and prints a report. Never changes a file, never uses the network.
Needs Python 3.9 or later and nothing else.

Exit codes: 0 = nothing to report, 1 = something to look at, 2 = could not run.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from bisect import bisect_right
from collections import Counter
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

# --------------------------------------------------------------------------
# Reading Markdown: separate the prose from everything an editor must not touch
# --------------------------------------------------------------------------

UPPER = "A-ZĄĆĘŁŃÓŚŹŻ"
LOWER = "a-ząćęłńóśźż"
YAML_KEY = re.compile(r"^[A-Za-z0-9_.-]+[ \t]*:")
YAML_LINE = re.compile(r"^(?:[A-Za-z0-9_.-]+[ \t]*:|[ \t]+\S|-[ \t]+\S|#$|#[ \t])")
FENCE_OPEN = re.compile(
    r"^(?P<quote>(?:[ \t]*>)*)(?P<lead>[ \t]*(?:(?:[-*+]|\d+[.)])[ \t]+)?)(?P<fence>`{3,}(?=[^`]*$)|~{3,})"
)
FENCE_CLOSE = re.compile(r"^(?P<quote>(?:[ \t]*>)*)(?P<indent>[ \t]*)(?P<fence>`{3,}|~{3,})[ \t]*$")
THEMATIC_BREAK = re.compile(
    r"^[ \t>]*[ ]{0,3}(?:-[ \t]*){3,}$|^[ \t>]*[ ]{0,3}(?:\*[ \t]*){3,}$|^[ \t>]*[ ]{0,3}(?:_[ \t]*){3,}$"
)
BLOCK_PREFIX = re.compile(r"(?P<quote>(?:[ \t]*>)*)(?P<indent>[ \t]*)")
LIST_MARKER = re.compile(r"(?:[-*+]|(?P<ordered>\d+[.)]))[ \t]+(?=\S)")
ATX_HEADING = re.compile(r"#{1,6}(?:[ \t]|$)")
HTML_BLANK_END_BLOCK = re.compile(
    r"</?(?:address|article|aside|base|basefont|blockquote|body|caption|center|col|colgroup|dd|details|dialog|dir|div"
    r"|dl|dt|fieldset|figcaption|figure|footer|form|frame|frameset|h[1-6]|head|header|hr|html|iframe|legend|li|link"
    r"|main|menu|menuitem|nav|noframes|ol|optgroup|option|p|param|search|section|summary|table|tbody|td|tfoot|th"
    r"|thead|title|tr|track|ul)(?=\s|/?>|$)",
    re.IGNORECASE,
)
HTML_BLOCK = re.compile(
    rf"<(?:[?]|![A-Z]|!--|!\[CDATA\[|(?:pre|script|style|textarea)(?=[\s>]|$))|{HTML_BLANK_END_BLOCK.pattern}",
    re.IGNORECASE,
)
TABLE_SEPARATOR = re.compile(r"^[ \t>]*\|?[ \t]*:?-+:?[ \t]*(?:\|[ \t]*:?-+:?[ \t]*)+\|?[ \t]*$")
INLINE_TOKEN = re.compile(r"`+|<!--|<pre\b[^<>]*>", re.IGNORECASE)
PRE_OPEN = re.compile(r"<pre\b[^<>]*>", re.IGNORECASE)
PRE_CLOSE = re.compile(r"</pre>", re.IGNORECASE)
INLINE_LINK = re.compile(
    r"\]\(\s*(?P<target><[^>\n]*>|[^\s()]*(?:\([^\s()]*\)[^\s()]*)*)(?:\s+(?:\"[^\"]*\"|'[^']*'))?\s*\)"
)
LINK_DEFINITION = re.compile(r"^[ ]{0,3}\[(?!\^)[^\]\n]+\]:[ \t]*(?P<target>\S+).*$", re.MULTILINE)
HTML_TARGET = re.compile(r"\b(?:href|src)\s*=\s*[\"'](?P<target>[^\"']+)[\"']", re.IGNORECASE)
BARE_URL = re.compile(r"\bhttps?://[^\s<>\"'`|]+")
# Placeholders such as <BUCKET>, <ID> and <ZESPÓŁ> wait to be filled in, so they are not stripped as HTML tags.
HTML_SHORT_TAGS = r"BR|HR|LI|UL|OL|TR|TD|TH|H[1-6]|EM|DL|DT|DD|RP|RT"
PLACEHOLDER_TAG = rf"<(?!(?:{HTML_SHORT_TAGS})>)[{UPPER}][{UPPER}0-9_ /-]+>"
HTML_TAG = re.compile(rf"</?(?!(?!(?:{HTML_SHORT_TAGS})>)[{UPPER}][{UPPER}0-9_ /-]+>)[A-Za-z][^<>\n]*>")
HEADING = re.compile(r"^[ ]{0,3}(?P<marks>#{1,6})[ \t]+(?P<text>.*?)[ \t]*#*[ \t]*$", re.MULTILINE)
LIST_ITEM = re.compile(r"^[ \t>]*(?:[-*+]|\d+[.)])[ \t]+(?:\[[ xX]\][ \t]+)?(?P<text>\S.*)$", re.MULTILINE)
WORD = re.compile(r"\w+(?:[-'’]\w+)*")
LETTERS = re.compile(r"[^\W\d_]+")


@dataclass(frozen=True)
class Item:
    """A piece of a document and the line it starts on."""

    text: str
    line: int


@dataclass(frozen=True)
class _ListItem:
    quote_depth: int
    content_indent: int
    ordered: bool


@dataclass
class Document:
    """Markdown split into prose and protected parts.

    ``prose`` has the same length and the same line breaks as ``raw``. Code, link
    targets, comments and tags are blanked out, so an offset in ``prose`` is an
    offset in ``raw`` and a regular expression over ``prose`` sees only words.
    ``_body_with_markup`` keeps links and tags visible for artifact checks.
    Only Markdown is understood. Other formats pass as prose.
    """

    raw: str
    prose: str = ""
    front_matter: str = ""
    code_blocks: list[Item] = field(default_factory=list)
    code_spans: list[Item] = field(default_factory=list)
    links: list[Item] = field(default_factory=list)
    comments: list[Item] = field(default_factory=list)
    _line_starts: list[int] = field(default_factory=list)
    _code_span_bounds: list[tuple[int, int]] = field(default_factory=list)
    _link_starts: list[int] = field(default_factory=list, init=False)
    _body_with_markup: str = field(init=False, repr=False)

    def __post_init__(self) -> None:
        self.raw = self.raw.replace("\r\n", "\n").lstrip("\ufeff")
        self._line_starts = [0] + [m.end() for m in re.finditer("\n", self.raw)]
        self._chars = list(self.raw)
        body_start = self._mask_front_matter()
        self._scan_blocks_and_inline(body_start)
        self._body_with_markup = self._text()
        for start, end in self._code_span_bounds:
            self._blank(start, end, fill="x")  # still counts as one word in a sentence
        self._mask_links_and_html()
        self.prose = "".join(self._chars)
        del self._chars

    def line_of(self, offset: int) -> int:
        return bisect_right(self._line_starts, offset)

    @property
    def words(self) -> int:
        return len(WORD.findall(self.prose))

    def headings(self) -> list[Item]:
        return [
            Item(_squeeze(self.readable(m.start("text"), m.end("text"))), self.line_of(m.start()))
            for m in HEADING.finditer(self.prose)
        ]

    def readable(self, start: int, end: int) -> str:
        """Return ``prose[start:end]`` with inline code spans restored from ``raw`` (comments/link targets stay hidden)."""
        if not self._code_span_bounds:
            return self.prose[start:end]
        buf = list(self.prose[start:end])
        for a, b in self._code_span_bounds:
            if b <= start:
                continue
            if a >= end:
                break
            lo, hi = max(a, start), min(b, end)
            buf[lo - start : hi - start] = list(self.raw[lo:hi])
        return "".join(buf)

    def _blank(self, start: int, end: int, fill: str = " ") -> None:
        for i in range(start, end):
            if self._chars[i] != "\n":
                self._chars[i] = fill

    def _text(self) -> str:
        return "".join(self._chars)

    def _mask_front_matter(self) -> int:
        lines = self.raw.splitlines(keepends=True)
        if not lines or not re.fullmatch(r"---[ \t]*\n", lines[0]):
            return 0
        for idx in range(1, len(lines)):
            if re.fullmatch(r"(?:---|\.\.\.)[ \t]*\n?", lines[idx]):
                body = [line.rstrip("\n") for line in lines[1:idx]]
                non_blank = [line for line in body if line.strip()]
                if not non_blank or (YAML_KEY.match(non_blank[0]) and all(YAML_LINE.match(line) for line in non_blank)):
                    end = sum(len(line) for line in lines[: idx + 1])
                    self.front_matter = self.raw[:end].strip()
                    self._blank(0, end)
                    return end
                return 0
        return 0

    def _scan_blocks_and_inline(self, start_pos: int) -> None:
        """Scan blocks, comments, <pre> and inline code left to right so one construct can't open inside another."""
        raw, n = self.raw, len(self.raw)
        lines = raw.split("\n")
        offsets = self._line_starts
        line_count = len(lines)
        pos = start_pos
        list_items: list[_ListItem] = []
        after_blank = True
        no_more_comments = no_more_pre = False
        no_tick_closer: dict[int, int] = {}
        cached_para_end = -1
        table_end = 0
        html_end = 0
        line_idx = bisect_right(offsets, start_pos) - 1 if start_pos < n else line_count
        while line_idx < line_count:
            line_start = offsets[line_idx]
            line = lines[line_idx]
            line_end = line_start + len(line)
            if pos > line_end:
                line_idx += 1
                continue
            if pos == line_start:
                quote_depth, indent, body_start = _block_prefix(line)
                while list_items and list_items[-1].quote_depth > quote_depth:
                    list_items.pop()
                code_prompt = None
                if quote_depth and (after_blank or (list_items and list_items[0].quote_depth < quote_depth)):
                    code_prompt = _scan_quote_prefix(list_items, _quote_indents(line[:body_start]), after_blank)
                if code_prompt is not None:
                    quote_depth, indent = code_prompt
                elif not line[body_start:].strip():
                    after_blank = True
                    pos = line_end + 1
                    line_idx += 1
                    continue
                new_block = pos > cached_para_end
                if after_blank or new_block:
                    while (
                        list_items
                        and list_items[-1].quote_depth == quote_depth
                        and list_items[-1].content_indent > indent
                    ):
                        list_items.pop()
                base = list_items[-1].content_indent if list_items and list_items[-1].quote_depth == quote_depth else 0
                if after_blank and indent >= base + 4:
                    last_code = _indented_code_end(lines, line_idx, quote_depth, base + 4, list_items)
                    self._add_indented_code(line_idx + 1, last_code)
                    end_offset = offsets[last_code] - 1 if last_code < line_count else n
                    pos = end_offset + 1
                    after_blank = False
                    line_idx = last_code
                    continue
                if new_block:
                    marker = LIST_MARKER.match(line, body_start) if line_idx >= html_end else None
                    if marker and not THEMATIC_BREAK.match(line):
                        width = len(line[: marker.end()].expandtabs(4)) - len(line[:body_start].expandtabs(4))
                        list_items.append(_ListItem(quote_depth, indent + width, bool(marker["ordered"])))
                        html_start = marker.end()
                    else:
                        html_start = body_start
                    if (
                        line_idx >= html_end
                        and HTML_BLANK_END_BLOCK.match(line, html_start)
                        and _within_block_indent(quote_depth, indent, list_items)
                    ):
                        html_end = _html_block_end(lines, line_idx, quote_depth, list_items)
                after_blank = False
                fence_match = FENCE_OPEN.match(line)
                if fence_match:
                    first_line = line_idx + 1
                    fence = fence_match["fence"]
                    quote_depth = fence_match["quote"].count(">")
                    lead_len = len(fence_match["lead"])
                    close_end = n
                    scan = line_idx + 1
                    while scan < line_count:
                        cm = FENCE_CLOSE.match(lines[scan])
                        if (
                            cm
                            and cm["quote"].count(">") == quote_depth
                            and len(cm["indent"]) <= lead_len + 3
                            and cm["fence"][0] == fence[0]
                            and len(cm["fence"]) >= len(fence)
                        ):
                            close_end = offsets[scan] + len(lines[scan])
                            scan += 1
                            break
                        scan += 1
                    self._add_code_block(first_line, close_end)
                    pos = close_end + 1
                    line_idx = scan
                    continue
            if pos > cached_para_end:
                if line_idx >= table_end and _starts_table(lines, line_idx):
                    table_end = _table_end(lines, line_idx)
                cached_para_end = _paragraph_end(lines, offsets, line_idx, list_items, line_idx < table_end)
            while pos < line_end:
                token = INLINE_TOKEN.search(raw, pos, line_end)
                if not token:
                    pos = line_end + 1
                    break
                text = token.group(0)
                if text[0] == "`":
                    k = len(text)
                    if no_tick_closer.get(k, -1) >= cached_para_end:
                        pos = token.end()
                        continue
                    closer = _find_backticks(raw, token.end(), cached_para_end, k)
                    if closer == -1:
                        no_tick_closer[k] = cached_para_end
                        pos = token.end()
                        continue
                    self.code_spans.append(
                        Item(" ".join(raw[token.end() : closer].split()), self.line_of(token.start()))
                    )
                    self._code_span_bounds.append((token.start(), closer + k))
                    self._blank(token.start(), closer + k)
                    pos = closer + k
                    if pos > line_end:
                        break
                elif text == "<!--":
                    if no_more_comments:
                        pos = token.end()
                        continue
                    end = raw.find("-->", token.end())
                    if end == -1:
                        no_more_comments = True
                        pos = token.end()
                        continue
                    self.comments.append(
                        Item(" ".join(raw[token.start() : end + 3].split()), self.line_of(token.start()))
                    )
                    self._blank(token.start(), end + 3)
                    pos = end + 3
                    if pos > line_end:
                        break
                else:  # <pre ...>
                    if no_more_pre:
                        pos = token.end()
                        continue
                    cm = PRE_CLOSE.search(raw, token.end())
                    if not cm:
                        no_more_pre = True
                        pos = token.end()
                        continue
                    if PRE_OPEN.search(raw, token.end(), cm.start()):
                        pos = token.end()
                        continue
                    self.code_blocks.append(Item(raw[token.start() : cm.end()], self.line_of(token.start())))
                    self._blank(token.start(), cm.end())
                    pos = cm.end()
                    if pos > line_end:
                        break
            else:
                pos = line_end + 1
            line_idx += 1

    def _add_code_block(self, first_line: int, end: int) -> None:
        start = self._line_starts[first_line - 1]
        lines = self.raw[start:end].split("\n")
        opening = FENCE_OPEN.match(lines[0])
        indent = opening.start("fence") if opening else 0
        # Only the indentation of the fence itself is layout. The rest can be YAML or Python.
        body = [re.sub(rf"^[ \t>]{{0,{indent}}}", "", line).rstrip() for line in lines[1:]]
        self.code_blocks.append(Item("\n".join([lines[0][indent:].rstrip(), *body]), first_line))
        self._blank(start, end)

    def _add_indented_code(self, first_line: int, last_line: int) -> None:
        start = self._line_starts[first_line - 1]
        end = self._line_starts[last_line] - 1 if last_line < len(self._line_starts) else len(self.raw)
        code = "\n".join(line.rstrip() for line in self.raw[start:end].split("\n")).rstrip()
        self.code_blocks.append(Item(code, first_line))
        self._blank(start, end)

    def _mask_links_and_html(self) -> None:
        text = self._text()
        opening = _opening_brackets(text)
        for match in INLINE_LINK.finditer(text):
            self._add_link(match)
            if match.start() in opening:
                self._chars[opening[match.start()]] = " "
        for pattern in (LINK_DEFINITION, HTML_TARGET):
            for match in pattern.finditer(self._text()):
                self._add_link(match)
        for match in BARE_URL.finditer(self._text()):
            url = match.group(0).rstrip(".,;:!?)]*_")
            self._record_link(url, match.start())
            self._blank(match.start(), match.start() + len(url), fill="x")
        for match in HTML_TAG.finditer(self._text()):
            self._blank(*match.span())

    def _add_link(self, match: re.Match[str]) -> None:
        raw_target = match["target"]
        target = raw_target.strip("<>")
        if target:
            start = match.start("target") + len(raw_target) - len(raw_target.lstrip("<>"))
            self._record_link(target, start)
        self._blank(*match.span())

    def _record_link(self, target: str, start: int) -> None:
        self.links.append(Item(target, self.line_of(start)))
        self._link_starts.append(start)


def _quote_depth(line: str) -> int:
    match = re.match(r"^(?:[ \t]*>)*", line)
    return match.group(0).count(">") if match else 0


def _block_prefix(line: str) -> tuple[int, int, int]:
    match = BLOCK_PREFIX.match(line)
    quote = match["quote"]
    # A quote marker can use one column of the following whitespace. Tabs advance to a four-column stop.
    indent = len(match[0].expandtabs(4)) - len(quote.expandtabs(4)) - bool(quote and match["indent"])
    return quote.count(">"), indent, match.end()


def _quote_indents(prefix: str) -> list[int]:
    """Return each quote marker's indentation within its parent quote."""
    indents = []
    start = 0
    for marker in re.finditer(">", prefix.expandtabs(4)):
        indents.append(max(0, marker.start() - start))
        start = marker.end() + 1  # The marker can consume one column after it.
    return indents


def _scan_quote_prefix(
    list_items: list[_ListItem], quote_indents: list[int], after_blank: bool
) -> Optional[tuple[int, int]]:
    """Close outdented items and return the depth and column of a code prompt, if found."""
    index = 0
    for depth, indent in enumerate(quote_indents):
        base = 0
        while index < len(list_items) and list_items[index].quote_depth == depth:
            item = list_items[index]
            if item.content_indent > indent:
                del list_items[index:]
                break
            base = item.content_indent
            index += 1
        if after_blank and indent >= base + 4:
            del list_items[index:]
            return depth, indent
    return None


def _indented_code_end(
    lines: list[str], start: int, quote_depth: int, min_indent: int, list_items: list[_ListItem]
) -> int:
    """Return the exclusive end of the code block, excluding trailing blank lines."""
    quote_bases = [0] * quote_depth
    for item in list_items:
        if item.quote_depth < quote_depth:
            quote_bases[item.quote_depth] = item.content_indent
    end = start + 1
    for idx in range(end, len(lines)):
        line = lines[idx]
        depth, indent, body_start = _block_prefix(line)
        if depth < quote_depth:
            break
        if depth:
            quote_indents = _quote_indents(line[:body_start])
            if any(not base <= column < base + 4 for base, column in zip(quote_bases, quote_indents)):
                break
            if depth > quote_depth:
                indent = quote_indents[quote_depth]
        if depth == quote_depth and not line[body_start:].strip():
            continue
        if indent < min_indent:
            break
        end = idx + 1
    return end


def _within_block_indent(quote_depth: int, indent: int, list_items: list[_ListItem]) -> bool:
    for item in reversed(list_items):
        if item.quote_depth == quote_depth and item.content_indent <= indent:
            return indent - item.content_indent <= 3
    return indent <= 3


def _heading_at(line: str, start: int, quote_depth: int, indent: int, list_items: list[_ListItem]) -> bool:
    return bool(ATX_HEADING.match(line, start)) and _within_block_indent(quote_depth, indent, list_items)


def _html_block_end(lines: list[str], start_idx: int, quote_depth: int, list_items: list[_ListItem]) -> int:
    """Return the first line index after a blank-line-terminated HTML block."""
    min_indent = list_items[-1].content_indent if list_items and list_items[-1].quote_depth == quote_depth else 0
    for idx in range(start_idx + 1, len(lines)):
        depth, indent, body_start = _block_prefix(lines[idx])
        if depth != quote_depth or not lines[idx][body_start:].strip() or indent < min_indent:
            return idx
    return len(lines)


def _html_block_at(line: str, start: int, quote_depth: int, indent: int, list_items: list[_ListItem]) -> bool:
    return bool(HTML_BLOCK.match(line, start)) and _within_block_indent(quote_depth, indent, list_items)


def _is_table_line(line: str) -> bool:
    if "|" not in line:
        return False
    stripped = line.lstrip(" \t>").rstrip()
    return (stripped.startswith("|") and stripped.endswith("|") and len(stripped) > 1) or bool(
        TABLE_SEPARATOR.match(line)
    )


def _starts_table(lines: list[str], idx: int) -> bool:
    header = lines[idx]
    if "|" not in header or idx + 1 == len(lines):
        return False
    separator = lines[idx + 1]
    if "|" not in separator or not TABLE_SEPARATOR.match(separator):
        return False
    depth, _, body_start = _block_prefix(header)
    return (
        depth == _quote_depth(separator) and not FENCE_OPEN.match(header) and not ATX_HEADING.match(header, body_start)
    )


def _table_end(lines: list[str], header_idx: int) -> int:
    """Return the index of the first line after the table."""
    quote_depth = _quote_depth(lines[header_idx])
    idx = header_idx + 2
    while idx < len(lines):
        row = lines[idx]
        if "|" not in row:
            break
        depth, _, body_start = _block_prefix(row)
        if (
            depth != quote_depth
            or LIST_MARKER.match(row, body_start)
            or ATX_HEADING.match(row, body_start)
            or FENCE_OPEN.match(row)
            or THEMATIC_BREAK.match(row)
        ):
            break
        idx += 1
    return idx


def _paragraph_end(
    lines: list[str], offsets: list[int], line_idx: int, list_items: list[_ListItem], table_row: bool
) -> int:
    """Limit inline code spans to their paragraph, table row or heading."""
    first_line = lines[line_idx]
    quote_depth, indent, body_start = _block_prefix(first_line)
    marker = LIST_MARKER.match(first_line, body_start)
    heading_start = marker.end() if marker else body_start
    if (
        table_row
        or _is_table_line(first_line)
        or _heading_at(first_line, heading_start, quote_depth, indent, list_items)
        or _html_block_at(first_line, heading_start, quote_depth, indent, list_items)
    ):
        return offsets[line_idx] + len(first_line)
    ordered_indents = {item.quote_depth: item.content_indent for item in list_items if item.ordered}
    for idx in range(line_idx + 1, len(lines)):
        line = lines[idx]
        depth, indent, body_start = _block_prefix(line)
        marker = LIST_MARKER.match(line, body_start)
        ordered = marker["ordered"] if marker else None
        # A numbered marker can interrupt prose if it starts at 1 or moves out of an ordered item's content.
        list_boundary = marker and (ordered in (None, "1.", "1)") or indent < ordered_indents.get(depth, 0))
        if (
            not line[body_start:].strip()
            or depth > quote_depth
            or FENCE_OPEN.match(line)
            or _heading_at(line, body_start, depth, indent, list_items)
            or list_boundary
            or _is_table_line(line)
            or _starts_table(lines, idx)
            or _html_block_at(line, body_start, depth, indent, list_items)
            or THEMATIC_BREAK.match(line)
        ):
            return offsets[idx] - 1
    return offsets[-1] + len(lines[-1])


def _find_backticks(text: str, start: int, end: int, count: int) -> int:
    """Find the next exact run of ``count`` backticks in ``text[start:end]``."""
    needle = "`" * count
    pos = text.find(needle, start, end)
    while pos != -1:
        before_ok = pos == 0 or text[pos - 1] != "`"
        after_ok = pos + count >= len(text) or text[pos + count] != "`"
        if before_ok and after_ok:
            return pos
        # Skip the entire run of backticks so we don't re-check inside a longer run.
        run_end = pos + count
        while run_end < end and text[run_end] == "`":
            run_end += 1
        pos = text.find(needle, run_end, end)
    return -1


def _opening_brackets(text: str) -> dict[int, int]:
    """Map each closing square bracket to its opening one, in a single pass."""
    pairs: dict[int, int] = {}
    waiting: list[int] = []
    for match in re.finditer(r"[\[\]]", text):
        if match.group(0) == "[":
            waiting.append(match.start())
        elif waiting:
            pairs[match.start()] = waiting.pop()
    return pairs


# --------------------------------------------------------------------------
# Language
# --------------------------------------------------------------------------

POLISH_WORDS = frozenset(
    [
        "się",
        "nie",
        "że",
        "jest",
        "są",
        "dla",
        "przez",
        "oraz",
        "lub",
        "który",
        "która",
        "które",
        "w",
        "z",
        "na",
        "do",
        "od",
        "po",
        "przy",
    ]
)
ENGLISH_WORDS = frozenset(
    ["the", "of", "and", "is", "are", "that", "with", "for", "be", "this", "by", "from", "it", "as", "not", "we", "to"]
)


def detect_language(prose: str) -> str:
    """Return ``pl`` or ``en``, whichever has more function words in the text."""
    words = Counter(word.lower() for word in WORD.findall(prose))
    polish = sum(words[word] for word in POLISH_WORDS)
    english = sum(words[word] for word in ENGLISH_WORDS)
    return "pl" if polish > english else "en"


# --------------------------------------------------------------------------
# check: where to look
# --------------------------------------------------------------------------

BOLD = re.compile(r"(\*\*|__)(?=\S)(?:(?!\n[ \t]*\n|\1).)+(?<=\S)\1", re.DOTALL)
SENTENCE_END = re.compile(r"(?<=[.!?])\s+|\n[ \t]*\n|\n(?=[ \t>]*(?:[-*+#|]|\d+[.)])\s?)")
# A number with its sign, its currency, groups of three digits and a percent sign: -18, $40, 12 000, 2.5%.
# Digits after a letter belong to a name (T4, S3, uint16), except in a version such as v2.4.
NUMBER = re.compile(
    r"(?:(?<![^\W_])|(?<=\b[vV]))(?:(?<![\w.,:)\]–-])[-−](?=[$€£]?\d))?[$€£]?"
    r"(?:\d{1,3}(?:[ \u00a0\u202f]\d{3})+(?!\d)|\d+(?:[.,:]\d+)*)(?:[ \u00a0]?%)?"
)
# "1. Item", "## 2 Heading", "### 4.1 Heading" and "### Option 3" number the document. They are not facts.
ORDINAL = r"(?:Opcja|Option|Wariant|Krok|Step|Etap|Stage|Faza|Phase|Część|Part)[ \t]+\d+"
NUMBERING = re.compile(
    rf"^[ \t>]*(?:#+[ \t]+(?:\*\*|__)?(?:\d+(?:\.[1-9]\d*)*[.)]?(?=[ \t]+\D)|{ORDINAL})"
    rf"|(?:[-*+][ \t]+|\|[ \t]*)?(?:\*\*|__)?(?:\d+[.)](?=[ \t])|{ORDINAL}(?=[.:)]|\*\*|__)))",
    re.IGNORECASE | re.MULTILINE,
)
LONG_SENTENCE = 35  # words

# Where a statement can begin: a line, a list item, after a bold label or after a full stop.
STATEMENT = (
    r"(?:^[ \t>|]*(?:(?:[-*+]|\d+[.)])[ \t]+)?(?:(?:\*\*|__)[^*_\n]{2,60}(?:\*\*|__)[ \t]*)?|(?<=[.:;|] ))(?:\*\*|__)?"
)


def _any_case(pattern: str) -> re.Pattern[str]:
    return re.compile(pattern, re.IGNORECASE | re.MULTILINE)


def _exact_case(pattern: str) -> re.Pattern[str]:
    return re.compile(pattern, re.MULTILINE)


@dataclass(frozen=True)
class Rate:
    """Something counted per 1000 words.

    ``limit`` is the 95th percentile in documentation written by people (older than
    June 2022, except the April 2023 Polish React translations), rounded.
    """

    kind: str
    what: str
    example: dict[str, str]
    limit: dict[str, float]
    pattern: dict[str, re.Pattern[str]]


RATES: dict[str, Rate] = {
    "bold": Rate("layout", "bold phrases", {}, {"pl": 10, "en": 7}, {"pl": BOLD, "en": BOLD}),
    "fragment": Rate(
        "shorthand",
        "statements that open",
        {"pl": "Brak…", "en": "No…"},
        {"pl": 1, "en": 1},
        {
            "pl": _exact_case(STATEMENT + r"(?:Brak|Bez|Zero|Konieczność|Możliwość|Wymaga|Potrzeba)\b"),
            "en": _exact_case(STATEMENT + r"(?:No|Zero|Lack of|Requires|Needs?|Ability to)\b"),
        },
    ),
    "arrow": Rate(
        "shorthand",
        "arrows instead of words",
        {},
        {"pl": 1, "en": 1},
        dict.fromkeys(("pl", "en"), re.compile(r"[→⇒↔⟶]|[-=]>")),
    ),
    "dash": Rate(
        "shorthand",
        "dashes between clauses",
        {},
        {"pl": 3, "en": 3},
        dict.fromkeys(("pl", "en"), re.compile(r"(?<=[\w*_)\"”%])(?: [—–] |—)(?=\S)")),
    ),
    "contrast": Rate(
        "armor",
        "denied alternatives",
        {"pl": ", a nie…", "en": ", not…"},
        {"pl": 4, "en": 4.5},
        {
            "pl": _any_case(
                r", a nie\b|, nie (?!tylko\b)[^,.;:\n]{2,60}[.;)\n]|\bnie tylko\b[^.\n]{1,120}?\b(?:ale|lecz)\b"
                r"|\bto nie\b[^.\n]{2,60}[,.—–]\s*(?:to|ale|lecz)\b"
            ),
            "en": _any_case(
                r", not\b|\brather than\b|\binstead of\b|\bnot (?:only|just|merely|simply)\b"
                r"|\b(?:is|are)(?: not|n't)\b[^.\n]{2,60}[.;,—–]\s*(?:it|they)(?:'s|'re| is| are)\b"
            ),
        },
    ),
    "chain": Rate(
        "armor",
        "consequence tails",
        {"pl": ", więc…", "en": ", so…"},
        {"pl": 3, "en": 5},
        {
            "pl": _any_case(
                r", więc\b|, dzięki czemu\b|, przez co\b"
                r"|, co (?:oznacza|pozwala|umożliwia|ułatwia|ogranicza|zwiększa|zmniejsza|eliminuje|zapewnia|daje)\b"
                r"|, (?:zapewnia|umożliwia|eliminu|ogranicza|zwiększa|zmniejsza|minimalizu|pozwala)jąc\b"
            ),
            "en": _any_case(
                r", so\b|, which (?:means|makes|allows|keeps|lets|avoids|ensures)\b"
                r"|, (?:meaning|ensuring|enabling|allowing|making|reducing|providing|improving|eliminating"
                r"|preventing|minimizing|keeping|avoiding)\b"
            ),
        },
    ),
    "emphasis": Rate(
        "armor",
        "emphatic words",
        {"pl": "wyłącznie", "en": "never"},
        {"pl": 3, "en": 7},
        {
            "pl": _any_case(r"\b(?:wyłącznie|świadom\w+|realn\w+|tward\w+|jawn\w+|bez zmian|pozostaj\w+)\b"),
            "en": _any_case(r"\b(?:every|never|always|exactly|nothing|unchanged|explicit(?:ly)?|deliberate(?:ly)?)\b"),
        },
    ),
}

RESIDUE: dict[str, re.Pattern[str]] = {
    "placeholder": _exact_case(
        r"\[(?i:do uzupełnienia|uzupełnij|wstaw|imię|nazwa|name|insert|your|fill in|add|tbd|todo)\b[^\]\n]{0,40}\](?![(\[])"
        rf"|{PLACEHOLDER_TAG}|\b(?:TBD|TODO|XXX+)\b|\b(?:Date|Data)\b\W{{1,6}}YYYY-MM-DD\b"
    ),
    "chat": _exact_case(
        r"^[ \t>]*(?:Oczywiście|Jasne|Pewnie|Certainly|Sure|Absolutely|Of course|Great question|Świetne pytanie)!"
        r"|\bMam nadzieję, że (?:to|powyższ\w+)\b|\bDaj(?:cie)? znać, (?:jeśli|czy)\b|\bJako model językowy\b"
        r"|\bI hope this helps\b|\bLet me know if you\b|\bAs an AI\b"
    ),
}


RESIDUE_NAMES = {"placeholder": "not filled in", "chat": "left over from a chat"}

CITATION = _any_case(
    r"(?P<fragment>:?\bcontentReference\[oaicite:\d+\](?:\{index=\d+\})?)|:?\bcontentReference\b|\boaicite\b(?::\d+)?"
)
THINKING_TAG = _any_case(r"</?(?:ant)?thinking[ \t]*/?>")
HTML_CODE_TAG = _any_case(r"<(?P<close>/)?code(?=[\s>])[^<>]*>")
CHATGPT_TRACKING = re.compile(r"(?:^|&(?:amp;)?)(utm_source=chatgpt\.com)(?=&|$)", re.IGNORECASE)
INVISIBLE_ARTIFACT = re.compile(r"[\u200b-\u200d\u2060\ufeff\ue200-\ue202]")
# Emoji ZWJ sequences can join pictographs, dingbats and skin tone modifiers.
EMOJI_SYMBOL = re.compile(r"[\u2194\u2195\u2600-\u27bf\u2b00-\u2bff\U0001f000-\U0001faff]")
# Arabic, Syriac, Thaana, Indic scripts, Myanmar and Khmer.
JOINER_SCRIPT = re.compile(r"[\u0600-\u07bf\u0860-\u0dff\u1000-\u109f\u1780-\u17ff\ua9e0-\ua9ff\uaa60-\uaa7f]")


@dataclass(frozen=True)
class Signal:
    """One thing to look at. ``limit`` is what 95 of 100 human documents stay under."""

    name: str
    kind: str
    what: str
    lines: list[int]
    value: Optional[float] = None
    limit: Optional[float] = None
    unit: str = ""
    text: str = ""


def find_signals(document: Document, language: str) -> list[Signal]:
    return [
        *_residue(document),
        *_ai_artifacts(document),
        *_rates(document, language),
        *_lists(document),
        *_long_sentences(document, language),
        *_repeated_figures(document),
    ]


def _lines(document: Document, offsets: Iterable[int]) -> list[int]:
    return sorted({document.line_of(offset) for offset in offsets})


def _residue(document: Document) -> Iterator[Signal]:
    for name, pattern in RESIDUE.items():
        for match in pattern.finditer(document.prose):
            found = " ".join(document.raw[match.start() : match.end()].split())
            yield Signal(name, "padding", RESIDUE_NAMES[name], [document.line_of(match.start())], text=found)


def _ai_artifacts(document: Document) -> Iterator[Signal]:
    # The prose mask hides tags and link targets that can contain artifacts.
    body = _mask_html_code(document._body_with_markup)
    for match in CITATION.finditer(body):
        start = match.start()
        if match["fragment"] or document.prose[start : match.end()] == match[0]:
            yield Signal("citation", "artifact", "AI citation fragment", [document.line_of(start)], text=match[0])

    for match in THINKING_TAG.finditer(body):
        if not _is_escaped(body, match.start()):
            yield Signal("thinking", "artifact", "stray thinking tag", [document.line_of(match.start())], text=match[0])

    for link, start in zip(document.links, document._link_starts):
        path, _, query = link.text.partition("#")[0].partition("?")
        if match := CHATGPT_TRACKING.search(query):
            offset = start + len(path) + 1 + match.start(1)
            parameter = match[1]
            if body[offset : offset + len(parameter)] == parameter:
                yield Signal(
                    "tracking", "artifact", "ChatGPT tracking parameter", [document.line_of(offset)], text=parameter
                )

    for match in INVISIBLE_ARTIFACT.finditer(body):
        char, offset = match[0], match.start()
        if char in "\u200c\u200d" and _joins_script(body, offset):
            continue
        if char == "\u200d" and _joins_emoji(body, offset):
            continue
        reason = "private-use citation marker" if "\ue200" <= char <= "\ue202" else "unexpected invisible character"
        yield Signal("invisible", "artifact", reason, [document.line_of(offset)], text=f"U+{ord(char):04X}")


def _mask_html_code(text: str) -> str:
    """Blank complete HTML code elements for artifact checks while keeping offsets."""
    parts = []
    start = end = depth = 0
    for tag in HTML_CODE_TAG.finditer(text):
        if _is_escaped(text, tag.start()):
            continue
        if not tag["close"]:
            if not depth:
                start = tag.start()
            depth += 1
        elif depth:
            depth -= 1
            if not depth:
                parts.append(text[end:start])
                end = tag.end()
                parts.append(re.sub(r"[^\n]", " ", text[start:end]))
    parts.append(text[end:])
    return "".join(parts)


def _is_escaped(text: str, offset: int) -> bool:
    start = offset
    while start and text[start - 1] == "\\":
        start -= 1
    return (offset - start) % 2 == 1


def _joins_script(text: str, offset: int) -> bool:
    if offset == 0 or offset + 1 == len(text):
        return False
    # An identifier continuation admits combining marks. Exclude numbers in these scripts.
    return all(
        JOINER_SCRIPT.fullmatch(char) and ("a" + char).isidentifier() and not char.isnumeric()
        for char in (text[offset - 1], text[offset + 1])
    )


def _joins_emoji(text: str, offset: int) -> bool:
    left = offset - 1
    if left >= 0 and text[left] == "\ufe0f":
        left -= 1
    return bool(
        left >= 0
        and offset + 1 < len(text)
        and EMOJI_SYMBOL.fullmatch(text[left])
        and EMOJI_SYMBOL.fullmatch(text[offset + 1])
    )


def rate_offsets(document: Document, name: str, language: str, headings: Optional[set[int]] = None) -> list[int]:
    """Return prose offsets for one rate, excluding headings and label separators for dashes and arrows."""
    offsets = [match.start() for match in RATES[name].pattern[language].finditer(document.prose)]
    if name in ("dash", "arrow"):  # "# ADR 7 — Title" and "- [Link](x) — what it is" are layout
        if headings is None:
            headings = {heading.line for heading in document.headings()}
        offsets = [o for o in offsets if document.line_of(o) not in headings and not _separates_label(document, o)]
    return offsets


def _rates(document: Document, language: str) -> Iterator[Signal]:
    headings = {heading.line for heading in document.headings()}
    for name, rate in RATES.items():
        offsets = rate_offsets(document, name, language, headings)
        value = 1000 * len(offsets) / max(document.words, 1)
        limit = rate.limit[language]
        if len(offsets) >= 3 and value > limit:
            joint = "with" if name == "fragment" else "such as"
            what = f'{rate.what} {joint} "{rate.example[language]}"' if rate.example else rate.what
            lines = _lines(document, offsets)
            yield Signal(name, rate.kind, what, lines, round(value, 1), limit, " per 1000 words")


LABEL = re.compile(r"[ \t>]*(?:[-*+]|\d+[.)])[ \t]+(?:!?\[[^\]]*\](?:\([^)]*\))?|(\*\*|__).+\1|`[^`]+`)[ \t]*")


def _separates_label(document: Document, offset: int) -> bool:
    start = document.raw.rfind("\n", 0, offset) + 1
    return bool(LABEL.fullmatch(document.raw, start, offset))


def _lists(document: Document) -> Iterator[Signal]:
    items = [match.start("text") for match in LIST_ITEM.finditer(document.prose)]
    lines = sum(1 for line in document.prose.splitlines() if line.strip())
    share = 100 * len(items) / max(lines, 1)
    if len(items) >= 8 and share > 40:
        yield Signal("lists", "layout", "lines that are list items", _lines(document, items), round(share), 40, "%")


def _long_sentences(document: Document, language: str) -> Iterator[Signal]:
    limit = {"pl": 3, "en": 12}[language]
    sentences, start = [], 0
    for end in [*(m.start() for m in SENTENCE_END.finditer(document.prose)), len(document.prose)]:
        count = len(WORD.findall(document.prose[start:end]))
        text = document.prose[start:end]
        if count > 3 and not text.lstrip().startswith("|"):  # a table row is not a sentence
            sentences.append((start + len(text) - len(text.lstrip()), count))
        start = end
    long = [offset for offset, count in sentences if count > LONG_SENTENCE]
    share = 100 * len(long) / max(len(sentences), 1)
    if len(long) >= 3 and share > limit:
        what = f"sentences over {LONG_SENTENCE} words"
        yield Signal("long", "armor", what, _lines(document, long), round(share), limit, "%")


def _repeated_figures(document: Document) -> Iterator[Signal]:
    """A figure that comes back in several sections usually brings its whole sentence along."""
    text = NUMBERING.sub(lambda match: " " * len(match.group(0)), document.prose)
    starts = [match.start() for match in HEADING.finditer(document.prose)]
    places: dict[str, dict[int, int]] = {}
    for match in NUMBER.finditer(text):
        figure = match.group(0)
        before = text[match.start() - 1] if match.start() else " "
        if len(figure) < 2 or before.isalnum() or before in "-–_.#" or re.fullmatch(r"0\d*|(?:19|20)\d\d|10+", figure):
            continue  # single digits, identifiers, years and round numbers repeat for good reasons
        places.setdefault(figure, {}).setdefault(bisect_right(starts, match.start()), match.start())
    limit = 2 if document.words < 1500 else 4
    for figure, sections in places.items():
        if len(sections) > limit:
            lines = _lines(document, sections.values())
            yield Signal(
                "repeat", "padding", "one figure in many sections", lines, len(sections), limit, " sections", figure
            )


# --------------------------------------------------------------------------
# compare: what an edit lost or added
# --------------------------------------------------------------------------

# Words with a capital inside (PostgreSQL, SLA, MiB), capitalized words in the middle of a sentence
# and letters with digits (T4, S3, uint16).
NAME = re.compile(
    rf"\b\w*[{UPPER}\d][{UPPER}]\w*\b|\b[{LOWER}]+[{UPPER}]\w*\b|(?<=[{LOWER},(] )[{UPPER}][{LOWER}]+\w*\b"
    r"|\b(?![vV]\d)[^\W\d_]+\d\w*\b"
)
# A table cell with nothing but one to three capitalized words is a person, a product or a status.
CELL_NAME = re.compile(rf"(?<=\|)[ \t]*(?P<name>[{UPPER}][\w.-]*(?: [{UPPER}][\w.-]*){{0,2}})[ \t]*(?=\|)")
# "Status: accepted", "**Status:** accepted" and "| Status | accepted |". A longer row describes a column.
METADATA = re.compile(
    r"^[ \t>|]*(?:[-*+][ \t]+)?[*_]{0,3}(?P<key>Status|Data(?=[^\n]*\d)|Date|Decyden\w+|Deciders?|Decision makers?|Autor\w*"
    r"|Authors?|Owners?|Właściciel\w*|Supersed\w+(?: by)?|Zastęp\w+|Zastąpion\w+|Amend\w+)[*_]{0,3}[ \t]*(?::|—|–|\|(?=[^|\n]*\|?[ \t]*$))(?P<value>.*)$",
    re.IGNORECASE | re.MULTILINE,
)
STATUS_SECTION = re.compile(
    r"^#{1,6}[ \t]+(?:\d+[.)]?[ \t]+)?Status[ \t]*\n(?:[ \t]*\n)*(?P<value>(?![ \t]*(?:#|\n))[^\n]+)",
    re.IGNORECASE | re.MULTILINE,
)
MARKS = re.compile("[🟢🟡🟠🔴🔵🟣🟤⚪⚫✅❌❎☑✔✖⚠⏳🚧🧪🔒]")
MODAL = re.compile(r"\b(?:MUST NOT|MUST|SHALL NOT|SHALL|SHOULD NOT|SHOULD|MAY|REQUIRED|RECOMMENDED|OPTIONAL)\b")
# Without these words a limit turns into its opposite: "can't be undone, even on request" becomes "deleted on request".
CONDITION = re.compile(
    r"\b(?P<word>nawet|chyba że|dopóki|z wyjątkiem|oprócz|even(?! though)|unless|except|until(?! now))\b"
    r"(?P<rest>(?:[^\w.;:|]+\w+){1,6})",
    re.IGNORECASE,
)
QUOTATION = re.compile(r"„[^”\"\n]{12,300}[”\"]|“[^”\n]{12,300}”|«[^»\n]{12,300}»|\"[^\"\n]{12,300}\"")


@dataclass(frozen=True)
class Difference:
    """``lost`` and ``added`` are facts. ``look`` may be fine, but a person should see it."""

    level: str
    kind: str
    text: str
    line: int


def compare_documents(original: Document, edited: Document) -> list[Difference]:
    found: list[Difference] = []
    if original.front_matter != edited.front_matter:
        found.append(Difference("lost", "front matter", "front matter changed", 1))
    found += _set_difference("code block", original.code_blocks, edited.code_blocks)
    found += _set_difference(
        "code", original.code_spans, edited.code_spans, _squeeze(original.raw), _squeeze(edited.raw)
    )
    for item in _set_difference("link", original.links, edited.links):
        inside = item.text.startswith("#")  # a link to a heading follows the heading
        change = "gone" if item.level == "lost" else "new"
        found.append(Difference("look", "reference", f"{item.text} is {change}", item.line) if inside else item)
    found += _figure_differences(original, edited)
    found += _set_difference("metadata", _metadata(original), _metadata(edited))
    found += _names(original, edited)
    found += _counted("status mark", MARKS, original, edited)
    found += _counted("requirement word", MODAL, original, edited)
    found += _lost_conditions(original, edited)
    found += _gone("quotation", _raw_matches(QUOTATION, original), edited)
    found += _gone("heading", original.headings(), edited)
    found += _gone("comment", original.comments, edited)
    order = {"lost": 0, "added": 1, "look": 2}
    return sorted(found, key=lambda item: (order[item.level], item.line))


def _squeeze(text: str) -> str:
    return " ".join(text.split())


def _plain(text: str) -> str:
    return _squeeze(re.sub(r"[*_`]", "", text)).casefold()


def _matches(pattern: re.Pattern[str], document: Document) -> list[Item]:
    return [Item(m.group(0), document.line_of(m.start())) for m in pattern.finditer(document.prose)]


def _raw_matches(pattern: re.Pattern[str], document: Document) -> list[Item]:
    return [
        Item(document.readable(m.start(), m.end()), document.line_of(m.start()))
        for m in pattern.finditer(document.prose)
    ]


def _contains_token(haystack: str, needle: str) -> bool:
    """Check that ``needle`` appears in ``haystack`` with identifier boundaries where appropriate."""
    if not haystack or not needle:
        return False
    start = r"(?<![\w-])" if (needle[0].isalnum() or needle[0] in "_-") else ""
    end = r"(?![\w-])" if (needle[-1].isalnum() or needle[-1] in "_-") else ""
    return bool(re.search(f"{start}{re.escape(needle)}{end}", haystack))


def _set_difference(
    kind: str, before: list[Item], after: list[Item], before_text: str = "", after_text: str = ""
) -> Iterator[Difference]:
    """Report what is missing on either side. Repeating a thing less often is not a loss."""
    for level, source, other, other_text in (
        ("lost", before, after, after_text),
        ("added", after, before, before_text),
    ):
        known = {item.text for item in other}
        for item in source:
            if item.text not in known and not _contains_token(other_text, item.text):
                known.add(item.text)
                yield Difference(level, kind, item.text, item.line)


# A full stop ends a sentence only before a capital letter: "ok. 40", "e.g. 40" go on.
SENTENCE_BREAK = re.compile(rf"[.!?](?=\s+[„“\"(*_\[]*[{UPPER}])|;|\n[ \t]*\n|\||\n[ \t>]*(?:[-*+]|\d+[.)])[ \t]")


# "Section 6", "sections 6.2, 9", "krok 2" and "(see 6.1)" point at the document itself, so they may change with it.
REFERENCE = re.compile(
    r"(?:\b(?:sections?|sekcj\w+|rozdzia\w+|pkt|punk\w+|steps?|krok\w*)|§§?|[(,;][ \t]*(?:see|patrz|zob\.|por\.))[ \t]*"
    r"(?:\d+(?:\.\d+)*[ \t]*(?:,|–|-|and|or|to|i|lub|oraz|do)[ \t]*)*$",
    re.IGNORECASE,
)


# "| 1 | Stop the server |" may be the "1. Stop the server" of the other document.
ROW_NUMBER = re.compile(r"^[ \t>]*\|[ \t*_]*(\d+)[ \t*_]*\|(?P<rest>[^|\n]*)", re.MULTILINE)
ROW_NUMBER_HEADERS = frozenset({"", "#", "no", "no.", "nr", "lp", "lp.", "step", "krok", "item", "punkt", "id"})


# One spelling per unit, so "30 s" equals "30 sekund" and differs from "30 min".
UNITS = {
    "ms": r"ms|millisec\w*|milisek\w*",
    "s": r"s|secs?|seconds?|sek|sekund\w*",
    "min": r"min|mins|minutes?|minut\w*",
    "h": r"h|hrs?|hours?|godz|godzin\w*",
    "days": r"days?|dni|dzień|dnia|dniach|dniami",
    "weeks": r"weeks?|tydzień|tygodni\w*",
    "months": r"months?|miesi\w+",
    "years": r"years?|rok|roku|lat|lata|latach",
    "PLN": r"zł|zł\w+|PLN",
    "EUR": r"€|EUR|euro",
    "USD": r"\$|USD|dollars?|dolar\w*",
    "GBP": r"£|GBP|pounds?|funt\w*",
}
PREFIX_CURRENCY = {"$": "USD", "€": "EUR", "£": "GBP"}
APPROXIMATE = re.compile(
    r"(?:\b(?:about|around|approximately|roughly|nearly|almost|około|ok\.|mniej więcej|prawie|niemal|blisko)|[~≈])[ \t*_]*$",
    re.IGNORECASE,
)
SIZE_UNIT = re.compile(r"[KMGTkmgt]i?B(?:/s|ps)?\b|B\b|[kMG]?Hz\b|px\b|[cmk]m\b|k?g\b|°[CF]\b")
UNIT_WORDS = {name: re.compile(rf"(?:{words})(?!\w)", re.IGNORECASE) for name, words in UNITS.items()}
BARE_M = re.compile(r"m\b")
MASK_RUN = re.compile(r"^x{3,}$")
STOPWORDS = frozenset(
    {
        "the",
        "and",
        "for",
        "with",
        "from",
        "that",
        "this",
        "are",
        "was",
        "were",
        "has",
        "have",
        "not",
        "but",
        "can",
        "will",
        "all",
        "any",
        "its",
        "our",
        "you",
        "your",
        "into",
        "onto",
        "over",
        "also",
        "only",
        "just",
        "more",
        "than",
        "then",
        "when",
        "what",
        "which",
        "where",
        "who",
        "how",
        "each",
        "both",
        "some",
        "such",
        "been",
        "being",
        "does",
        "did",
        "may",
        "out",
        "per",
        "via",
        "nie",
        "dla",
        "przez",
        "oraz",
        "lub",
        "jest",
        "się",
        "ten",
        "tego",
        "tej",
        "tym",
        "tych",
        "jak",
        "jako",
        "przy",
        "pod",
        "nad",
        "bez",
        "przed",
        "poza",
        "gdy",
        "gdyż",
        "albo",
        "ale",
        "lecz",
        "więc",
        "tylko",
        "także",
        "też",
        "już",
        "jeszcze",
        "może",
        "można",
        "trzeba",
        "będzie",
        "być",
        "był",
        "była",
        "było",
        "były",
        "który",
        "która",
        "które",
        "których",
        "wszystkie",
        "każdy",
        "każda",
        "każde",
        "zawsze",
        "nigdy",
        "około",
        "prawie",
    }
)


def _unit_after(text: str) -> str:
    spaced = text[:1] in " \u00a0\u202f"
    rest = text[1:] if spaced else text
    size = SIZE_UNIT.match(rest)
    if size:
        return size.group(0)
    unit = next((name for name, words in UNIT_WORDS.items() if words.match(rest)), "")
    if unit:
        return unit
    if BARE_M.match(rest):
        # Tight "5m" is IT shorthand for minutes alongside "5s" and "5h"; spaced "5 m" is meters.
        return "m" if spaced else "min"
    return ""


@dataclass(frozen=True)
class Figure:
    """A number, its unit and the beginnings of the words around it in the same sentence."""

    text: str
    unit: str
    line: int
    context: frozenset[str]
    excerpt: str
    approximate: bool
    reference: bool
    numbers_row: bool


def _normalize_number(raw_number: str) -> tuple[str, str]:
    """Strip whitespace and normalize prefix currency symbols into a unit."""
    number = re.sub(r"\s", "", raw_number).replace("−", "-")
    sign = "-" if number.startswith("-") else ""
    body = number[1:] if sign else number
    if body and body[0] in PREFIX_CURRENCY:
        return sign + body[1:], PREFIX_CURRENCY[body[0]]
    return number, ""


def _data_table_lines(prose: str) -> set[int]:
    """Return 1-based line numbers of table rows whose first column header names data, not row numbers."""
    lines = prose.split("\n")
    data_lines: set[int] = set()
    i = 0
    while i + 1 < len(lines):
        if _starts_table(lines, i):
            cells = [cell.strip(" *_`").casefold() for cell in lines[i].strip().strip("|").split("|")]
            end = _table_end(lines, i)
            if cells[0] not in ROW_NUMBER_HEADERS:
                data_lines.update(range(i + 3, end + 1))
            i = end
        else:
            i += 1
    return data_lines


def _figures(document: Document) -> list[Figure]:
    text = NUMBERING.sub(lambda match: " " * len(match.group(0)), document.prose)
    data_rows = _data_table_lines(document.prose)
    rows = {match.start(1) for match in ROW_NUMBER.finditer(text) if document.line_of(match.start(1)) not in data_rows}
    figures = []
    for match in NUMBER.finditer(text):
        figures.append(_make_figure(document, text, match.start(), match.end(), match.group(0), match.start() in rows))
    for span, (start, end) in zip(document.code_spans, document._code_span_bounds):
        if NUMBER.fullmatch(span.text):
            figures.append(_make_figure(document, text, start, end, span.text, False))
    return figures


def _make_figure(document: Document, text: str, start: int, end: int, raw_number: str, numbers_row: bool) -> Figure:
    sentence_so_far = SENTENCE_BREAK.split(text[max(0, start - 80) : start])[-1]
    rest_of_sentence = SENTENCE_BREAK.split(text[end : end + 80])[0]
    before = [w for w in LETTERS.findall(sentence_so_far) if not MASK_RUN.match(w)][-4:]
    after = [w for w in LETTERS.findall(rest_of_sentence) if not MASK_RUN.match(w)][:4]
    number, prefix_unit = _normalize_number(raw_number)
    unit = prefix_unit or _unit_after(text[end : end + 20])
    return Figure(
        text=number,
        unit=unit,
        line=document.line_of(start),
        context=_stems(before + after),
        excerpt=f"{number} {after[0]}" if after else number,
        approximate=bool(APPROXIMATE.search(text, max(0, start - 20), start)),
        reference=bool(REFERENCE.search(text, max(0, start - 40), start)),
        numbers_row=numbers_row,
    )


def _numbering_with_context(document: Document) -> dict[str, list[frozenset[str]]]:
    """Map each heading/list number to the word stems on its line, for row-renumbering checks."""
    numbered: dict[str, list[frozenset[str]]] = {}
    for match in NUMBERING.finditer(document.prose):
        line_end = document.prose.find("\n", match.end())
        rest = document.prose[match.end() : len(document.prose) if line_end == -1 else line_end]
        stems = _stems(LETTERS.findall(rest))
        for number in re.findall(r"\d+", match.group(0)):
            numbered.setdefault(number, []).append(stems)
    return numbered


def _stems(words: Iterable[str]) -> frozenset[str]:
    result = set()
    for word in words:
        low = word.casefold()
        if len(low) > 2 and low not in STOPWORDS and not MASK_RUN.match(low):
            result.add(low[:4])
    return frozenset(result)


def _share_a_word(one: frozenset[str], other: frozenset[str]) -> bool:
    return any(a.startswith(b) or b.startswith(a) for a in one for b in other)


def _figure_differences(original: Document, edited: Document) -> Iterator[Difference]:
    before, after = _figures(original), _figures(edited)
    for level, source, other, numbering in (
        ("lost", before, after, _numbering_with_context(edited)),
        ("added", after, before, _numbering_with_context(original)),
    ):
        known: dict[str, list[Figure]] = {}
        for figure in other:
            known.setdefault(figure.text, []).append(figure)
        seen: set[str] = set()
        for figure in source:
            found = _compare_figure(level, figure, known.get(figure.text, []), numbering)
            if found and found.text not in seen:
                seen.add(found.text)
                yield found


def _compare_figure(
    level: str, figure: Figure, same: list[Figure], numbering: dict[str, list[frozenset[str]]]
) -> Optional[Difference]:
    """A missing number or another unit is a lost fact. A known number in new surroundings deserves a look."""
    change = "gone" if level == "lost" else "new"
    if not same:
        if (
            figure.numbers_row
            and figure.text in numbering
            and (not figure.context or any(_share_a_word(figure.context, ctx) for ctx in numbering[figure.text]))
        ):
            return None
        if figure.reference:
            return Difference("look", "reference", f"{figure.text} is {change}", figure.line)
        return Difference(level, "figure", figure.text, figure.line)
    if figure.unit:
        # A unitless twin with shared (or empty table-cell) context satisfies the unit when no
        # twin in the same context carries a conflicting unit; an unrelated number (e.g. a date) does not.
        conflicting_here = any(
            twin.unit and twin.unit != figure.unit and figure.context and _share_a_word(figure.context, twin.context)
            for twin in same
        )
        matched_unit = any(
            twin.unit == figure.unit
            or (
                not twin.unit
                and not conflicting_here
                and (not figure.context or not twin.context or _share_a_word(figure.context, twin.context))
            )
            for twin in same
        )
        if not matched_unit:
            return Difference(level, "figure", f"{figure.text} {figure.unit}", figure.line)
    if figure.context and not any(_share_a_word(figure.context, twin.context) for twin in same):
        return Difference("look", "figure", f"{figure.excerpt} is {change}", figure.line)
    if figure.approximate and not any(twin.approximate for twin in same):
        change = "exact" if level == "lost" else "approximate"
        return Difference("look", "figure", f"{figure.excerpt} is now {change}", figure.line)
    return None


def _lost_conditions(original: Document, edited: Document) -> Iterator[Difference]:
    kept = [_condition(edited, match) for match in CONDITION.finditer(edited.prose)]
    for match in CONDITION.finditer(original.prose):
        word, context = _condition(original, match)
        if not any(word == other and (not context or _share_a_word(context, words)) for other, words in kept):
            phrase = " ".join(original.readable(match.start(), match.end()).split()[:5])
            yield Difference("look", "condition", f"{phrase} is gone", original.line_of(match.start()))


def _condition(document: Document, match: re.Match[str]) -> tuple[str, frozenset[str]]:
    rest = document.readable(match.start("rest"), match.end("rest"))
    return match["word"].casefold(), _stems(LETTERS.findall(rest))


def _metadata(document: Document) -> list[Item]:
    lines = document.prose.split("\n")
    items: list[Item] = []
    for match in METADATA.finditer(document.prose):
        line_no = document.line_of(match.start())
        # Skip 2-column table header rows (immediately followed by a |---| separator row).
        if "|" in match.group(0) and line_no < len(lines) and TABLE_SEPARATOR.match(lines[line_no]):
            continue
        value = document.readable(match.start("value"), match.end("value"))
        items.append(Item(f"{match['key'].capitalize()}: {_squeeze(re.sub(r'[*_|`]', ' ', value))}", line_no))
    for match in STATUS_SECTION.finditer(document.prose):
        value = document.readable(match.start("value"), match.end("value"))
        items.append(Item(f"Status: {_squeeze(re.sub(r'[*_`]', '', value))}", document.line_of(match.start("value"))))
    return items


def _names(original: Document, edited: Document) -> Iterator[Difference]:
    """Compare names by their beginning, because Polish inflects them: Kafka, Kafki, Kafkę."""
    for level, source, other in (("lost", original, edited), ("added", edited, original)):
        text = " " + " ".join(re.findall(r"\w+", other.raw)).casefold() + " "
        cells = [Item(m["name"], source.line_of(m.start("name"))) for m in CELL_NAME.finditer(source.prose)]
        seen: set[str] = set()
        currency_symbols = {"usd": "$", "eur": "€", "gbp": "£"}
        for item in [*_matches(NAME, source), *cells]:
            for name in re.findall(r"\w+", item.text):
                word = name.casefold()
                whole = len(word) <= 4 or any(letter.isdigit() for letter in word)
                stem = f"{word} " if whole else word[: max(4, len(word) - 3)]
                if (
                    stem in seen
                    or f" {stem}" in text
                    or word.startswith("xxx")
                    or (word in currency_symbols and currency_symbols[word] in other.raw)
                ):
                    continue
                seen.add(stem)
                yield Difference("look", "name", f"{name} is {'gone' if level == 'lost' else 'new'}", item.line)


def _counted(kind: str, pattern: re.Pattern[str], original: Document, edited: Document) -> Iterator[Difference]:
    before_items = _matches(pattern, original)
    after_items = _matches(pattern, edited)
    before = Counter(item.text for item in before_items)
    after = Counter(item.text for item in after_items)
    for text in sorted(before.keys() | after.keys()):
        if before[text] != after[text]:
            pool = before_items if before[text] else after_items
            line = next(item.line for item in pool if item.text == text)
            yield Difference("look", kind, f"{text} {before[text]} → {after[text]}", line)


def _gone(kind: str, items: list[Item], edited: Document) -> Iterator[Difference]:
    text = _plain(edited.raw if kind == "comment" else edited.readable(0, len(edited.raw)))
    for item in items:
        if _plain(item.text).strip('„”“"«»') not in text:
            yield Difference("look", kind, f"{_squeeze(item.text)} is gone", item.line)


# --------------------------------------------------------------------------
# Command line
# --------------------------------------------------------------------------


def read_document(name: str) -> Document:
    try:
        text = sys.stdin.read() if name == "-" else Path(name).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as error:
        raise CannotRun(f"cannot read {name}: {error}") from error
    return Document(text)


class CannotRun(Exception):
    """The command could not run."""


def run_check(args: argparse.Namespace) -> int:
    if args.files.count("-") > 1:
        raise CannotRun("standard input (-) can only be read once")
    reports = []
    for name in args.files:
        document = read_document(name)
        language = args.lang or detect_language(document.prose)
        reports.append((name, language, document.words, find_signals(document, language)))
    if args.json:
        print(
            json.dumps(
                [
                    {
                        "file": name,
                        "language": language,
                        "words": words,
                        "signals": [vars(signal) for signal in signals],
                    }
                    for name, language, words, signals in reports
                ],
                ensure_ascii=False,
                indent=2,
            )
        )
    else:
        for name, language, words, signals in reports:
            print(f"{name}: {language}, {words} words, {len(signals)} signal{'' if len(signals) == 1 else 's'}")
            for signal in signals:
                print(f"  {signal.name:12}{signal.kind:10}{_describe(signal)}")
        if any(signals for *_, signals in reports):
            print("A signal is a place to look, not a verdict. The project's own conventions come first.")
    return 1 if any(signals for *_, signals in reports) else 0


def _describe(signal: Signal, most: int = 10) -> str:
    text = f' "{signal.text}"' if signal.text else ""
    rate = "" if signal.value is None else f" {signal.value:g}{signal.unit}, people up to {signal.limit:g}"
    lines = ", ".join(map(str, signal.lines[:most])) + (", …" if len(signal.lines) > most else "")
    return f"{signal.what}:{text}{rate} (line{'' if len(signal.lines) == 1 else 's'} {lines})"


def run_compare(args: argparse.Namespace) -> int:
    if args.original == "-" and args.edited == "-":
        raise CannotRun("standard input (-) can only be read once")
    original, edited = read_document(args.original), read_document(args.edited)
    differences = compare_documents(original, edited)
    facts = [item for item in differences if item.level != "look"]
    if args.json:
        print(
            json.dumps(
                {
                    "words": {"original": original.words, "edited": edited.words},
                    "facts_kept": not facts,
                    "differences": [vars(item) for item in differences],
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return 1 if facts else 0
    change = 100 * (edited.words - original.words) / max(original.words, 1)
    print(f"{original.words} → {edited.words} words ({change:+.0f}%)")
    for item in facts:
        side = "edited" if item.level == "added" else "original"
        print(f"  {item.level.upper():6}{item.kind:17}{_shorten(item.text)} ({side}, line {item.line})")
    looks: dict[str, list[str]] = {}
    for item in differences:
        if item.level == "look":
            looks.setdefault(item.kind, []).append(f"{_shorten(item.text)} (line {item.line})")
    for kind, texts in looks.items():
        print(f"  LOOK  {kind:17}{'; '.join(texts)}")
    if facts:
        differ = "1 fact differs" if len(facts) == 1 else f"{len(facts)} facts differ"
        print(f"{differ}. Restore each one, or say in your report why the reader can do without it.")
    else:
        print("Code, links, figures and metadata are all there.")
    if looks:
        print("Read both texts at each LOOK line. The meaning may have changed.")
    if "condition" in looks:
        print('A lost condition is rarely a false alarm: "not even on request" doesn\'t mean "also on request".')
    return 1 if facts else 0


def _shorten(text: str, most: int = 100) -> str:
    text = _squeeze(text)
    return text if len(text) <= most else text[: most - 1] + "…"


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    check = commands.add_parser("check", help="list signals with line numbers")
    check.add_argument("files", nargs="+", metavar="FILE", help="Markdown file, or - for standard input")
    check.add_argument("--lang", choices=("pl", "en"), help="skip language detection")
    check.add_argument("--json", action="store_true", help="print JSON")
    check.set_defaults(run=run_check)
    compare = commands.add_parser("compare", help="show facts that an edit lost or added")
    compare.add_argument("original", metavar="ORIGINAL", help="the text before the edit, or - for standard input")
    compare.add_argument("edited", metavar="EDITED", help="the text after the edit")
    compare.add_argument("--json", action="store_true", help="print JSON")
    compare.set_defaults(run=run_compare)
    args = parser.parse_args(argv)
    for stream in (sys.stdin, sys.stdout, sys.stderr):  # Windows may default to a code page without "→"
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    try:
        return int(args.run(args))
    except CannotRun as error:
        print(f"odslopuj: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
