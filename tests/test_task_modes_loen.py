"""Run native LoEn dispatcher checks in a disposable worktree and home."""
import json
import os
from pathlib import Path
import runpy
import shlex
import shutil
import subprocess
import sys
import tempfile
from types import SimpleNamespace
from unittest.mock import patch

REPO = Path(__file__).resolve().parents[1]
CODEX = (REPO / "icodex.sh").exists()
STORE = REPO / (".codex-isolated" if CODEX else ".claude-isolated")
DISPATCH = STORE / "hooks/loen-dispatch.py"
HOME_KEY = "CODEX_HOME" if CODEX else "CLAUDE_CONFIG_DIR"
MODE = "ICODEX_LOEN_MODE" if CODEX else "LOEN_MODE"
CONFIG = "hooks.json" if CODEX else "settings.json"


def exercise(tmp):
    resolve = runpy.run_path(str(DISPATCH))["resolve_state"]
    work, home = tmp / "work", tmp / "home"
    home.mkdir()
    work.mkdir()
    subprocess.run(["git", "init", "-q", str(work)], check=True)
    shutil.copy(STORE / CONFIG, home)
    env = {HOME_KEY: str(home), "PATH": os.environ["PATH"], "HOME": str(home)}
    root = work / "docs/loen"
    assert resolve(root) == ("inactive", None)
    assert not root.exists()

    def call(*args, event=None, mode=None, rc=0, cwd=work):
        proc = subprocess.run([sys.executable, str(DISPATCH), *args], cwd=cwd,
                              input=json.dumps(event), capture_output=True, text=True,
                              env={**env, **({MODE: mode} if mode else {})})
        assert proc.returncode == rc, (args, event, proc.returncode, proc.stderr)
        return proc

    start = ["--start", "demo"]
    if CODEX:
        start.extend(["--objective", "test", "--mutable-scope", "src/*",
                      "--protected-scope", "protected.txt", "--verifier-command", "true",
                      "--quality-gate-command", "true", "--created-date", "2026-12-13"])
    origin = tmp / "origin"
    git = ["git", "-C", str(work)]
    subprocess.run([*git, "-c", "user.name=Test", "-c", "user.email=t@example.org",
                    "commit", "-q", "--allow-empty", "-m", "fixture"], check=True)
    subprocess.run([*git, "worktree", "add", "-q", "--detach", str(origin)], check=True)
    cmd = f'python3 "${HOME_KEY}/hooks/loen-dispatch.py" ' + shlex.join(start)
    shell = dict(hook_event_name="PreToolUse", tool_name="Bash",
                 cwd=str(origin), session_id="first")
    def bash(command, **kwargs):
        return call(event=dict(shell, tool_input={"command": command, "workdir": str(work)}),
                    **kwargs)

    bash(cmd)
    for extra in (" && touch unrelated", "; touch unrelated", " > unrelated",
                  " $(touch unrelated)", "\ntouch unrelated"):
        bash(cmd + extra, rc=2)
    call("--start", "../bad", *start[2:], rc=2)
    call(*start, mode="off", rc=2)
    assert not root.exists()
    plugin = Path(call("--plugin-root").stdout.strip())
    assert (plugin / "skills/loop-run/SKILL.md").is_file()
    # Missing setup resources must not create even a partial workspace.
    copied_store = tmp / STORE.name
    copied = copied_store / "hooks/loen-dispatch.py"
    copied.parent.mkdir(parents=True)
    shutil.copy(DISPATCH, copied)
    assets = tmp / plugin.relative_to(REPO)
    shutil.copytree(plugin, assets)
    (assets / "assets/templates/loop.yaml").unlink()
    proc = subprocess.run([sys.executable, str(copied), *start], cwd=work, env=env,
                          capture_output=True, text=True)
    assert proc.returncode == 2 and "loop.yaml" in proc.stderr and not root.exists()
    call(*start)
    assert resolve(root) == ("active", "demo")
    base = root / "demo"
    policy, attempts = base / "loop.yaml", base / "attempts.jsonl"
    attempts.write_text('{"event":"existing"}\n')
    original = policy.read_bytes(), attempts.read_bytes()
    call(*start)
    assert original == (policy.read_bytes(), attempts.read_bytes())
    policy.write_bytes(b"\xff")
    assert resolve(root) == ("ambiguous", None)
    policy.write_bytes(original[0])
    other = root / "second"
    other.mkdir()
    (other / "loop.yaml").write_text("topic: second\nstatus: active\n")
    assert resolve(root) == ("active", "demo")
    pointer = root / "current"
    pointer.unlink()
    assert resolve(root) == ("ambiguous", None)
    (other / "loop.yaml").write_text("topic: second\nstatus: done\n")
    assert resolve(root) == ("active", "demo")
    if CODEX:
        pointer.symlink_to("demo")
    else:
        pointer.write_text("demo\n")
    with patch.dict(os.environ, env, clear=True):
        check_calls(work, root)
    bash("pwd", mode="off", rc=2)
    call(event=dict(shell, tool_input={"command": "pwd"}), mode="off")
    events(work, home, call, base, policy, origin)
    assert original[1] == attempts.read_bytes()
    assert resolve(root) == ("inactive", None)


def check_calls(work, root):
    runtime = runpy.run_path(str(DISPATCH))
    args = SimpleNamespace(probe=False, start=None)
    dispatch = runtime["dispatch"]
    event = dict(tool_name="Write", session_id="counts")
    with patch("subprocess.run", return_value=SimpleNamespace(returncode=0)) as run:
        for name, count in (("PreToolUse", 4), ("PostToolUse", 1), ("Stop", 1)):
            event["hook_event_name"] = name
            dispatch(work, root, args, event)
            calls = [call.args[0][-1] for call in run.call_args_list]
            assert len(calls) == len(set(calls)) == count, calls
            run.reset_mock()
            dispatch(work / "other", work / "absent", args, event)
            assert not run.called


def events(work, home, call, base, policy, origin):
    pre = dict(hook_event_name="PreToolUse", tool_name="Write", session_id="first",
               tool_input={"file_path": str(work / "protected.txt"), "content": "x"})
    stop = dict(hook_event_name="Stop", session_id="first")
    call("--probe", mode="off", rc=2)
    call(event=pre, mode="off", rc=2)
    call(event=dict(pre, session_id=""), mode="enforce", rc=2)
    call(event=dict(pre, hook_event_name=""), mode="enforce", rc=2)
    if not CODEX:
        policy.write_text(policy.read_text().replace("protected_scope: []", "protected_scope: [protected.txt]"))
    pre["cwd"] = stop["cwd"] = str(origin)
    if CODEX:
        text = f"*** Begin Patch\n*** Update File: {work}/protected.txt\n@@\n-x\n+y\n*** End Patch"
        patch_event = dict(pre, tool_name="apply_patch", tool_input={"input": text})
        assert "protected" in call(event=patch_event, mode="enforce", rc=2).stderr
    for mode in ("enforce", "strict", "advisory", None):
        rc = 0 if mode == "advisory" or (mode is None and CODEX) else 2
        assert "protected" in call(event=pre, mode=mode, rc=rc).stderr
    assert not (work / "protected.txt").exists()
    call("--probe")
    hooks = json.loads((home / CONFIG).read_text())
    del hooks["hooks"]["Stop"]
    (home / CONFIG).write_text(json.dumps(hooks))
    call("--probe", rc=2)
    shutil.copy(STORE / CONFIG, home)
    pre["tool_input"]["file_path"] = str(policy)
    call(event=pre, mode="enforce")
    audit = base / "audit.html"
    audit.unlink()
    post = dict(pre, hook_event_name="PostToolUse")
    call(event=post)
    assert audit.is_file()
    call(event=pre, mode="enforce")
    policy.write_text(policy.read_text().replace("status: active", "status: done"))
    call(event=post)
    call(event=dict(stop, cwd=str(work), session_id="different"), mode="enforce", rc=2)
    other = base.parent / "second/loop.yaml"
    other.write_text("topic: second\nstatus: active\n")
    assert "mismatch" in call(event=stop, mode="enforce", rc=2).stderr
    other.write_text("topic: second\nstatus: done\n")
    assert "evidence" in call(event=stop, mode="enforce", rc=2).stderr
    call("--probe", cwd=origin)
    stop["session_id"] = "restart"
    call(event=stop, mode="enforce", rc=2)
    evidence = base / "evidence"
    (evidence / "proof").write_text("ok")
    ((base if CODEX else evidence) / "verifier-verdict.md").write_text("ok")
    call(event=stop, mode="enforce")
    audit.write_text("unchanged")
    (evidence / "proof").unlink()
    for event in (pre, post, stop):
        assert not call(event=event, mode="off").stderr
    assert audit.read_text() == "unchanged"


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as directory:
        exercise(Path(directory))
    print("PASS LoEn state, bootstrap, protection and closure")
