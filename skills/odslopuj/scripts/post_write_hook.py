"""Pass Markdown checker findings to Claude Code after a successful write or edit."""

import json
import subprocess
import sys
from pathlib import Path


def main() -> None:
    if sys.stdin.isatty():
        return
    try:
        event = json.load(sys.stdin.buffer)
    except (ValueError, RecursionError):
        return
    if not isinstance(event, dict) or event.get("hook_event_name") != "PostToolUse":
        return
    if event.get("tool_name") not in ("Write", "Edit", "MultiEdit"):
        return

    response = event.get("tool_response")
    if not isinstance(response, dict) or any(
        source.get(field) for source in (event, response) for field in ("is_error", "error")
    ):
        return
    tool_input = event.get("tool_input")
    filename = tool_input.get("file_path") if isinstance(tool_input, dict) else None
    if not isinstance(filename, str):
        return
    path = Path(filename)
    if path.suffix.lower() not in (".md", ".markdown"):
        return
    if not path.is_absolute():
        cwd = event.get("cwd")
        if not isinstance(cwd, str) or not Path(cwd).is_absolute():
            return
        path = Path(cwd) / path

    try:
        if not path.is_file():
            return
        checker = Path(__file__).resolve().with_name("odslopuj.py")
        result = subprocess.run(
            [sys.executable, str(checker), "check", str(path)],
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            timeout=5,
            check=False,
        )
    except subprocess.TimeoutExpired:
        print(f"odslopuj hook: check timed out for {str(path)!r}", file=sys.stderr)
        return
    except OSError as error:
        print(f"odslopuj hook: could not check {str(path)!r}: {error.strerror}", file=sys.stderr)
        return

    if result.returncode == 1 and result.stdout.strip():
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": result.stdout}}))
    elif result.returncode != 0:
        print(f"odslopuj hook: check exited with {result.returncode} for {str(path)!r}", file=sys.stderr)


if __name__ == "__main__":
    main()
