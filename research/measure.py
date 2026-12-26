#!/usr/bin/env python3
"""Compare how people and models write technical documents.

    python3 research/measure.py fetch     download the human documents at pinned commits
    python3 research/measure.py limits    95th percentile of each rate in human documents
    python3 research/measure.py signals   share of documents in which the checker reports a signal
    python3 research/measure.py words     how much more often models use a phrase than people

Documents live in research/corpora/GROUP/LANGUAGE/, which git ignores. ``fetch``
fills the groups ``people`` and ``control``. Put model-written documents into
``asked`` and ``agents``: research/README.md says how we chose ours.
"""

from __future__ import annotations

import json
import re
import sys
import urllib.parse
import urllib.request
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

RESEARCH = Path(__file__).resolve().parent
CORPORA = RESEARCH / "corpora"
sys.path.insert(0, str(RESEARCH.parent / "skills" / "odslopuj" / "scripts"))

import odslopuj  # noqa: E402

GROUPS = ("people", "control", "asked", "agents")
FEWEST_WORDS = 150


def download(url: str) -> str:
    with urllib.request.urlopen(url, timeout=60) as response:
        return response.read().decode("utf-8", "replace")


def fetch() -> None:
    for group, languages in json.loads((RESEARCH / "corpora.json").read_text(encoding="utf-8")).items():
        for language, sources in languages.items():
            folder = CORPORA / group / language
            folder.mkdir(parents=True, exist_ok=True)
            for source in sources:
                repo, commit = source["repo"], source["commit"]
                tree = json.loads(download(f"https://api.github.com/repos/{repo}/git/trees/{commit}?recursive=1"))[
                    "tree"
                ]
                paths = [
                    node["path"] for node in tree if node["type"] == "blob" and node["path"].startswith(source["path"])
                ]
                paths = [path for path in paths if path.endswith(source.get("name", ".md"))][:: source.get("every", 1)]
                urls = [
                    f"https://raw.githubusercontent.com/{repo}/{commit}/{urllib.parse.quote(path)}" for path in paths
                ]
                with ThreadPoolExecutor(8) as pool:
                    texts = list(pool.map(download, urls))
                if language == "pl":  # skip files that nobody has translated yet
                    kept = [
                        (path, text) for path, text in zip(paths, texts) if len(re.findall("[ąćęłńóśźż]", text)) >= 60
                    ]
                else:
                    kept = list(zip(paths, texts))
                for path, text in kept:
                    (folder / f"{repo}/{path}".replace("/", "_")).write_text(text, encoding="utf-8")
                print(f"{group}/{language}: {len(kept)} documents from {repo}")


def load(group: str, language: str) -> list[odslopuj.Document]:
    files = sorted((CORPORA / group / language).glob("*"))
    documents = [odslopuj.Document(file.read_text(encoding="utf-8", errors="replace")) for file in files]
    return [document for document in documents if document.words >= FEWEST_WORDS]


def limits() -> None:
    for language in ("pl", "en"):
        documents = load("people", language)
        if not documents:
            print(f"No human documents for {language}. Run `python3 research/measure.py fetch` first.", file=sys.stderr)
            sys.exit(1)
        print(
            f"\n{language}: {len(documents)} documents written by people\n\n| Rate | Median | 95th percentile | Limit |\n|---|---|---|---|"
        )
        for name, rate in odslopuj.RATES.items():
            values = sorted(
                1000 * len(odslopuj.rate_offsets(document, name, language)) / document.words for document in documents
            )
            median, high = values[len(values) // 2], values[int(0.95 * len(values))]
            print(f"| {name} | {median:.1f} | {high:.1f} | {rate.limit[language]:g} |")


def signals() -> None:
    names = [*odslopuj.RESIDUE, *odslopuj.RATES, "lists", "long", "repeat"]
    for language in ("pl", "en"):
        groups = {group: documents for group in GROUPS if (documents := load(group, language))}
        found = {
            group: [{s.name for s in odslopuj.find_signals(d, language)} for d in ds] for group, ds in groups.items()
        }
        print(
            f"\n| {language} | "
            + " | ".join(f"{group} ({len(groups[group])})" for group in groups)
            + " |\n|---|"
            + "---|" * len(groups)
        )
        for name in names:
            print(
                f"| {name} | "
                + " | ".join(percent(sum(name in s for s in found[g]), len(found[g])) for g in groups)
                + " |"
            )
        for least in (2, 3):
            print(
                f"| {least} or more | "
                + " | ".join(percent(sum(len(s) >= least for s in found[g]), len(found[g])) for g in groups)
                + " |"
            )


def percent(part: int, whole: int) -> str:
    return f"{100 * part / max(whole, 1):.0f}%"


def words() -> None:
    for language, phrases in json.loads((RESEARCH / "phrases.json").read_text(encoding="utf-8")).items():
        human = load("people", language) + load("control", language)
        groups = {group: load(group, language) for group in ("asked", "agents")}
        print(
            f"\n{language}: per 10,000 words\n\n| Phrase | people | asked | agents | asked/people | agents/people |\n|---|---|---|---|---|---|"
        )
        for label, expression in phrases.items():
            flags = re.MULTILINE if "statement" in label else re.IGNORECASE | re.MULTILINE
            count: Counter[str] = Counter()
            size: dict[str, int] = {}
            for group, documents in {"people": human, **groups}.items():
                size[group] = max(sum(document.words for document in documents), 1)
                count[group] = sum(len(re.findall(expression, document.prose, flags)) for document in documents)
            rates = [f"{1e4 * count[group] / size[group]:.2f}" for group in ("people", "asked", "agents")]
            # Half an occurrence is added on both sides, so a phrase that people never use still gets a ratio.
            base = (count["people"] + 0.5) / size["people"]
            ratios = [f"{(count[group] + 0.5) / size[group] / base:.1f}" for group in ("asked", "agents")]
            print(f"| {label} | " + " | ".join(rates + ratios) + " |")


if __name__ == "__main__":
    commands = {"fetch": fetch, "limits": limits, "signals": signals, "words": words}
    if len(sys.argv) != 2 or sys.argv[1] not in commands:
        sys.exit(__doc__)
    commands[sys.argv[1]]()
