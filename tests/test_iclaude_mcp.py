"""Integration checks with a deterministic replacement for the worker launcher."""

import http.client
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / "iclaude.sh"
FAKE = r"""#!/usr/bin/env python3
import json, os, sys, time
args = sys.argv[1:]
prompt = sys.stdin.read()
print("bootstrap secret=private")
print("private", file=sys.stderr)
assert os.environ["ICLAUDE_MCP_DEPTH"] == "1"
assert "ICLAUDE_MCP_AUTH_TOKEN" not in os.environ
if prompt == "error":
    sys.exit(1)
if prompt == "sleep":
    time.sleep(20)
if prompt == "delay":
    time.sleep(.3)
print(json.dumps({"type":"result", "is_error":False,
    "session_id":"12345678-1234-4234-9234-123456789012",
    "result":json.dumps([args,prompt])}))
"""


def request(method, params=None, ident=1):
    return {"jsonrpc": "2.0", "id": ident, "method": method, "params": params or {}}


def rpc(proc, msg):
    proc.stdin.write(json.dumps(msg) + "\n")
    proc.stdin.flush()
    reply = json.loads(proc.stdout.readline())
    assert reply["id"] == msg["id"]
    return reply


@pytest.fixture
def client(tmp_path):
    shutil.copytree(ROOT / "iclaude-mcp", tmp_path / "iclaude-mcp")
    fake = tmp_path / "iclaude.sh"
    fake.write_text(FAKE)
    fake.chmod(0o700)
    env = dict(os.environ, ICLAUDE_MCP_AUTH_TOKEN="private")
    proc = subprocess.Popen(
        [sys.executable, tmp_path / "iclaude-mcp/server.py", "--router", "--allowed-root", tmp_path],
        cwd=tmp_path,
        env=env,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
    )

    def call(name, fail=False, **args):
        reply = rpc(proc, request("tools/call", {"name": "iclaude_" + name, "arguments": args}))
        assert "private" not in json.dumps(reply)
        assert reply["result"]["isError"] == fail, reply
        return reply["result"]["structuredContent"]

    try:
        yield call
    finally:
        proc.stdin.close()
        assert proc.wait(timeout=5) == 0


@pytest.mark.parametrize("flags", [["--router", "--mcp-server"], ["--mcp-server", "--router"]])
def test_stdio(flags):
    with subprocess.Popen([CLI, *flags], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True) as p:
        assert rpc(p, request("initialize"))["result"]["serverInfo"]["name"] == "iclaude-mcp"
        tools = rpc(p, request("tools/list"))["result"]["tools"]
        assert len(tools) == 8
        assert all(t["inputSchema"]["type"] == "object" for t in tools)
        assert rpc(p, request("tools/call", {"name": "iclaude_status"}))["result"]["structuredContent"][
            "router"
        ]
        assert rpc(p, request("unknown"))["error"]["code"] == -32601
        p.stdin.close()
        assert p.wait(timeout=4) == 0


def test_routes_and_sessions(client):
    prompt = "--dangerously-skip-permissions\n' $x"
    result = client("run", prompt=prompt)
    args, sent = json.loads(result["final_text"])
    assert sent == prompt and "--router" in args and prompt not in args
    assert "--restricted" in args and "--strict-mcp-config" in args
    assert args[args.index("--tools") + 1] == "Read,Grep,Glob"
    session = result["session_id"]
    assert session in json.dumps(client("sessions"))
    args, _ = json.loads(client("run", prompt="more", session_id=session)["final_text"])
    assert args[args.index("--resume") + 1] == session
    client("run", fail=True, prompt="hi", session_id=session, router=False)
    busy = client("run", prompt="sleep", async_mode=True, session_id=session)
    client("run", fail=True, prompt="hi", session_id=session)
    client("job_cancel", job_id=busy["job_id"])
    args, _ = json.loads(client("run", prompt="edit", router=False, sandbox="workspace-write")["final_text"])
    assert "--router" not in args and "Edit" in args[args.index("--tools") + 1]
    assert "Bash" not in str(args) and "bypassPermissions" not in args
    args, text = json.loads(client("review", prompt="check file")["final_text"])
    assert "review" in text.lower() and "Edit" not in str(args)
    assert "sonnet" in json.dumps(client("list_models"))


def test_rejections(client, tmp_path):
    (tmp_path / "outside").symlink_to(tmp_path.parent)
    for extra in [
        dict(router="false"),
        dict(cwd="outside"),
        dict(cwd="/"),
        dict(sandbox="danger-full-access"),
        dict(model="--help"),
        dict(session_id="--help"),
        dict(timeout_seconds=True),
        dict(extra=1),
    ]:
        client("run", fail=True, prompt="hi", **extra)
    client("review", fail=True, prompt="hi", sandbox="workspace-write")
    client("run", fail=True, prompt="error")
    client("job_wait", fail=True, job_id="unknown")


def test_jobs(client):
    job = client("run", prompt="delay", timeout_seconds=0.05)
    assert job["status"] == "running"
    assert client("job_wait", job_id=job["job_id"])["status"] == "completed"
    job = client("run", prompt="sleep", async_mode=True)
    assert client("job_status", job_id=job["job_id"])["status"] == "running"
    assert client("job_cancel", job_id=job["job_id"])["status"] == "cancelled"


def test_recursion():
    assert (
        subprocess.run(
            [CLI, "--mcp-server"], input=b"", env=dict(os.environ, ICLAUDE_MCP_DEPTH="1")
        ).returncode
        != 0
    )


def test_http():
    cmd = [CLI, "--mcp-server", "--transport", "http", "--port", "0"]
    env = dict(os.environ, ICLAUDE_MCP_AUTH_TOKEN="private")
    assert subprocess.run([*cmd, "--host", "0.0.0.0"], env=env, timeout=5).returncode != 0
    with subprocess.Popen(cmd, stderr=subprocess.PIPE, text=True, env=env) as p:
        try:
            line = p.stderr.readline()
            assert "private" not in line
            port = int(line.rsplit(":", 1)[1].split("/")[0])

            def send(**headers):
                conn = http.client.HTTPConnection("127.0.0.1", port, timeout=3)
                conn.request(
                    "POST",
                    "/mcp",
                    json.dumps(request("tools/list")),
                    {"Authorization": "Bearer private", "Content-Type": "application/json", **headers},
                )
                res = conn.getresponse()
                data = res.read()
                conn.close()
                return res.status, data

            status, data = send()
            assert status == 200 and len(json.loads(data)["result"]["tools"]) == 8
            assert send(Authorization="")[0] == 401
            assert send(Origin="https://invalid.example")[0] == 403
            assert send(Host="invalid.example")[0] in (400, 403)
            assert send(**{"Content-Length": "5000000"})[0] == 413
        finally:
            p.terminate()
            p.wait(timeout=4)


def test_router_missing_fails_closed():
    script = """
source lib/launcher/launch.sh
cleanup_stale_session_env() { :; }
detect_router() { return 1; }
print_error() { echo "$*"; }
ICLAUDE_MCP_DEPTH=1 USE_ROUTER_FLAG=true launch_claude false --print
"""
    run = subprocess.run(["bash", "-c", script], cwd=ROOT, capture_output=True, text=True)
    assert run.returncode == 1
    assert "Requested MCP router unavailable" in run.stdout


def test_read_only_ceiling():
    msg = request(
        "tools/call", {"name": "iclaude_run", "arguments": {"prompt": "edit", "sandbox": "workspace-write"}}
    )
    run = subprocess.run(
        [CLI, "--mcp-server", "--max-sandbox", "read-only"],
        input=json.dumps(msg) + "\n",
        capture_output=True,
        text=True,
        timeout=5,
        check=True,
    )
    assert json.loads(run.stdout)["result"]["isError"]
    assert "workspace writes disabled" in run.stdout
