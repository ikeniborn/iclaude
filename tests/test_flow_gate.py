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

    def test_question_does_not_select_stage(self):
        self.prompt("/flow-02-review — это пример, что делает команда?")
        self.event()

    def test_scope_change_via_other_skill(self):
        self.prompt("/flow-02-review")
        self.event(cwd="/other", tool_input={"skill": "other"})
        self.event()

    def test_single_word_topic(self):
        self.prompt("/flow-02-review billing", topic="billing")
        self.event(2, topic="billing")
        self.prompt("/flow-02-review example", topic="billing")
        self.event(topic="billing")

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
                     "/flow-02-review-more", "/flow-03-dev", "/flow-07-done"]:
            self.prompt()
            self.prompt(text)
            self.event()

    def test_five_stage_prod_and_audit(self):
        self.prompt("/flow-04-prod")
        self.event(tool_input={"skill": "flow-04-prod"})
        self.event(2, tool_input={"skill": "flow-05-audit"})

    def test_stage_00_research_gate(self):
        self.prompt("/flow-00-research")
        self.event(tool_input={"skill": "flow-00-research"})
        for other in ("flow-01-task", "flow-02-review", "flow-03-dev", "flow-04-prod", "flow-05-audit"):
            self.event(2, tool_input={"skill": other})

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
