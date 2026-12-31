"""Tests that keep the repository consistent: metadata, versions, links, sizes and our own advice."""

from __future__ import annotations

import ast
import json
import re
import runpy
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKILL = ROOT / "skills" / "odslopuj"
sys.path.insert(0, str(SKILL / "scripts"))

import odslopuj  # noqa: E402

# Generated or downloaded files, and the samples that are sloppy on purpose.
SKIPPED = {".git", ".venv", "corpora", "results", "cases"}
DOCUMENTS = sorted(path for path in ROOT.rglob("*.md") if not SKIPPED & set(path.relative_to(ROOT).parts))


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def front_matter(path: Path) -> dict[str, str]:
    """Read the simple YAML that SKILL.md uses: top-level keys, one folded text and one nested map."""
    block = re.match(r"---\n(.*?)\n---\n", read(path), re.DOTALL)
    assert block, f"{path} has no front matter"
    fields: dict[str, str] = {}
    key = ""
    for line in block[1].splitlines():
        if match := re.match(r"([a-z-]+):\s*(.*)", line):
            key = match[1]
            fields[key] = "" if match[2] == ">-" else match[2]
        else:
            fields[key] = f"{fields[key]} {line.strip()}".strip()
    return fields


class Skill(unittest.TestCase):
    """The limits come from https://agentskills.io/specification."""

    def setUp(self) -> None:
        self.fields = front_matter(SKILL / "SKILL.md")

    def test_front_matter_follows_the_specification(self) -> None:
        allowed = {"name", "description", "license", "compatibility", "metadata", "allowed-tools"}
        self.assertLessEqual(set(self.fields), allowed)
        self.assertEqual(self.fields["name"], SKILL.name)
        self.assertRegex(self.fields["name"], r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
        self.assertTrue(0 < len(self.fields["description"]) <= 1024, len(self.fields["description"]))
        self.assertLessEqual(len(self.fields["compatibility"]), 500)

    def test_agents_read_a_limited_number_of_words(self) -> None:
        self.assertLessEqual(len(read(SKILL / "SKILL.md").split()), 1800)
        for path in (SKILL / "references").glob("*.md"):
            with self.subTest(path.name):
                self.assertLessEqual(len(read(path).split()), 950)

    def test_skill_file_mentions_each_reference(self) -> None:
        for path in (SKILL / "references").glob("*.md"):
            self.assertIn(f"references/{path.name}", read(SKILL / "SKILL.md"))

    def test_only_expected_files_ship(self) -> None:
        shipped = {str(p.relative_to(SKILL)) for p in SKILL.rglob("*") if p.is_file() and "__pycache__" not in p.parts}
        references = {f"references/{name}.md" for name in ("adr", "en", "other-docs", "pl")}
        self.assertEqual(shipped, {"SKILL.md", "scripts/odslopuj.py", "scripts/post_write_hook.py", *references})

    def test_script_uses_only_the_standard_library(self) -> None:
        allowed = {
            "__future__",
            "argparse",
            "bisect",
            "collections",
            "dataclasses",
            "json",
            "pathlib",
            "re",
            "subprocess",
            "sys",
            "typing",
        }
        for path in (SKILL / "scripts").rglob("*.py"):
            with self.subTest(path.name):
                tree = ast.parse(read(path))
                imported: set[str] = set()
                for node in ast.walk(tree):
                    if isinstance(node, ast.Import):
                        imported.update(alias.name.split(".")[0] for alias in node.names)
                    elif isinstance(node, ast.ImportFrom) and node.module:
                        imported.add(node.module.split(".")[0])
                self.assertLessEqual(imported, allowed)


class Package(unittest.TestCase):
    def test_versions_match(self) -> None:
        plugin = json.loads(read(ROOT / ".claude-plugin" / "plugin.json"))
        changelog = re.search(r"^## (\d+\.\d+\.\d+)", read(ROOT / "CHANGELOG.md"), re.MULTILINE)
        assert changelog
        skill = re.search(r'version: "(.+?)"', front_matter(SKILL / "SKILL.md")["metadata"])
        assert skill
        self.assertEqual({plugin["version"], changelog[1], skill[1]}, {plugin["version"]})

    def test_marketplace_offers_the_plugin(self) -> None:
        plugin = json.loads(read(ROOT / ".claude-plugin" / "plugin.json"))
        marketplace = json.loads(read(ROOT / ".claude-plugin" / "marketplace.json"))
        self.assertEqual([entry["name"] for entry in marketplace["plugins"]], [plugin["name"]])


class Documentation(unittest.TestCase):
    def test_relative_links_work(self) -> None:
        for path in DOCUMENTS:
            for link in odslopuj.Document(read(path)).links:
                if re.match(r"[a-z]+:|#", link.text):
                    continue
                with self.subTest(f"{path.relative_to(ROOT)}:{link.line}", link=link.text):
                    self.assertTrue((path.parent / link.text.split("#")[0]).exists())

    def test_both_readmes_have_the_same_structure(self) -> None:
        def shape(document: odslopuj.Document) -> dict[str, object]:
            return {
                "heading levels": [len(match["marks"]) for match in odslopuj.HEADING.finditer(document.prose)],
                "code blocks": len(document.code_blocks),
                "table rows": len(re.findall(r"^\|", document.prose, re.MULTILINE)),
                "links": {link.text for link in document.links} - {"README.md", "README.pl.md"},
            }

        english, polish = (odslopuj.Document(read(ROOT / name)) for name in ("README.md", "README.pl.md"))
        self.assertEqual(shape(english), shape(polish))

    def test_sample_output_in_the_readmes_is_real(self) -> None:
        name = "docs/adr/0009-thumbnail-retries.md"
        with tempfile.TemporaryDirectory() as folder:
            shutil.copytree(ROOT / "evals" / "cases" / "en-adr-armor" / "workspace", folder, dirs_exist_ok=True)
            document = Path(folder, name)
            original = read(document)
            edited = re.sub(r"answers 503\s+or the connection times out", "fails", original)
            edited = edited.replace("## Evidence\n\n", "")
            check = self.run_script(folder, "check", name)
            document.write_text(edited, encoding="utf-8")
            compare = self.run_script(folder, "compare", "-", name, text=original)
        for readme in ("README.md", "README.pl.md"):
            blocks = [block.text for block in odslopuj.Document(read(ROOT / readme)).code_blocks]
            for output in (check, compare):
                self.assertIn(f"```text\n{output}```", blocks)

    def run_script(self, folder: str, *args: str, text: str = "") -> str:
        command = [sys.executable, str(SKILL / "scripts" / "odslopuj.py"), *args]
        return subprocess.run(
            command, cwd=folder, input=text, capture_output=True, encoding="utf-8", check=False
        ).stdout

    def test_we_follow_our_own_advice(self) -> None:
        # Instructions for agents are step-by-step lists, so the share of list items says nothing there.
        # Quotations show slop on purpose.
        for path in DOCUMENTS:
            document = odslopuj.Document(re.sub(r"^>.*$", "", read(path), flags=re.MULTILINE))
            found = odslopuj.find_signals(document, odslopuj.detect_language(document.prose))
            with self.subTest(str(path.relative_to(ROOT))):
                self.assertEqual([signal for signal in found if signal.name != "lists"], [])


class Evals(unittest.TestCase):
    EXPECTATIONS = frozenset(
        {"unchanged", "facts_kept", "may_lose", "may_add", "nothing_added", "words", "max_words", "similarity"}
        | {"fewer", "contains", "lacks", "reply_contains"}
    )

    def test_cases_are_complete(self) -> None:
        folders = sorted(path for path in (ROOT / "evals" / "cases").glob("*") if path.is_dir())
        self.assertTrue(folders)
        for folder in folders:
            with self.subTest(folder.name):
                case = json.loads(read(folder / "case.json"))
                self.assertEqual(set(case), {"about", "prompt", "document", "expect"})
                self.assertLessEqual(set(case["expect"]), self.EXPECTATIONS)
                self.assertLessEqual(set(case["expect"].get("fewer", [])), set(odslopuj.RATES))
                document = folder / "workspace" / case["document"]
                self.assertEqual(document.exists(), not case["expect"].get("nothing_added"))
                for key in ("contains", "lacks", "reply_contains"):
                    for pattern in case["expect"].get(key, []):
                        re.compile(pattern, re.IGNORECASE | re.MULTILINE)
                if document.exists():
                    source = read(document)
                    for pattern in case["expect"].get("contains", []):
                        if "|" not in pattern:  # a pattern with alternatives also describes rewordings
                            self.assertRegex(source, re.compile(pattern, re.IGNORECASE | re.MULTILINE))
                    for pattern in case["expect"].get("lacks", []):
                        self.assertRegex(source, re.compile(pattern, re.IGNORECASE | re.MULTILINE))

    def test_expected_phrase_can_continue_on_the_next_line(self) -> None:
        judge = runpy.run_path(str(ROOT / "evals" / "run.py"))["judge"]
        case = {"document": "a.md", "expect": {"contains": ["same moment"], "lacks": ["exactly the"]}}
        self.assertEqual(judge(case, "", "at the same\n  moment", "", ""), [])
        self.assertEqual(
            judge(case, "", "at exactly\n  the time", "", ""), ["missing: same moment", "still there: exactly the"]
        )


if __name__ == "__main__":
    unittest.main()
