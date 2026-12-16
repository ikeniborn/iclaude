#!/usr/bin/env python3
"""Reject observable stage mismatches. The parent still checks all entry gates."""
import hashlib
import json
import os
from pathlib import Path
import re
import sys

STAGES = {"flow-01-task", "flow-02-review", "flow-03-dev", "flow-04-dev-test",
          "flow-05-prod", "flow-06-prod-test", "flow-07-done"}


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest() if value else None


def main(event):
    home = os.getenv("CLAUDE_CONFIG_DIR")
    session = digest(event.get("session_id"))
    if not home or not session:
        return 0
    state = Path(home) / "state" / "flow" / session
    cwd = digest(event.get("cwd"))
    topic = digest(event.get("topic"))
    kind = event.get("hook_event_name")
    if kind == "UserPromptSubmit":
        state.unlink(missing_ok=True)
        # Free-form text can be a question. Leave it to the parent.
        words = event.get("prompt", "").split()
        if len(words) > 2:
            return 0
        if len(words) == 2 and words[1] != event.get("topic"):
            if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)+", words[1]):
                return 0
        if cwd and words and words[0].startswith("/") and words[0][1:] in STAGES:
            state.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            with state.open("x") as stream:
                json.dump([cwd, topic, words[0][1:]], stream)
        return 0
    if kind != "PreToolUse" or event.get("tool_name") != "Skill":
        return 0
    target = event.get("tool_input", {}).get("skill")
    if not state.exists():
        return 0
    project, previous, requested = json.loads(state.read_text())
    if cwd != project or (topic and previous and topic != previous):
        state.unlink(missing_ok=True)
    elif target in STAGES and target != requested:
        print(f"Запрошен /{requested}. Вызов /{target} заблокирован.", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    os.umask(0o077)
    sys.exit(main(json.load(sys.stdin)))
