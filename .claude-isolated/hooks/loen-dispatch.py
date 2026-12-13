#!/usr/bin/env python3
"""Resolve LoEn inside this worktree and dispatch its native hooks."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
STORE = Path(__file__).resolve().parents[1]
PLUGIN = STORE.parent / "plugin/loen"
HOME = Path(os.environ.get("CLAUDE_CONFIG_DIR", STORE))
HOOKS = PLUGIN / "hooks"
sys.path.insert(0, str(HOOKS))
EVENTS = {"PreToolUse": 4, "PostToolUse": 1, "Stop": 1}


def validate_topic(topic):
    if not isinstance(topic, str) or topic == "current" or not re.fullmatch(
            r"[a-z0-9](?:[a-z0-9-]*[a-z0-9])?", topic):
        raise ValueError(f"invalid loop topic {topic!r}")
    return topic


def read_policy(path):
    import loen_common
    text = path.read_text(encoding="utf-8")
    policy = loen_common.parse_loop_yaml(text)
    for field in ("topic", "status"):
        if len(re.findall(rf"^{field} *:", text, re.M)) != 1:
            raise ValueError(f"invalid {field} in {path}")
    return validate_topic(policy["topic"]), policy["status"]


def status(root, topic):
    base = root / validate_topic(topic)
    path = base / "loop.yaml"
    name, state = read_policy(path)
    if name != topic or base.is_symlink() or path.is_symlink():
        raise ValueError(f"mismatched loop topic in {path}")
    if state not in ("active", "done", "completed", "handoff", "paused", "blocked"):
        raise ValueError(f"invalid status in {path}")
    return state


def resolve_state(root):
    """Return one verified active selection without modifying the workspace."""
    try:
        if not root.exists():
            return "inactive", None
        current = root / "current"
        if current.exists() or current.is_symlink():
            if current.is_symlink():
                raise ValueError("invalid current file")
            topic = current.read_text(encoding="utf-8").strip()
            if status(root, topic) == "active":
                return "active", topic
        active = [p.name for p in root.iterdir()
                  if p.name != "current" and (p / "loop.yaml").exists()
                  and status(root, p.name) == "active"]
        if not active:
            return "inactive", None
        if len(active) == 1:
            return "active", active[0]
    except (OSError, ValueError, KeyError, TypeError, AttributeError, ImportError, RuntimeError):
        pass
    return "ambiguous", None


def bootstrap(root, topic, args):
    import loen_artifacts
    templates = PLUGIN / "assets/templates"
    for name in (*loen_artifacts.STAGE_FILES, "handoff.md", "audit.html", "loop.yaml"):
        (templates / name).read_text(encoding="utf-8")
    procedure = PLUGIN / "skills/loop-start/SKILL.md"
    procedure.read_text(encoding="utf-8")
    base = root / topic
    if base.exists() or base.is_symlink():
        if status(root, topic) != "active":
            raise ValueError(f"preserve existing workspace {base}")
        print(f"Resume {base} at its existing checkpoint using {procedure}")
        return
    loen_artifacts.scaffold_topic(topic, str(templates), str(root))
    print(f"{base}: complete goal and context before plan approval using {procedure}")


def handlers():
    """Check all event registrations before allowing the first mutation."""
    native = json.loads((HOOKS / "hooks.json").read_text())["hooks"]
    settings = json.loads((HOME / "settings.json").read_text())
    if settings.get("disableAllHooks") or settings.get("enabledPlugins", {}).get("loen@iclaude"):
        raise ValueError("restore isolated hook settings before starting LoEn")
    registered = settings["hooks"]
    result = {}
    for event, count in EVENTS.items():
        group, = native[event]
        matcher = group.get("matcher")
        installed = [g.get("matcher") for g in registered.get(event, [])
                     for h in g["hooks"] if "loen-dispatch.py" in h.get("command", "")]
        if installed != [matcher] or len(group["hooks"]) != count:
            raise ValueError(f"missing or duplicate LoEn {event} registration")
        files = []
        for hook in group["hooks"]:
            name, = re.findall(r"/hooks/([a-z-]+[.]py)", hook["command"])
            script = HOOKS / name
            if not script.is_file():
                raise ValueError(f"missing handler {script}")
            files.append(script)
        result[event] = matcher, files
    return result


def remember(path, record):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as f:
        json.dump(record, f)
    Path(f.name).replace(path)


def dispatch(work, root, args, event):
    state, topic = resolve_state(root)
    if state == "ambiguous":
        raise ValueError(f"resolve ambiguous loop selection in {root}")
    key = hashlib.sha256(str(work).encode()).hexdigest()
    pending = HOME / "loen-pending" / key
    session = event.get("session_id")
    record = None
    if pending.exists():
        record = json.loads(pending.read_text())
        if record["worktree"] != str(work) or record["root"] != str(root):
            raise ValueError("pending workspace mismatch")
        if topic and topic != record["topic"]:
            raise ValueError("pending topic mismatch")
        topic = record["topic"]
        if state == "inactive" and status(root, topic) == "active":
            raise ValueError("active topic lost its selector")
    if not topic and args.start is None:
        return
    import loen_common
    mode = loen_common.mode()
    if mode not in ("advisory", "enforce", "strict"):
        raise ValueError(f"LOEN_MODE={mode} conflicts with loop protection")
    routes = handlers()
    if args.probe:
        if record and record["session"]:
            remember(pending, dict(record, session=None))
        return
    if args.start is not None:
        if topic and topic != args.start:
            raise ValueError(f"resolve loop {topic} before starting {args.start}")
        bootstrap(root, validate_topic(args.start), args)
        return
    name = event["hook_event_name"]
    matcher, scripts = routes[name]
    tool = event.get("tool_name", "")
    if name != "Stop" and not tool:
        raise ValueError("missing tool_name")
    if name != "Stop" and not re.fullmatch(matcher, tool):
        return
    if not isinstance(session, str) or not session:
        raise ValueError("missing hook session_id")
    if record:
        if record["session"] not in (None, session):
            raise ValueError("pending loop belongs to another session")
        if record["session"] is None:
            remember(pending, dict(record, session=session))
    mutation = name == "PreToolUse" and tool not in ("Read", "Grep", "Glob")
    if state == "inactive" and mutation:
        raise ValueError(f"pending Stop evidence for {topic}")
    env = dict(os.environ, LOEN_MODE=mode, LOEN_TOPIC=topic, LOEN_ARTIFACT_ROOT=str(root))
    refused = False
    for script in scripts:
        result = subprocess.run([sys.executable, "-B", str(script)], input=json.dumps(event),
                                text=True, cwd=work, env=env)
        refused |= result.returncode != 0
    if refused:
        raise ValueError(f"native {name} refused for {topic}")
    if mutation:
        remember(pending, dict(worktree=str(work), root=str(root), topic=topic, session=session))
    elif name == "Stop" and record:
        pending.unlink()


def main():
    parser = argparse.ArgumentParser()
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--probe", action="store_true")
    action.add_argument("--plugin-root", action="store_true")
    action.add_argument("--start", metavar="TOPIC")
    args = parser.parse_args()
    work = Path.cwd()
    try:
        if args.plugin_root:
            (PLUGIN / "skills/loop-start/SKILL.md").read_text()
            print(PLUGIN)
            return 0
        event = {} if args.probe or args.start is not None else json.load(sys.stdin)
        work = Path(event.get("cwd") or work).resolve()
        work = next((p for p in (work, *work.parents) if (p / ".git").exists()), work)
        root = (work / os.environ.get("LOEN_ARTIFACT_ROOT", "docs/loen")).resolve()
        dispatch(work, root, args, event)
        return 0
    except (OSError, ValueError, KeyError, TypeError, AttributeError, ImportError, RuntimeError) as error:
        print(f"LoEn {work}: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
