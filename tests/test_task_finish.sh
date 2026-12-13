#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
gate=.codex-isolated/hooks/chain-gate.py
if [[ ! -f "$gate" ]]; then gate=.claude-isolated/hooks/chain-gate.py; fi
python3 -B - "$gate" <<'PY'
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile

gate = Path(sys.argv[1]).resolve()
body_hash = runpy.run_path(str(gate))["body_hash"]
topic = "sample-topic"
docs = Path("docs/superpowers")
intent = docs / "intents/2026-01-01-sample-topic-intent.md"
spec = docs / "specs/2026-01-02-sample-topic-design.md"
plan = docs / "plans/2026-01-03-sample-topic.md"


def artifact(path, stage, header, result=None, status="approved"):
    path.parent.mkdir(parents=True, exist_ok=True)
    body = f"# {stage}\n\n**Status:** {status}\n"
    path.write_text(f"---\n---\n{body}")
    digest = body_hash(str(path))
    review = f'review:\n  {stage}_hash: "{digest}"\n  phases: {{structure: {{status: passed}}}}\n'
    if result:
        source, verdict, stale = result
        value = "0"*16 if stale else digest
        header += f'result_check:\n  verdict: {verdict}\n  {stage}_hash: "{value}"\n'
        if source:
            header += f"  source: {source}\n"
    path.write_text(f"---\n{header}{review}---\n{body}")


def check(label, expected, skill=None, args=None, cwd=None, event_cwd=None):
    command = [sys.executable, str(gate)]
    event = {"session_id": "test", "tool_name": "Skill", "tool_input": {"skill": skill}}
    if event_cwd:
        event["cwd"] = str(event_cwd)
    if skill is None:
        command.extend(args if args is not None else ["--finish", topic])
    result = subprocess.run(command, cwd=cwd, input=json.dumps(event) if skill else "", text=True, capture_output=True)
    assert result.returncode == expected, (label, result)
    if expected and not skill:
        assert "check-chain result" in result.stderr, result


def main(work):
    os.chdir(work)
    os.environ.update(CODEX_HOME=work, CLAUDE_CONFIG_DIR=work)
    work = Path(work)
    subprocess.run(["git", "init", "-q", "-b", "dev-" + topic], check=True)
    other = docs / "intents/2026-01-01-other-sample-topic-intent.md"
    full = "workflow: {route: chain, continuation: full}\n"
    artifact(other, "intent", full)
    artifact(plan.with_name("other.md"), "plan", f"chain:\n  intent: {other}\n", ("plan", "OK", False))
    check("other topic", 2)
    check("missing topic", 2, args=["--finish"])
    check("wildcard", 2, args=["--finish", "*"])
    for skill in ("git-workflow", "loop-start", "systematic-debugging", "verification-before-completion"):
        check(skill, 0, skill)
    planned = ("brainstorming", "writing-plans", "executing-plans",
               "subagent-driven-development", "dispatching-parallel-agents")
    for skill in planned:
        check("direct " + skill, 2, skill)
    for mode, source in (("execute", "intent"), ("full", "plan")):
        workflow = f"workflow: {{route: chain, continuation: {mode}}}\n"
        artifact(intent, "intent", workflow)
        if mode == "execute":
            target, header = intent, workflow
            for skill in planned:
                check("execute " + skill, 2, skill)
        else:
            check("accepted full", 0, "brainstorming")
            check("nested cwd", 0, "brainstorming", cwd=docs)
            check("event cwd", 0, "brainstorming", cwd=work.parent, event_cwd=work / docs)
            check("outside topic", 2, "brainstorming", event_cwd=work.parent)
            check("no spec", 2, "writing-plans")
            artifact(spec, "spec", f"chain:\n  intent: {intent}\n")
            check("reviewed spec", 0, "writing-plans")
            check("no plan", 2, "executing-plans")
            target, header = plan, f"chain:\n  intent: {intent}\n  spec: {spec}\n"
        wrong = "intent" if source == "plan" else "plan"
        for evidence in (None, (source, "needs_work", False), (source, "OK", True),
                         (wrong, "OK", False), (None, "OK", False), (source, "OK", False)):
            artifact(target, source, header, evidence)
            valid = evidence == (source, "OK", False) or (
                source == "plan" and evidence == (None, "OK", False))
            check((mode, evidence), 0 if valid else 2)
        duplicate = intent.with_name("2026-01-02-sample-topic-intent.md")
        duplicate.write_bytes(intent.read_bytes())
        check("ambiguous intent", 2)
        duplicate.unlink()
    for skill in planned:
        check("full " + skill, 0, skill)
    plan.with_name("duplicate.md").write_bytes(plan.read_bytes())
    check("ambiguous plan", 2)
    plan.with_name("duplicate.md").unlink()
    artifact(spec, "spec", f"chain:\n  intent: {other}\n")
    check("wrong spec chain", 2)
    artifact(spec, "spec", f"chain:\n  intent: {intent}\n")
    artifact(intent, "intent", full, status="draft")
    check("unapproved", 2)
    check("draft planning", 2, "brainstorming")
    artifact(intent, "intent", full)
    intent.write_text(intent.read_text().replace("phases: {structure: {status: passed}}", "phases: {}"))
    check("empty review", 2, "brainstorming")
    check("empty review cannot finish", 2)

with tempfile.TemporaryDirectory() as work:
    try:
        main(work)
    finally:
        os.chdir(gate.parent)
print("PASS task completion and planning transitions")
PY
