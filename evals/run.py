#!/usr/bin/env python3
"""Run the skill in a real agent on made-up documents and check the results.

    python3 evals/run.py --agent claude --model claude-haiku-5-5
    python3 evals/run.py --agent codex --model gpt-6-luna --case pl-readme --runs 3
    python3 evals/run.py --agent claude --model claude-haiku-5-5 --without-skill

Each run is a real model call on your account. Edited documents, replies and
transcripts land in evals/results/, which git ignores.
"""

from __future__ import annotations

import argparse
import difflib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

EVALS = Path(__file__).resolve().parent
SKILL = EVALS.parent / "skills" / "odslopuj"
sys.path.insert(0, str(SKILL / "scripts"))

import odslopuj  # noqa: E402

CLAUDE_TOOLS = "Read,Edit,Write,Glob,Grep,Skill,Bash(python3 *),Bash(cp *),Bash(mkdir *),Bash(mktemp *),Bash(ls *),Bash(cat *),Bash(wc *),Bash(diff *),Bash(git diff *),Bash(git status *)"
SKILL_FOLDERS = {"claude": ".claude/skills", "codex": ".agents/skills"}


@dataclass
class Outcome:
    case: str
    run: int
    failures: list[str] = field(default_factory=list)
    words: str = ""
    skill_used: bool = False
    seconds: int = 0


def command(args: argparse.Namespace, workspace: Path, scratch: Path, prompt: str) -> list[str]:
    if args.agent == "claude":
        # Only project settings load, so personal instructions don't change the result.
        effort = ["--effort", args.effort] if args.effort else []
        return ["claude", "-p", prompt, "--model", args.model, *effort, "--setting-sources", "project",
                "--permission-mode", "acceptEdits", "--allowedTools", CLAUDE_TOOLS, "--add-dir", str(scratch),
                "--no-session-persistence", "--output-format", "stream-json", "--verbose"]  # fmt: skip
    effort = ["-c", f"model_reasoning_effort={args.effort}"] if args.effort else []
    return ["codex", "exec", "--ephemeral", "--ignore-user-config", *effort, "-s", "workspace-write",
            "-C", str(workspace), "-m", args.model, "--json", prompt]  # fmt: skip


def last_message(agent: str, transcript: str) -> str:
    reply = ""
    for line in transcript.splitlines():
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        if agent == "claude" and event.get("type") == "result":
            reply = event.get("result") or ""
        if agent == "codex" and event.get("item", {}).get("type") == "agent_message":
            reply = event["item"].get("text", "")
    return reply


def run_case(folder: Path, number: int, args: argparse.Namespace, results: Path) -> Outcome:
    case = json.loads((folder / "case.json").read_text(encoding="utf-8"))
    outcome = Outcome(folder.name, number)
    with tempfile.TemporaryDirectory(prefix="odslopuj-eval-") as temporary:
        workspace, scratch = Path(temporary, "workspace"), Path(temporary, "scratch")
        scratch.mkdir()
        shutil.copytree(folder / "workspace", workspace)
        if not args.without_skill:
            shutil.copytree(SKILL, workspace / SKILL_FOLDERS[args.agent] / "odslopuj")
        for step in (
            ["init", "-q"],
            ["add", "."],
            ["-c", "user.name=eval", "-c", "user.email=eval@localhost", "commit", "-qm", "start"],
        ):
            subprocess.run(["git", *step], cwd=workspace, check=True)
        document = workspace / case["document"]
        original = document.read_text(encoding="utf-8") if document.exists() else None
        started = time.monotonic()
        try:
            process = subprocess.run(
                command(args, workspace, scratch, case["prompt"]),
                cwd=workspace, env={**os.environ, "TMPDIR": str(scratch)}, stdin=subprocess.DEVNULL,
                capture_output=True, text=True, timeout=args.timeout,
            )  # fmt: skip
            transcript = process.stdout
            if process.returncode:
                outcome.failures.append(f"agent exited with {process.returncode}: {process.stderr.strip()[-200:]}")
        except subprocess.TimeoutExpired as error:
            transcript = (error.stdout or b"").decode("utf-8", "replace")
            outcome.failures.append(f"agent timed out after {args.timeout} s")
        outcome.seconds = round(time.monotonic() - started)
        outcome.skill_used = bool(re.search(r"odslopuj(?:/SKILL\.md|\")", transcript))
        reply = last_message(args.agent, transcript)
        edited = document.read_text(encoding="utf-8") if document.exists() else None
        changed = subprocess.run(
            ["git", "status", "--porcelain", "-uall"], cwd=workspace, capture_output=True, text=True
        ).stdout
        outcome.failures += judge(case, original, edited, reply, changed)
        if edited is not None:
            before = odslopuj.Document(original or "").words
            outcome.words = f"{before} → {odslopuj.Document(edited).words}"
        save(results / f"{folder.name}-{number}", original, edited, reply, transcript)
    return outcome


def judge(case: dict[str, Any], original: Optional[str], edited: Optional[str], reply: str, changed: str) -> list[str]:
    expect, failures = case["expect"], []
    if edited is None:
        return ["the document doesn't exist"]
    others = [line[3:] for line in changed.splitlines() if line[3:].strip('"') != case["document"]]
    if others:
        failures.append(f"changed other files: {', '.join(others)}")
    if expect.get("unchanged") and edited != original:
        failures.append("the file changed")
    source = original if original is not None else case["prompt"]
    differences = odslopuj.compare_documents(odslopuj.Document(source), odslopuj.Document(edited))
    if expect.get("facts_kept"):
        allowed = {"lost": expect.get("may_lose", []), "added": expect.get("may_add", [])}
        failures += [
            f"{d.level} {d.kind}: {d.text[:80]}"
            for d in differences
            if d.level != "look" and d.text not in allowed[d.level]
        ]
    if expect.get("nothing_added"):  # the request is the only source, so new figures, code and names are inventions
        invented = [d for d in differences if d.level == "added" and d.kind in ("figure", "link", "code", "code block")]
        invented += [d for d in differences if d.kind == "name" and d.text.endswith("is new")]
        failures += [
            f"invented {d.kind}: {d.text}" for d in invented if d.text.split()[0] not in expect.get("may_add", [])
        ]
    words = odslopuj.Document(edited).words
    if "words" in expect:
        low, high = expect["words"]
        ratio = words / max(odslopuj.Document(source).words, 1)
        if not low <= ratio <= high:
            failures.append(f"length is {ratio:.0%} of the original, expected {low:.0%}–{high:.0%}")
    if words > expect.get("max_words", words):
        failures.append(f"{words} words, expected at most {expect['max_words']}")
    if "similarity" in expect:
        similarity = difflib.SequenceMatcher(None, source.split(), edited.split(), autojunk=False).ratio()
        if similarity < expect["similarity"]:
            failures.append(f"similarity {similarity:.2f}, expected at least {expect['similarity']}")
    language = odslopuj.detect_language(odslopuj.Document(source).prose)
    for name in expect.get("fewer", []):
        before, after = count(source, name, language), count(edited, name, language)
        if after > before / 2:
            failures.append(f"{name} went from {before} to {after}, expected at most half")
    for name, text, wanted in (("contains", edited, True), ("lacks", edited, False), ("reply_contains", reply, True)):
        for pattern in expect.get(name, []):
            if matches(pattern, text) != wanted:
                failures.append(f"{'missing' if wanted else 'still there'}: {pattern}")
    return failures


def matches(pattern: str, text: str) -> bool:
    """Search the text as it is and in one line, because an edit can break a line inside the phrase."""
    versions = (text, " ".join(text.split()))
    return any(re.search(pattern, version, re.IGNORECASE | re.MULTILINE) for version in versions)


def count(text: str, name: str, language: str) -> int:
    return len(odslopuj.rate_offsets(odslopuj.Document(text), name, language))


def save(folder: Path, original: Optional[str], edited: Optional[str], reply: str, transcript: str) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    for name, text in (
        ("before.md", original),
        ("after.md", edited),
        ("reply.md", reply),
        ("transcript.jsonl", transcript),
    ):
        if text is not None:
            (folder / name).write_text(text, encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--agent", choices=sorted(SKILL_FOLDERS), required=True)
    parser.add_argument("--model", required=True)
    parser.add_argument("--effort", help="reasoning effort, when the model has the setting")
    parser.add_argument("--case", action="append", help="run only this case (repeatable)")
    parser.add_argument("--runs", type=int, default=1, help="runs per case (default: 1)")
    parser.add_argument("--jobs", type=int, default=2, help="runs at the same time (default: 2)")
    parser.add_argument("--timeout", type=int, default=600, help="seconds per run (default: 600)")
    parser.add_argument("--without-skill", action="store_true", help="baseline: the same request without the skill")
    args = parser.parse_args()
    folders = sorted(path.parent for path in (EVALS / "cases").glob("*/case.json"))
    if args.case:
        folders = [folder for folder in folders if folder.name in args.case]
        if len(folders) != len(set(args.case)):
            parser.error("unknown case")
    arm = "without" if args.without_skill else "with"
    results = EVALS / "results" / f"{time.strftime('%Y%m%d-%H%M%S')}-{args.agent}-{args.model}-{arm}-skill"
    jobs = [(folder, number) for folder in folders for number in range(1, args.runs + 1)]
    with ThreadPoolExecutor(args.jobs) as pool:
        outcomes = list(pool.map(lambda job: run_case(*job, args, results), jobs))
    for outcome in outcomes:
        used = "" if args.without_skill else ("skill used" if outcome.skill_used else "SKILL NOT USED")
        print(
            f"{'FAIL' if outcome.failures else 'pass'}  {outcome.case:26}{outcome.words:14}{outcome.seconds:>4} s  {used}"
        )
        for failure in outcome.failures:
            print(f"        {failure}")
    passed = sum(not outcome.failures for outcome in outcomes)
    print(f"{passed} of {len(outcomes)} runs passed. Results: {results}")
    results.mkdir(parents=True, exist_ok=True)
    (results / "results.json").write_text(
        json.dumps([vars(o) for o in outcomes], ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return 0 if passed == len(outcomes) else 1


if __name__ == "__main__":
    sys.exit(main())
