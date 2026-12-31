"""Exercise the hook as a command with Claude Code payloads and the real checker."""

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HOOK = Path(__file__).resolve().parents[1] / "skills" / "odslopuj" / "scripts" / "post_write_hook.py"
PLACEHOLDER = "The cabinet label is TBD.\n"


class PostWriteHookTest(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.workdir = Path(folder.name)

    def write(self, name: str, content: str = PLACEHOLDER) -> Path:
        path = self.workdir / name
        path.write_text(content, encoding="utf-8")
        return path

    def run_hook(self, data: str, hook: Path = HOOK) -> subprocess.CompletedProcess:
        result = subprocess.run(
            [sys.executable, str(hook)], input=data, capture_output=True, encoding="utf-8", timeout=10, check=False
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        return result

    def payload(self, path: Path, tool: str = "Edit") -> dict:
        edit = {"old_string": "The cabinet label is oak.", "new_string": PLACEHOLDER.strip()}
        changes = {
            "Write": {"content": PLACEHOLDER},
            "Edit": edit,
            "MultiEdit": {"edits": [edit]},
        }
        return {
            "cwd": str(self.workdir),
            "hook_event_name": "PostToolUse",
            "tool_name": tool,
            "tool_input": {"file_path": str(path), **changes.get(tool, {})},
            "tool_response": {"filePath": str(path), "type": "create" if tool == "Write" else "update"},
        }

    def assert_feedback(self, event: dict, path: Path) -> None:
        result = self.run_hook(json.dumps(event))
        self.assertEqual(result.stderr, "")
        output = json.loads(result.stdout)
        self.assertEqual(set(output), {"hookSpecificOutput"})
        feedback = output["hookSpecificOutput"]
        self.assertEqual(feedback["hookEventName"], "PostToolUse")
        self.assertIn(str(path), feedback["additionalContext"])
        self.assertIn("placeholder", feedback["additionalContext"])
        self.assertIn("TBD", feedback["additionalContext"])

    def assert_ignored(self, event: dict) -> None:
        result = self.run_hook(json.dumps(event))
        self.assertEqual((result.stdout, result.stderr), ("", ""))

    def test_write_edit_and_multiedit_provide_findings_without_changing_the_file(self) -> None:
        path = self.write("cabinet.md")
        previous = path.read_bytes()
        modified_at = path.stat().st_mtime_ns
        for tool in ("Write", "Edit", "MultiEdit"):
            with self.subTest(tool=tool):
                self.assert_feedback(self.payload(path, tool), path)
                self.assertEqual(path.read_bytes(), previous)
                self.assertEqual(path.stat().st_mtime_ns, modified_at)

    def test_clean_markdown_has_no_feedback(self) -> None:
        self.assert_ignored(self.payload(self.write("cabinet.md", "The cabinet label is oak.\n")))

    def test_ignores_non_markdown_and_unrelated_tools(self) -> None:
        for name in ("cabinet.py", "cabinet.txt"):
            with self.subTest(name=name):
                self.assert_ignored(self.payload(self.write(name)))
        self.assert_ignored(self.payload(self.write("cabinet.md"), "Read"))

    def test_relative_paths_use_event_cwd(self) -> None:
        path = self.write("cabinet.md")
        self.assert_feedback(self.payload(Path(path.name)), path)

    def test_path_with_spaces_quotes_and_unicode_and_uppercase_suffix(self) -> None:
        path = self.write("Szafa 'dębowa' 2.MARKDOWN")
        self.assert_feedback(self.payload(path), path)

    def test_ignores_failed_tools_even_when_the_file_exists(self) -> None:
        path = self.write("cabinet.md")
        for failure in (
            {"tool_response": {"is_error": True}},
            {"tool_response": {"error": "Old text not found"}},
            {"tool_response": "Old text not found"},
            {"error": "Old text not found"},
            {"hook_event_name": "PostToolUseFailure"},
        ):
            with self.subTest(failure=failure):
                self.assert_ignored({**self.payload(path), **failure})

    def test_ignores_missing_or_invalid_paths(self) -> None:
        self.assert_ignored(self.payload(self.workdir / "missing.md"))
        path = self.workdir / "folder.md"
        path.mkdir()
        self.assert_ignored(self.payload(path))
        for tool_input in ({}, {"file_path": 42}, []):
            with self.subTest(tool_input=tool_input):
                self.assert_ignored({**self.payload(path), "tool_input": tool_input})

    def test_ignores_malformed_empty_or_non_object_input(self) -> None:
        for data in ("", "{", "null", "[]"):
            with self.subTest(data=data):
                result = self.run_hook(data)
                self.assertEqual((result.stdout, result.stderr), ("", ""))

    def test_checker_error_only_writes_a_note_to_stderr(self) -> None:
        path = self.workdir / "invalid.md"
        path.write_bytes(b"\xff")
        result = self.run_hook(json.dumps(self.payload(path)))
        self.assertEqual(result.stdout, "")
        self.assertIn("check exited with 2", result.stderr)
        self.assertIn(str(path), result.stderr)

    def test_checker_crash_only_writes_a_note_to_stderr(self) -> None:
        hook = self.workdir / HOOK.name
        shutil.copyfile(HOOK, hook)
        self.write("odslopuj.py", 'raise RuntimeError("checker crashed")\n')
        path = self.write("cabinet.md")
        result = self.run_hook(json.dumps(self.payload(path)), hook=hook)
        self.assertEqual(result.stdout, "")
        self.assertIn("check exited with 1", result.stderr)
        self.assertIn(str(path), result.stderr)
