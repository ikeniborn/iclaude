#!/usr/bin/env python3
"""Unit tests for Flow 05-audit permanent local backlog spool in iclaude."""

from __future__ import annotations

import json
import os
import stat
import subprocess
import sys
import tempfile
import unittest

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SPOOL_SCRIPT = os.path.join(
    REPO_ROOT, ".claude-isolated", "skills", "flow-05-audit", "scripts", "backlog_spool.py"
)


def _git(cwd: str, *args: str) -> str:
    proc = subprocess.run(["git", "-C", cwd, *args], capture_output=True, text=True, check=True)
    return proc.stdout.strip()


class TestFlowBacklogSpool(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = self._tmp.name
        self.app_data = os.path.join(self.root, "app_data")
        self.repo = os.path.join(self.root, "proj")
        os.makedirs(self.repo, exist_ok=True)
        _git(self.repo, "init", "-b", "dev")
        _git(self.repo, "config", "user.email", "t@example.com")
        _git(self.repo, "config", "user.name", "Tester")
        with open(os.path.join(self.repo, ".iwiki.toml"), "w", encoding="utf-8") as fh:
            fh.write('primary = "demoDom"\nread = ["demoDom"]\n')
        _git(self.repo, "add", ".")
        _git(self.repo, "commit", "-m", "init")

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _run(self, args: list[str], stdin_text: str | None = None) -> tuple[int, dict]:
        env = {
            k: v for k, v in os.environ.items()
            if not k.startswith("ANTIGRAVITY_") and not k.startswith("DELIVERY_FLOW_")
        }
        env["ANTIGRAVITY_APP_DATA_DIR"] = self.app_data
        proc = subprocess.run(
            [sys.executable, "-B", SPOOL_SCRIPT, *args],
            input=stdin_text,
            text=True,
            capture_output=True,
            check=False,
            env=env,
        )
        return proc.returncode, json.loads(proc.stdout.strip())

    def test_worktree_invariance_record_dedup_secret_guard_and_sync(self) -> None:
        wt = os.path.join(self.root, "wt-1")
        _git(self.repo, "worktree", "add", "-b", "dev-t1", wt, "dev")
        rc1, p1 = self._run(["--path", "--cwd", self.repo])
        rc2, p2 = self._run(["--path", "--cwd", wt])
        self.assertEqual((rc1, rc2), (0, 0))
        self.assertEqual(p1["spool_path"], p2["spool_path"])
        self.assertEqual(p1["project_key"], "iwiki-demoDom")

        rc_rec, rec = self._run([
            "--record", "--cwd", wt,
            "--topic", "audit-spool-check",
            "--priority", "P2",
            "--title", "Deferred audit follow-up",
            "--details", "Recorded while iWiki was unreachable.",
            "--fallback-tracker", "gitlab",
            "--fallback-ref", "https://gitlab.example.com/org/proj/-/wikis/backlog",
        ])
        self.assertEqual(rc_rec, 0)
        self.assertEqual(rec["pending_count"], 1)
        self.assertEqual(stat.S_IMODE(os.stat(rec["spool_path"]).st_mode), 0o600)
        eid = rec["entry_ids"][0]

        _git(self.repo, "worktree", "remove", wt)
        rc_list, listed = self._run(["--list", "--cwd", self.repo])
        self.assertEqual(rc_list, 0)
        self.assertEqual(listed["pending_count"], 1)

        # Reject secrets
        rc_sec, sec = self._run([
            "--record", "--cwd", self.repo,
            "--topic", "audit-spool-check",
            "--title", "Bad",
            "--details", "Bearer supersecrettoken12345",
        ])
        self.assertEqual(rc_sec, 1)
        self.assertFalse(sec["ok"])

        # Mark synced
        rc_sync, synced = self._run(["--mark-synced", "--cwd", self.repo, "--entry-ids", eid])
        self.assertEqual(rc_sync, 0)
        self.assertEqual(synced["pending_count"], 0)
        self.assertEqual(synced["marked_synced"], [eid])


if __name__ == "__main__":
    unittest.main()
