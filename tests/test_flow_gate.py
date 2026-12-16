"""Synthetic Claude hook events. Native dispatch requires separate observation."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


class FlowGate(unittest.TestCase):
    def setUp(self):
        home = tempfile.TemporaryDirectory()
        self.addCleanup(home.cleanup)
        self.home = Path(home.name)

    def event(self, expected=0, **fields):
        data = dict(session_id="session", cwd="/project", hook_event_name="PreToolUse",
                    tool_name="Skill", tool_input={"skill": "flow-03-dev"})
        data.update(fields)
        result = subprocess.run(
            [sys.executable, ".claude-isolated/hooks/flow-gate.py"],
            input=json.dumps(data), text=True, capture_output=True,
            env=dict(os.environ, CLAUDE_CONFIG_DIR=str(self.home)))
        self.assertEqual(expected, result.returncode, result.stderr)

    def prompt(self, text="/flow-02-review private-text", **fields):
        self.event(hook_event_name="UserPromptSubmit", prompt=text, **fields)

    def test_request(self):
        self.prompt()
        self.event(tool_input={"skill": "flow-02-review"})
        self.event(tool_name="Read")
        self.event(tool_name="Bash", tool_input={"command": "/flow-03-dev"})
        self.event(session_id="other")
        self.event(2)
        for file in self.home.rglob("*"):
            if file.is_file():
                self.assertNotIn("private-text", file.read_text())
                self.assertEqual(file.stat().st_mode & 0o077, 0)

    def test_replacement(self):
        for text in ['"/flow-02-review"', "example /flow-02-review", "yes",
                     "/flow-02-review-more", "/flow-03-dev"]:
            self.prompt()
            self.prompt(text)
            self.event()

    def test_scope(self):
        self.prompt(topic="a")
        self.event(topic="b")
        self.event(topic="a")
        self.prompt()
        self.event(cwd="/elsewhere")
        self.prompt(cwd="/elsewhere")
        self.event()


if __name__ == "__main__":
    unittest.main()
