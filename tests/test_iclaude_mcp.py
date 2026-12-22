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
        schemas = {t["name"]: t["inputSchema"]["properties"] for t in tools}
        for name in ("iclaude_run", "iclaude_review"):
            assert schemas[name]["reasoning_effort"]["enum"] == LEVELS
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

            def send(message=None, **headers):
                conn = http.client.HTTPConnection("127.0.0.1", port, timeout=3)
                conn.request(
                    "POST",
                    "/mcp",
                    json.dumps(message or request("tools/list")),
                    {"Authorization": "Bearer private", "Content-Type": "application/json", **headers},
                )
                res = conn.getresponse()
                data = res.read()
                conn.close()
                return res.status, data

            status, data = send()
            assert status == 200 and len(json.loads(data)["result"]["tools"]) == 8
            query = request("tools/call", {"name": "iclaude_list_models", "arguments": {}})
            status, data = send(query)
            models = json.loads(data)["result"]["structuredContent"]["models"]
            assert status == 200 and any(m["supported_reasoning_efforts"] == LEVELS for m in models)
            query["params"] = {
                "name": "iclaude_review",
                "arguments": {"prompt": "review", "model": "haiku", "reasoning_effort": "high"},
            }
            status, data = send(query)
            assert status == 200 and json.loads(data)["result"]["isError"]
            assert b"unsupported reasoning_effort" in data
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


LEVELS = ["low", "medium", "high", "xhigh", "max"]


@pytest.fixture
def router_catalog(tmp_path):
    config = {
        "Providers": [
            {
                "name": "edge",
                "api_key": "private",
                "models": ["qwen", "claude-sonnet-5"],
                "transformer": {"use": ["framework-request"]},
            },
            {
                "name": "messages",
                "models": ["claude-sonnet-5", "claude-opus-4-6", "claude-opus-5", "unknown"],
                "transformer": {
                    "use": ["Anthropic"],
                    "claude-opus-5": {"use": ["framework-request"]},
                },
            },
        ],
        "Router": {"default": "edge,qwen"},
    }
    path = tmp_path / ".claude-isolated/router.json"
    path.parent.mkdir()
    path.write_text(json.dumps(config))
    return path


def test_effort_catalog(client, router_catalog):
    catalog = client("list_models")
    assert catalog["aliases"] == ["sonnet", "opus", "haiku"]
    assert catalog["router_models"][:2] == ["edge,qwen", "edge,claude-sonnet-5"]
    levels = {m["model"]: m["supported_reasoning_efforts"] for m in catalog["models"]}
    assert levels["sonnet"] == levels["opus"] == LEVELS
    assert levels["haiku"] == levels["edge,qwen"] == levels["edge,claude-sonnet-5"] == []
    assert levels["messages,claude-sonnet-5"] == LEVELS
    assert levels["messages,claude-opus-4-6"] == ["low", "medium", "high", "max"]
    assert levels["messages,claude-opus-5"] == levels["messages,unknown"] == []
    assert all(m["router"] == ("," in m["model"]) for m in catalog["models"])


@pytest.mark.parametrize("name", ["run", "review"])
def test_effort_forwarding(client, router_catalog, name):
    for router, model, effort in [(False, "sonnet", "xhigh"), (True, "messages,claude-opus-4-6", "max")]:
        result = client(name, prompt="ok", router=router, model=model, reasoning_effort=effort)
        argv, _ = json.loads(result["final_text"])
        assert ("--router" in argv) == router
        assert argv[argv.index("--model") + 1] == model
        assert argv[argv.index("--effort") + 1] == effort
        assert argv.count("--effort") == 1
        assert "--restricted" in argv
    argv, _ = json.loads(client(name, prompt="ok", model="edge,qwen")["final_text"])
    assert "--effort" not in argv


def test_reject_unsupported_effort_before_job_creation(client, router_catalog):
    for name in ("run", "review"):
        for options in [
            {},
            {"model": "edge,qwen"},
            {"model": "edge,claude-sonnet-5"},
            {"model": "messages,unknown"},
            {"model": "messages,claude-opus-5"},
            {"model": "unknown,claude-sonnet-5"},
            {"model": "sonnet"},
            {"model": "haiku", "router": False},
            {"model": "claude-unknown", "router": False},
            {"model": "claude-sonnet-4-6", "router": False},
        ]:
            error = client(
                name, fail=True, prompt="test", reasoning_effort="xhigh", async_mode=True, **options
            )
            assert "unsupported reasoning_effort" in error["error"]
        for invalid in (None, 42, False, [], "none", "HIGH", "--help"):
            error = client(
                name, fail=True, prompt="test", reasoning_effort=invalid, model="opus", router=False
            )
            assert "invalid reasoning_effort" in error["error"]
    assert client("job_status")["jobs"] == []


def test_effort_requires_known_native_model_and_preserves_session(client):
    error = client("run", fail=True, router=False, prompt="test", reasoning_effort="high")
    assert "requires a known model" in error["error"]
    first = client("run", router=False, prompt="test", model="claude-sonnet-4-6")
    followup = dict(prompt="more", session_id=first["session_id"], router=False)
    error = client("run", fail=True, reasoning_effort="xhigh", **followup)
    assert "unsupported reasoning_effort" in error["error"]
    argv, _ = json.loads(client("run", reasoning_effort="low", **followup)["final_text"])
    assert argv[argv.index("--model") + 1] == "claude-sonnet-4-6"
    assert argv[argv.index("--effort") + 1] == "low"


def test_effort_default_and_resume(client, router_catalog):
    cfg = json.loads(router_catalog.read_text())
    cfg["Router"]["default"] = "messages,claude-sonnet-5"
    router_catalog.write_text(json.dumps(cfg))
    result = client("run", prompt="ok", reasoning_effort="low", async_mode=True)
    completed = client("job_wait", job_id=result["job_id"])
    argv, _ = json.loads(completed["final_text"])
    assert argv[argv.index("--model") + 1] == "messages,claude-sonnet-5"
    cfg["Router"]["default"] = "edge,qwen"
    router_catalog.write_text(json.dumps(cfg))
    result = client("run", prompt="more", session_id=completed["session_id"], reasoning_effort="high")
    argv, _ = json.loads(result["final_text"])
    assert argv[argv.index("--model") + 1] == "messages,claude-sonnet-5"
    assert argv[argv.index("--effort") + 1] == "high"
    assert "--resume" in argv


# --- Regression tests for telemetry, clamping, heartbeats, logging, redaction, and transport hardening ---


def _import_mcp_modules():
    mcp_dir = str(ROOT / "iclaude-mcp")
    if mcp_dir not in sys.path:
        sys.path.insert(0, mcp_dir)
    import protocol as mcp_protocol
    import security as mcp_security
    import tools as mcp_tools
    import transport_http as mcp_http
    import transport_stdio as mcp_stdio

    return mcp_protocol, mcp_security, mcp_tools, mcp_http, mcp_stdio


def test_stdlib_only_and_flat_root_schemas():
    import ast
    import re

    _, _, mcp_tools, _, _ = _import_mcp_modules()
    mcp_dir = ROOT / "iclaude-mcp"
    py_files = sorted(mcp_dir.glob("*.py"))
    assert len(py_files) >= 6
    local_modules = {p.stem for p in py_files}
    stdlib_names = set(sys.stdlib_module_names)
    for py_file in py_files:
        text = py_file.read_text(encoding="utf-8")
        assert not re.search(r"^\s*(?:import|from)\s+tomllib\b", text, re.MULTILINE), py_file.name
        tree = ast.parse(text, filename=str(py_file))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    top = alias.name.split(".")[0]
                    assert top in stdlib_names or top in local_modules, (py_file.name, top)
            elif isinstance(node, ast.ImportFrom) and node.module:
                top = node.module.split(".")[0]
                assert top in stdlib_names or top in local_modules, (py_file.name, top)

    tools = list(mcp_tools.TOOLS.values())
    assert len(tools) == 8
    for item in tools:
        schema = item["inputSchema"]
        assert schema["type"] == "object"
        assert schema["additionalProperties"] is False
        for forbidden in ("anyOf", "oneOf", "allOf"):
            assert forbidden not in schema, (item["name"], forbidden)


def test_cli_timeout_flags_env_fallbacks_and_validation(tmp_path):
    shutil.copytree(ROOT / "iclaude-mcp", tmp_path / "iclaude-mcp")
    server_py = tmp_path / "iclaude-mcp/server.py"

    # CLI flags override env defaults and are reflected in iclaude_status
    env = dict(
        os.environ,
        ICLAUDE_MCP_DEFAULT_TIMEOUT="45",
        ICLAUDE_MCP_MAX_WAIT_TIMEOUT="140",
        ICLAUDE_MCP_HEARTBEAT_INTERVAL="7.5",
        ICLAUDE_MCP_DEBUG_PROTOCOL="1",
        ANTHROPIC_API_KEY="sk-ant-super-secret-value-999999",
    )
    reqs = [
        request("initialize", {"protocolVersion": "2025-11-25"}, ident=1),
        request("initialize", {"protocolVersion": "2025-06-18"}, ident=2),
        request("initialize", {"protocolVersion": "2024-11-05"}, ident=3),
        request("initialize", {"protocolVersion": "2099-01-01"}, ident=4),
        request("tools/call", {"name": "iclaude_status", "arguments": {}}, ident=5),
    ]
    run = subprocess.run(
        [sys.executable, str(server_py), "--allowed-root", str(tmp_path), "--default-timeout", "60"],
        input="\n".join(json.dumps(r) for r in reqs) + "\n",
        capture_output=True,
        text=True,
        env=env,
        timeout=10,
        check=True,
    )
    lines = [json.loads(ln) for ln in run.stdout.splitlines() if ln.strip()]
    by_id = {m["id"]: m for m in lines}
    assert by_id[1]["result"]["protocolVersion"] == "2025-11-25"
    assert by_id[1]["result"]["capabilities"]["logging"] == {}
    assert by_id[2]["result"]["protocolVersion"] == "2025-06-18"
    assert by_id[3]["result"]["protocolVersion"] == "2024-11-05"
    assert by_id[4]["result"]["protocolVersion"] == "2025-03-26"
    status = by_id[5]["result"]["structuredContent"]
    assert status["default_timeout_seconds"] == 60.0
    assert status["max_wait_timeout_seconds"] == 140.0
    assert status["heartbeat_interval_seconds"] == 7.5
    assert "[iclaude-mcp:proto] tool_call_start" in run.stderr
    assert "[iclaude-mcp:proto] tool_call_done" in run.stderr
    assert "sk-ant-super-secret-value-999999" not in run.stderr
    assert "sk-ant-super-secret-value-999999" not in run.stdout

    # Heartbeat interval 0 is valid (disables heartbeats)
    zero_hb = subprocess.run(
        [sys.executable, str(server_py), "--allowed-root", str(tmp_path), "--heartbeat-interval", "0"],
        input=json.dumps(request("tools/call", {"name": "iclaude_status", "arguments": {}}, ident=1)) + "\n",
        capture_output=True,
        text=True,
        timeout=10,
        check=True,
    )
    assert json.loads(zero_hb.stdout)["result"]["structuredContent"]["heartbeat_interval_seconds"] == 0.0

    # Invalid timeout/heartbeat arguments fail closed
    for bad_args in (
        ["--default-timeout", "0"],
        ["--default-timeout", "-5"],
        ["--default-timeout", "nan"],
        ["--max-wait-timeout", "0"],
        ["--max-wait-timeout", "inf"],
        ["--heartbeat-interval", "-1"],
        ["--heartbeat-interval", "nan"],
    ):
        bad = subprocess.run(
            [sys.executable, str(server_py), "--allowed-root", str(tmp_path), *bad_args],
            input="",
            capture_output=True,
            text=True,
            timeout=5,
        )
        assert bad.returncode != 0, bad_args

    bad_env = subprocess.run(
        [sys.executable, str(server_py), "--allowed-root", str(tmp_path)],
        input="",
        capture_output=True,
        text=True,
        env=dict(os.environ, ICLAUDE_MCP_MAX_WAIT_TIMEOUT="not-a-float"),
        timeout=5,
    )
    assert bad_env.returncode != 0


def test_timeout_clamping_and_activity_telemetry_and_queued_phase(tmp_path):
    shutil.copytree(ROOT / "iclaude-mcp", tmp_path / "iclaude-mcp")
    fake = tmp_path / "iclaude.sh"
    fake.write_text(FAKE.replace('if prompt == "sleep":', 'if prompt.endswith("sleep"):'))
    fake.chmod(0o700)
    proc = subprocess.Popen(
        [
            sys.executable,
            tmp_path / "iclaude-mcp/server.py",
            "--router",
            "--allowed-root",
            str(tmp_path),
            "--default-timeout",
            "0.12",
            "--max-wait-timeout",
            "0.15",
            "--heartbeat-interval",
            "0",
        ],
        cwd=tmp_path,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
    )
    try:
        def call(name, **args):
            reply = rpc(proc, request("tools/call", {"name": "iclaude_" + name, "arguments": args}))
            assert not reply["result"]["isError"], reply
            return reply["result"]["structuredContent"]

        # Request timeout_seconds > max_wait_timeout -> soft-clamped
        clamped = call("run", prompt="sleep", timeout_seconds=10.0)
        assert clamped["status"] == "running"
        assert clamped["effective_timeout_seconds"] == 0.15
        assert clamped["timeout_clamped"] is True
        assert clamped["phase"] in ("starting", "running")
        assert clamped["worker_alive"] is True
        assert isinstance(clamped["elapsed_seconds"], (int, float))
        assert isinstance(clamped["last_activity_at"], (int, float))
        assert isinstance(clamped["seconds_since_last_activity"], (int, float))
        assert isinstance(clamped["recent_activity"], list) and len(clamped["recent_activity"]) <= 10
        assert "partial_text" in clamped

        # iclaude_job_wait also soft-clamps > max_wait_timeout and does not clamp <= max_wait_timeout
        waited_clamped = call("job_wait", job_id=clamped["job_id"], timeout_seconds=10.0)
        assert waited_clamped["status"] == "running"
        assert waited_clamped["effective_timeout_seconds"] == 0.15
        assert waited_clamped["timeout_clamped"] is True

        waited_unclamped = call("job_wait", job_id=clamped["job_id"], timeout_seconds=0.05)
        assert waited_unclamped["status"] == "running"
        assert waited_unclamped["effective_timeout_seconds"] == 0.05
        assert waited_unclamped["timeout_clamped"] is False

        # Fill all 4 worker slots, then start a 5th job -> must report phase == "queued"
        slot_jobs = [clamped["job_id"]]
        for _ in range(3):
            j = call("run", prompt="sleep", async_mode=True)
            slot_jobs.append(j["job_id"])
        # Wait briefly so the 4 jobs acquire slots
        call("job_wait", job_id=slot_jobs[-1], timeout_seconds=0.1)
        queued = call("run", prompt="sleep", async_mode=True)
        q_status = call("job_status", job_id=queued["job_id"])
        assert q_status["status"] == "running"
        assert q_status["phase"] == "queued"
        assert q_status["worker_alive"] is True
        assert any(ev["event"] == "queued" for ev in q_status["recent_activity"])

        # Cancel all running jobs and verify terminal snapshot fields
        for jid in [*slot_jobs, queued["job_id"]]:
            cancelled = call("job_cancel", job_id=jid)
            assert cancelled["status"] == "cancelled"
            assert cancelled["phase"] == "cancelled"
            assert cancelled["worker_alive"] is False

        # Review enters reviewing phase while active
        rev = call("review", prompt="sleep", timeout_seconds=0.15)
        assert rev["status"] == "running"
        assert rev["phase"] == "reviewing"
        assert rev["worker_alive"] is True
        call("job_cancel", job_id=rev["job_id"])
    finally:
        proc.stdin.close()
        assert proc.wait(timeout=5) == 0


def test_per_waiter_heartbeat_no_n2_and_preserves_last_activity():
    import asyncio
    from types import SimpleNamespace

    _, _, mcp_tools, _, _ = _import_mcp_modules()

    async def _run():
        opts = SimpleNamespace(
            router=False,
            allowed_root=[ROOT],
            max_sandbox="read-only",
            default_timeout=10.0,
            max_wait_timeout=15.0,
            heartbeat_interval=0.05,
        )
        tools = mcp_tools.ClaudeTools(opts)
        gate = asyncio.Event()
        job = mcp_tools.JobRecord(job_id="hb-job", kind="run", _redact_fn=tools.redact)
        job.touch_activity(event="queued", detail="kind=run")
        job.set_phase("running", message="initial step")
        initial_activity_at = job.last_activity_at
        initial_activity_mono = job.last_activity_mono
        initial_msg = job.last_progress_message

        async def _hold():
            await gate.wait()
            job.mark_terminal("completed", result={"status": "completed", "final_text": "ok", "session_id": "s", "router": False})
            job.done_event.set()

        job.task = asyncio.create_task(_hold())
        tools.jobs[job.job_id] = job

        events_a: list[tuple[float, str]] = []
        events_b: list[tuple[float, str]] = []

        async def sender_a(progress, total, message):
            events_a.append((progress, message))

        async def sender_b(progress, total, message):
            events_b.append((progress, message))

        try:
            snap_a, snap_b = await asyncio.gather(
                tools.call("iclaude_job_wait", {"job_id": job.job_id, "timeout_seconds": 0.22}, progress_sender=sender_a),
                tools.call("iclaude_job_wait", {"job_id": job.job_id, "timeout_seconds": 0.22}, progress_sender=sender_b),
            )
            assert snap_a["status"] == "running" and snap_b["status"] == "running"
            # Each waiter got its own periodic heartbeats (~3-4 each, NOT doubled to 6-8 each!)
            assert 2 <= len(events_a) <= 5, events_a
            assert 2 <= len(events_b) <= 5, events_b
            # Total progress_count equals sum of individual waiter heartbeats (strictly per-waiter, zero N^2 broadcast)
            assert job.progress_count == len(events_a) + len(events_b)
            # Progress values per waiter are strictly monotonic
            assert [p for p, _ in events_a] == sorted(p for p, _ in events_a)
            assert len({p for p, _ in events_a}) == len(events_a)
            assert [p for p, _ in events_b] == sorted(p for p, _ in events_b)
            assert len({p for p, _ in events_b}) == len(events_b)
            # Heartbeats must NOT reset last_activity_at, last_activity_mono, or last_progress_message
            assert job.last_activity_at == initial_activity_at
            assert job.last_activity_mono == initial_activity_mono
            assert job.last_progress_message == initial_msg
            assert snap_a["seconds_since_last_activity"] >= 0.15
        finally:
            gate.set()
            await job.task

    asyncio.run(_run())


def test_logging_set_level_validation_phase_messages_and_redaction():
    import asyncio
    from types import SimpleNamespace

    mcp_protocol, mcp_security, mcp_tools, _, _ = _import_mcp_modules()

    async def _run():
        opts = SimpleNamespace(
            router=False,
            allowed_root=[ROOT],
            max_sandbox="read-only",
            default_timeout=10.0,
            max_wait_timeout=15.0,
            heartbeat_interval=10.0,
        )
        tools = mcp_tools.ClaudeTools(opts, extra_secrets=("super-secret-token-42",))
        proto = mcp_protocol.MCPProtocol(tools)
        sent: list[dict] = []

        async def _send(msg: dict) -> None:
            sent.append(msg)

        # Initialize declares logging capability
        init_resp = await proto.handle_message(request("initialize", {"protocolVersion": "2025-11-25"}))
        assert init_resp["result"]["capabilities"]["logging"] == {}

        # Emit info log with multiple secret formats -> redacted
        await proto.emit_log(
            _send,
            "info",
            "leak Bearer abcdefgh123456 sk-ant-api03-secretvalue123 ANTHROPIC_API_KEY=topsecret super-secret-token-42",
            {"message": "Bearer abcdefgh123456 sk-ant-api03-secretvalue123 super-secret-token-42", "nested": "ANTHROPIC_API_KEY=topsecret"},
        )
        assert len(sent) == 1
        assert sent[0]["method"] == "notifications/message"
        assert sent[0]["params"]["level"] == "info"
        dumped = json.dumps(sent[0])
        for secret in ("abcdefgh123456", "sk-ant-api03-secretvalue123", "topsecret", "super-secret-token-42"):
            assert secret not in dumped, (secret, dumped)

        # Invalid logging level rejected with -32602 without mutating level
        bad = await proto.handle_message(request("logging/setLevel", {"level": "bogus"}, ident=10))
        assert bad["error"]["code"] == -32602
        assert proto.log_level == "info"

        # Raise log level to warning -> info filtered, warning passes
        ok = await proto.handle_message(request("logging/setLevel", {"level": "warning"}, ident=11))
        assert ok["result"] == {}
        assert proto.log_level == "warning"
        await proto.emit_log(_send, "info", "filtered-out")
        await proto.emit_log(_send, "warning", "passes-through")
        assert len(sent) == 2
        assert sent[1]["params"]["level"] == "warning"

        # JobRecord telemetry & progress redaction + ring buffer cap <= 10
        job = mcp_tools.JobRecord(job_id="red-job", kind="run", _redact_fn=tools.redact)
        for idx in range(15):
            job.touch_activity(event=f"ev{idx}", detail=f"Bearer secretTokenValue999 sk-ant-api03-secretvalue123 #{idx}")
        job.set_phase("running", message="using super-secret-token-42 and ANTHROPIC_API_KEY=mykeyval")
        job.append_partial_text("partial sk-ant-api03-secretvalue123")
        prog_msgs: list[str] = []

        async def _prog(p, t, m):
            prog_msgs.append(m)

        job.add_progress_listener(_prog)
        await job.emit_progress("step Bearer secretTokenValue999 super-secret-token-42")
        snap = job.to_snapshot()
        assert len(snap["recent_activity"]) == 10
        snap_dump = json.dumps(snap) + json.dumps(prog_msgs)
        for secret in ("secretTokenValue999", "sk-ant-api03-secretvalue123", "super-secret-token-42", "mykeyval"):
            assert secret not in snap_dump, (secret, snap_dump)

        # Verify standalone redact_secrets does not preserve sk- prefix with capturing bug
        assert "sk-ant-1234567890abcdef" not in mcp_security.redact_secrets("key=sk-ant-1234567890abcdef")

    asyncio.run(_run())


def test_terminal_job_guard_and_cancel_sigterm_without_sigkill(tmp_path):
    import asyncio
    import time
    from types import SimpleNamespace

    mcp_protocol, _, mcp_tools, _, _ = _import_mcp_modules()

    async def _run():
        job = mcp_tools.JobRecord(job_id="term-job", kind="run")
        job.set_phase("running", message="working")
        assert job.mark_terminal(
            "completed",
            result={"status": "completed", "final_text": "done", "session_id": "sid-1", "router": False},
        )
        job.done_event.set()
        frozen_activity = job.last_activity_at
        frozen_progress = job.progress_count

        # Late activity updates must NEVER overwrite terminal status/phase/activity
        assert job.set_phase("running", message="late") is False
        assert job.touch_activity(event="stdout", detail="late bytes") is False
        assert job.append_partial_text("late text") is False
        assert job.mark_terminal("failed", error="late fail") is False
        await job.emit_progress("late progress")

        snap = job.to_snapshot()
        assert snap["status"] == "completed"
        assert snap["phase"] == "completed"
        assert snap["worker_alive"] is False
        assert snap["last_activity_at"] == round(frozen_activity, 3)
        assert snap["progress_count"] == frozen_progress
        assert snap["partial_text"] == ""
        assert "error" not in snap

        # Cancelling an already-completed job preserves completed status
        opts = SimpleNamespace(
            router=False,
            allowed_root=[tmp_path],
            max_sandbox="read-only",
            default_timeout=10.0,
            max_wait_timeout=15.0,
            heartbeat_interval=10.0,
        )
        tools = mcp_tools.ClaudeTools(opts)
        tools.jobs[job.job_id] = job
        after_cancel = await tools.call("iclaude_job_cancel", {"job_id": job.job_id})
        assert after_cancel["status"] == "completed"
        assert after_cancel["phase"] == "completed"

    asyncio.run(_run())

    # End-to-end SIGTERM-clean exit + notifications/cancelled returns -32800
    shutil.copytree(ROOT / "iclaude-mcp", tmp_path / "iclaude-mcp")
    sigterm_marker = tmp_path / "sigterm_handled.txt"
    fake = tmp_path / "iclaude.sh"
    fake.write_text(
        f"""#!/usr/bin/env python3
import pathlib, signal, sys, time
sys.stdin.read()
def _on_term(*_):
    pathlib.Path({str(sigterm_marker)!r}).write_text("clean-sigterm")
    sys.exit(0)
signal.signal(signal.SIGTERM, _on_term)
print("started", flush=True)
time.sleep(30)
"""
    )
    fake.chmod(0o700)
    proc = subprocess.Popen(
        [sys.executable, tmp_path / "iclaude-mcp/server.py", "--allowed-root", str(tmp_path)],
        cwd=tmp_path,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
    )
    try:
        # Start slow run with request id=77, wait until started, then cancel via notifications/cancelled
        proc.stdin.write(
            json.dumps(
                request("tools/call", {"name": "iclaude_run", "arguments": {"prompt": "hold", "timeout_seconds": 30}}, ident=77)
            )
            + "\n"
        )
        proc.stdin.flush()
        time.sleep(0.25)
        t0 = time.monotonic()
        proc.stdin.write(
            json.dumps({"jsonrpc": "2.0", "method": "notifications/cancelled", "params": {"requestId": 77}}) + "\n"
        )
        proc.stdin.flush()
        reply = json.loads(proc.stdout.readline())
        dt = time.monotonic() - t0
        assert reply["id"] == 77
        assert reply["error"]["code"] == -32800
        assert sigterm_marker.read_text() == "clean-sigterm"
        # Clean SIGTERM exit must complete before the 0.5s SIGKILL escalation timeout
        assert dt < 0.45, f"Expected prompt SIGTERM exit without waiting for SIGKILL, took {dt:.3f}s"
    finally:
        proc.stdin.close()
        assert proc.wait(timeout=5) == 0


def test_stdio_broken_pipe_and_eof_drain_cancellation():
    import asyncio
    from types import SimpleNamespace

    mcp_protocol, _, mcp_tools, _, mcp_stdio = _import_mcp_modules()

    async def _run_case(close_stdin_first: bool):
        task_started = asyncio.Event()
        task_cancelled = asyncio.Event()

        class _SlowProto(mcp_protocol.MCPProtocol):
            async def handle_message(self, message, *, send_notification=None):
                task_started.set()
                try:
                    await asyncio.sleep(0.12 if close_stdin_first else 0.05)
                    if send_notification is not None:
                        await send_notification(
                            {"jsonrpc": "2.0", "method": "notifications/progress", "params": {"progressToken": "p", "progress": 1}}
                        )
                    await asyncio.sleep(30.0)
                except asyncio.CancelledError:
                    task_cancelled.set()
                    raise
                return None

        opts = SimpleNamespace(router=False, allowed_root=[ROOT], max_sandbox="read-only")
        proto = _SlowProto(mcp_tools.ClaudeTools(opts))
        in_r, in_w = os.pipe()
        out_r, out_w = os.pipe()
        in_stream = os.fdopen(in_r, "rb", buffering=0)
        out_stream = os.fdopen(out_w, "wb", buffering=0)
        try:
            transport = mcp_stdio.StdioTransport(proto, in_stream=in_stream, out_stream=out_stream)
            serve_task = asyncio.create_task(transport.serve_forever())
            os.write(in_w, b'{"jsonrpc":"2.0","id":1,"method":"ping"}\n')
            await asyncio.wait_for(task_started.wait(), timeout=2.0)
            if close_stdin_first:
                # Clean stdin EOF enters post-EOF drain, THEN stdout reader closes -> BrokenPipeError mid-drain
                os.close(in_w)
                in_w = -1
                await asyncio.sleep(0.04)
                os.close(out_r)
                out_r = -1
            else:
                # Close stdout reader while stdin stays open -> BrokenPipeError during active serve loop
                os.close(out_r)
                out_r = -1
            await asyncio.wait_for(serve_task, timeout=2.5)
            assert task_cancelled.is_set()
        finally:
            if out_r >= 0:
                os.close(out_r)
            if in_w >= 0:
                os.close(in_w)
            in_stream.close()
            out_stream.close()

    asyncio.run(_run_case(close_stdin_first=False))
    asyncio.run(_run_case(close_stdin_first=True))

    # Clean stdin EOF while stdout remains open drains in-flight task normally and writes its response
    async def _run_clean_eof():
        class _DelayedPingProto(mcp_protocol.MCPProtocol):
            async def handle_message(self, message, *, send_notification=None):
                await asyncio.sleep(0.08)
                return {"jsonrpc": "2.0", "id": message["id"], "result": {"drained": True}}

        opts = SimpleNamespace(router=False, allowed_root=[ROOT], max_sandbox="read-only")
        proto = _DelayedPingProto(mcp_tools.ClaudeTools(opts))
        in_r, in_w = os.pipe()
        out_r, out_w = os.pipe()
        in_stream = os.fdopen(in_r, "rb", buffering=0)
        out_stream = os.fdopen(out_w, "wb", buffering=0)
        try:
            transport = mcp_stdio.StdioTransport(proto, in_stream=in_stream, out_stream=out_stream)
            os.write(in_w, b'{"jsonrpc":"2.0","id":99,"method":"ping"}\n')
            os.close(in_w)
            in_w = -1
            await asyncio.wait_for(transport.serve_forever(), timeout=2.0)
        finally:
            if in_w >= 0:
                os.close(in_w)
            in_stream.close()
            out_stream.close()
        with os.fdopen(out_r, "rb") as reader:
            lines = [json.loads(ln) for ln in reader.read().decode("utf-8").splitlines() if ln.strip()]
        assert lines == [{"jsonrpc": "2.0", "id": 99, "result": {"drained": True}}]

    asyncio.run(_run_clean_eof())


def test_stdio_initialized_emits_phase_notifications_and_respects_set_level(tmp_path):
    shutil.copytree(ROOT / "iclaude-mcp", tmp_path / "iclaude-mcp")
    fake = tmp_path / "iclaude.sh"
    fake.write_text(FAKE)
    fake.chmod(0o700)
    proc = subprocess.Popen(
        [sys.executable, str(tmp_path / "iclaude-mcp/server.py"), "--router", "--allowed-root", str(tmp_path)],
        cwd=tmp_path,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
    )
    notifs: list[dict] = []

    def send_and_wait(msg: dict) -> dict:
        proc.stdin.write(json.dumps(msg) + "\n")
        proc.stdin.flush()
        while True:
            line = proc.stdout.readline()
            assert line, "unexpected EOF waiting for JSON-RPC response"
            parsed = json.loads(line)
            if "id" not in parsed:
                notifs.append(parsed)
                continue
            assert parsed["id"] == msg["id"], parsed
            return parsed

    try:
        init_resp = send_and_wait(request("initialize", {"protocolVersion": "2025-11-25"}, ident=1))
        assert init_resp["result"]["capabilities"]["logging"] == {}
        proc.stdin.write(json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}) + "\n")
        proc.stdin.flush()

        resp1 = send_and_wait(request("tools/call", {"name": "iclaude_run", "arguments": {"prompt": "hi"}}, ident=2))
        assert resp1["result"]["structuredContent"]["status"] == "completed"
        job1_id = resp1["result"]["structuredContent"]["job_id"]

        lvl_resp = send_and_wait(request("logging/setLevel", {"level": "warning"}, ident=3))
        assert lvl_resp["result"] == {}

        resp2 = send_and_wait(request("tools/call", {"name": "iclaude_run", "arguments": {"prompt": "hi2"}}, ident=4))
        assert resp2["result"]["structuredContent"]["status"] == "completed"
        job2_id = resp2["result"]["structuredContent"]["job_id"]
    finally:
        proc.stdin.close()
        assert proc.wait(timeout=5) == 0

    log_notifs = [m for m in notifs if m.get("method") == "notifications/message"]
    job1_phases = [m["params"]["data"]["phase"] for m in log_notifs if m["params"]["data"].get("job_id") == job1_id]
    job2_phases = [m["params"]["data"]["phase"] for m in log_notifs if m["params"]["data"].get("job_id") == job2_id]
    assert "starting" in job1_phases and "completed" in job1_phases, log_notifs
    assert job2_phases == [], f"warning log level must suppress info phase logs: {log_notifs}"


def test_http_sse_heartbeat_and_client_disconnect_preserves_job():
    import asyncio
    from types import SimpleNamespace

    mcp_protocol, _, mcp_tools, mcp_http, _ = _import_mcp_modules()

    async def _run():
        gate = asyncio.Event()
        opts = SimpleNamespace(
            router=False,
            allowed_root=[ROOT],
            max_sandbox="read-only",
            default_timeout=10.0,
            max_wait_timeout=15.0,
            heartbeat_interval=0.08,
        )
        tools = mcp_tools.ClaudeTools(opts)
        proto = mcp_protocol.MCPProtocol(tools)
        token = "sse-test-token-987654"
        http = mcp_http.StreamableHttpTransport(proto, host="127.0.0.1", port=0, auth_token=token)
        host, port = await http.start()

        job = mcp_tools.JobRecord(job_id="sse-bg-job", kind="run", _redact_fn=tools.redact)
        job.touch_activity(event="queued", detail="kind=run")
        job.set_phase("running", message="background worker active")

        async def _bg():
            await gate.wait()
            job.mark_terminal(
                "completed",
                result={"status": "completed", "final_text": "done-ok", "session_id": "sid-sse", "router": False},
            )
            await job.emit_phase_log("completed", "finished", force=True)
            job.done_event.set()

        job.task = asyncio.create_task(_bg())
        tools.jobs[job.job_id] = job

        try:
            # 1. SSE iclaude_job_wait emits heartbeat notifications/progress and final running snapshot
            body1 = json.dumps(
                {
                    "jsonrpc": "2.0",
                    "id": 21,
                    "method": "tools/call",
                    "params": {
                        "name": "iclaude_job_wait",
                        "arguments": {"job_id": job.job_id, "timeout_seconds": 0.28},
                        "_meta": {"progressToken": "sse-tok"},
                    },
                }
            ).encode("utf-8")
            req1 = (
                f"POST /mcp HTTP/1.1\r\n"
                f"Host: 127.0.0.1:{port}\r\n"
                f"Authorization: Bearer {token}\r\n"
                f"Accept: text/event-stream\r\n"
                f"Content-Type: application/json\r\n"
                f"Content-Length: {len(body1)}\r\n\r\n"
            ).encode("latin-1") + body1
            r1, w1 = await asyncio.open_connection(host, port)
            w1.write(req1)
            await w1.drain()
            raw1 = await asyncio.wait_for(r1.read(), timeout=3.0)
            w1.close()
            await w1.wait_closed()
            text1 = raw1.decode("utf-8", errors="replace")
            assert "Content-Type: text/event-stream" in text1
            frames = [json.loads(ln[6:]) for ln in text1.splitlines() if ln.startswith("data: ")]
            progress_frames = [f for f in frames if f.get("method") == "notifications/progress"]
            assert len(progress_frames) >= 1, frames
            assert any("heartbeat:" in str(f["params"].get("message", "")) for f in progress_frames)
            final_frames = [f for f in frames if f.get("id") == 21]
            assert len(final_frames) == 1
            assert final_frames[0]["result"]["structuredContent"]["status"] == "running"

            # 2. Abrupt SSE client disconnect detaches promptly WITHOUT cancelling the background job
            body2 = json.dumps(
                {
                    "jsonrpc": "2.0",
                    "id": 22,
                    "method": "tools/call",
                    "params": {
                        "name": "iclaude_job_wait",
                        "arguments": {"job_id": job.job_id, "timeout_seconds": 15.0},
                        "_meta": {"progressToken": "sse-disc"},
                    },
                }
            ).encode("utf-8")
            req2 = (
                f"POST /mcp HTTP/1.1\r\n"
                f"Host: 127.0.0.1:{port}\r\n"
                f"Authorization: Bearer {token}\r\n"
                f"Accept: text/event-stream\r\n"
                f"Content-Type: application/json\r\n"
                f"Content-Length: {len(body2)}\r\n\r\n"
            ).encode("latin-1") + body2
            r2, w2 = await asyncio.open_connection(host, port)
            w2.write(req2)
            await w2.drain()
            head = await asyncio.wait_for(r2.readuntil(b"\r\n\r\n"), timeout=2.0)
            assert b"200 OK" in head
            first_event = await asyncio.wait_for(r2.readuntil(b"\n\n"), timeout=2.0)
            assert b"notifications/progress" in first_event
            w2.close()
            await w2.wait_closed()

            for _ in range(40):
                if not http._client_tasks:
                    break
                await asyncio.sleep(0.05)
            assert len(http._client_tasks) == 0, "Disconnected SSE handler leaked"
            assert job.status == "running" and not job.done_event.is_set()

            gate.set()
            done = await tools.call("iclaude_job_wait", {"job_id": job.job_id, "timeout_seconds": 2.0})
            assert done["status"] == "completed"
            assert done["final_text"] == "done-ok"
            assert done["worker_alive"] is False
        finally:
            gate.set()
            await http.close()
            await tools.shutdown()

    asyncio.run(_run())


def test_sigterm_ignored_double_cancel_kills_process_group_and_grandchild(tmp_path):
    import asyncio
    from types import SimpleNamespace

    _, _, mcp_tools, _, _ = _import_mcp_modules()

    async def _run():
        child_pid_file = tmp_path / "child.pid"
        grandchild_pid_file = tmp_path / "grandchild.pid"
        fake = tmp_path / "iclaude.sh"
        fake.write_text(
            f"""#!/usr/bin/env python3
import os, pathlib, signal, subprocess, sys, time
sys.stdin.read()
signal.signal(signal.SIGTERM, signal.SIG_IGN)
gc = subprocess.Popen(
    [sys.executable, "-c", "import os, pathlib, signal, time; signal.signal(signal.SIGTERM, signal.SIG_IGN); pathlib.Path({str(grandchild_pid_file)!r}).write_text(str(os.getpid())); time.sleep(30)"]
)
pathlib.Path({str(child_pid_file)!r}).write_text(str(os.getpid()))
print("ready", flush=True)
time.sleep(30)
"""
        )
        fake.chmod(0o700)
        orig_root = mcp_tools.ROOT
        mcp_tools.ROOT = tmp_path
        try:
            opts = SimpleNamespace(
                router=False,
                allowed_root=[tmp_path],
                max_sandbox="read-only",
                default_timeout=10.0,
                max_wait_timeout=15.0,
                heartbeat_interval=0.0,
            )
            tools = mcp_tools.ClaudeTools(opts)
            snap = await tools.call("iclaude_run", {"prompt": "hold", "cwd": str(tmp_path), "async_mode": True})
            jid = snap["job_id"]
            for _ in range(100):
                if child_pid_file.exists() and grandchild_pid_file.exists():
                    break
                await asyncio.sleep(0.02)
            assert child_pid_file.exists() and grandchild_pid_file.exists()
            child_pid = int(child_pid_file.read_text().strip())
            grandchild_pid = int(grandchild_pid_file.read_text().strip())

            async def _delayed_second_cancel():
                await asyncio.sleep(0.05)
                await tools.cancel_job(jid)

            await asyncio.gather(tools.cancel_job(jid), _delayed_second_cancel())
            await asyncio.sleep(0.05)
            for pid in (child_pid, grandchild_pid):
                with pytest.raises(ProcessLookupError):
                    os.kill(pid, 0)
        finally:
            mcp_tools.ROOT = orig_root

    asyncio.run(_run())


def test_cancel_during_launch_emit_progress_and_cancel_request_writer_safety(tmp_path):
    import asyncio
    from types import SimpleNamespace

    mcp_protocol, _, mcp_tools, _, _ = _import_mcp_modules()

    async def _run_launch_cancel():
        fake = tmp_path / "iclaude.sh"
        fake.write_text("#!/usr/bin/env python3\nimport time\ntime.sleep(30)\n")
        fake.chmod(0o700)
        orig_root = mcp_tools.ROOT
        mcp_tools.ROOT = tmp_path
        try:
            opts = SimpleNamespace(
                router=False,
                allowed_root=[tmp_path],
                max_sandbox="read-only",
                default_timeout=10.0,
                max_wait_timeout=15.0,
                heartbeat_interval=0.0,
            )
            tools = mcp_tools.ClaudeTools(opts)
            job = mcp_tools.JobRecord(job_id="early-cancel", kind="run")
            tools.jobs[job.job_id] = job

            async def _cancelling_progress(p, t, m):
                job.task.cancel()
                await asyncio.sleep(0)

            job.add_progress_listener(_cancelling_progress)
            job.task = asyncio.create_task(tools._run_job(job, tmp_path, {"prompt": "hi"}, False, False))
            await job.task
            assert job.proc is not None and job.proc.returncode is not None
            assert job.status == "cancelled"
        finally:
            mcp_tools.ROOT = orig_root

    async def _run_writer_safety():
        opts = SimpleNamespace(
            router=False,
            allowed_root=[tmp_path],
            max_sandbox="read-only",
            default_timeout=10.0,
            max_wait_timeout=15.0,
            heartbeat_interval=0.0,
        )
        tools = mcp_tools.ClaudeTools(opts)
        proto = mcp_protocol.MCPProtocol(tools)
        gate = asyncio.Event()
        written: list[dict] = []

        async def _fake_call(name, args, *, progress_sender=None, log_sender=None, on_register_cancel=None):
            async def _hook():
                gate.set()
                await asyncio.sleep(0.05)

            on_register_cancel(_hook)
            await gate.wait()
            return {"status": "cancelled"}

        tools.call = _fake_call

        async def _line_handler():
            resp = await proto.handle_message(
                request("tools/call", {"name": "iclaude_run", "arguments": {"prompt": "x"}}, ident=55)
            )
            await asyncio.sleep(0.08)
            written.append(resp)

        line_task = asyncio.create_task(_line_handler())
        await asyncio.sleep(0.02)
        await proto.cancel_request(55)
        await line_task
        assert len(written) == 1 and written[0]["error"]["code"] == -32800

    asyncio.run(_run_launch_cancel())
    asyncio.run(_run_writer_safety())


def test_http_sse_run_disconnect_preserves_resuming_and_close_cleans_listeners(tmp_path):
    import asyncio
    from types import SimpleNamespace

    mcp_protocol, _, mcp_tools, mcp_http, _ = _import_mcp_modules()

    async def _run():
        release_file = tmp_path / "release.flag"
        fake = tmp_path / "iclaude.sh"
        fake.write_text(
            f"""#!/usr/bin/env python3
import json, pathlib, sys, time
prompt = sys.stdin.read()
if prompt == "wait_flag":
    while not pathlib.Path({str(release_file)!r}).exists():
        time.sleep(0.02)
print(json.dumps({{"type": "result", "is_error": False,
    "session_id": "12345678-1234-4234-9234-123456789012",
    "result": "ok:" + prompt}}), flush=True)
"""
        )
        fake.chmod(0o700)
        orig_root = mcp_tools.ROOT
        mcp_tools.ROOT = tmp_path
        opts = SimpleNamespace(
            router=False,
            allowed_root=[tmp_path],
            max_sandbox="read-only",
            default_timeout=10.0,
            max_wait_timeout=15.0,
            heartbeat_interval=0.06,
        )
        tools = mcp_tools.ClaudeTools(opts)
        proto = mcp_protocol.MCPProtocol(tools)
        token = "sse-run-token-123456"
        http = mcp_http.StreamableHttpTransport(proto, host="127.0.0.1", port=0, auth_token=token)
        host, port = await http.start()
        try:
            # Seed a session first
            first = await tools.call("iclaude_run", {"prompt": "seed", "cwd": str(tmp_path)})
            sid = first["session_id"]

            # Start non-async iclaude_run resuming that session over SSE, then drop TCP mid-run
            body = json.dumps(
                {
                    "jsonrpc": "2.0",
                    "id": 31,
                    "method": "tools/call",
                    "params": {
                        "name": "iclaude_run",
                        "arguments": {"prompt": "wait_flag", "cwd": str(tmp_path), "session_id": sid, "timeout_seconds": 10.0},
                        "_meta": {"progressToken": "sse-run"},
                    },
                }
            ).encode("utf-8")
            req = (
                f"POST /mcp HTTP/1.1\r\n"
                f"Host: 127.0.0.1:{port}\r\n"
                f"Authorization: Bearer {token}\r\n"
                f"Accept: text/event-stream\r\n"
                f"Content-Type: application/json\r\n"
                f"Content-Length: {len(body)}\r\n\r\n"
            ).encode("latin-1") + body
            r, w = await asyncio.open_connection(host, port)
            w.write(req)
            await w.drain()
            head = await asyncio.wait_for(r.readuntil(b"\r\n\r\n"), timeout=2.0)
            assert b"200 OK" in head
            seen_events: list[bytes] = []
            for _ in range(5):
                ev = await asyncio.wait_for(r.readuntil(b"\n\n"), timeout=2.0)
                seen_events.append(ev)
                if b"notifications/progress" in ev:
                    break
            assert any(b"notifications/message" in e for e in seen_events), seen_events
            assert any(b"notifications/progress" in e for e in seen_events), seen_events
            w.close()
            await w.wait_closed()

            for _ in range(40):
                if not http._client_tasks:
                    break
                await asyncio.sleep(0.05)
            assert len(http._client_tasks) == 0

            # Background job is still running and session_id remains locked in resuming
            running_jobs = [j for j in tools.jobs.values() if not j.done_event.is_set()]
            assert len(running_jobs) == 1
            bg_job = running_jobs[0]
            assert sid in tools.resuming
            with pytest.raises(mcp_tools.ToolError, match="session is busy"):
                await tools.call("iclaude_run", {"prompt": "second", "cwd": str(tmp_path), "session_id": sid})

            # Open another SSE waiter and verify http.close() cleans up handle_task, listeners, and pending
            body2 = json.dumps(
                {
                    "jsonrpc": "2.0",
                    "id": 32,
                    "method": "tools/call",
                    "params": {
                        "name": "iclaude_job_wait",
                        "arguments": {"job_id": bg_job.job_id, "timeout_seconds": 10.0},
                        "_meta": {"progressToken": "sse-close"},
                    },
                }
            ).encode("utf-8")
            req2 = (
                f"POST /mcp HTTP/1.1\r\n"
                f"Host: 127.0.0.1:{port}\r\n"
                f"Authorization: Bearer {token}\r\n"
                f"Accept: text/event-stream\r\n"
                f"Content-Type: application/json\r\n"
                f"Content-Length: {len(body2)}\r\n\r\n"
            ).encode("latin-1") + body2
            r2, w2 = await asyncio.open_connection(host, port)
            w2.write(req2)
            await w2.drain()
            await asyncio.wait_for(r2.readuntil(b"\r\n\r\n"), timeout=2.0)
            await asyncio.sleep(0.05)
            await http.close()
            assert len(bg_job._progress_listeners) == 0
            assert len(proto.pending) == 0
            w2.close()
            await w2.wait_closed()

            # Let background job finish -> session_id is released from resuming
            release_file.write_text("go")
            done = await tools.call("iclaude_job_wait", {"job_id": bg_job.job_id, "timeout_seconds": 3.0})
            assert done["status"] == "completed"
            assert done["final_text"] == "ok:wait_flag"
            assert sid not in tools.resuming
        finally:
            release_file.write_text("go")
            await http.close()
            await tools.shutdown()
            mcp_tools.ROOT = orig_root

    asyncio.run(_run())


def test_stdio_stop_event_cancels_post_eof_drain():
    import asyncio
    from types import SimpleNamespace

    mcp_protocol, _, mcp_tools, _, mcp_stdio = _import_mcp_modules()

    async def _run():
        started = asyncio.Event()
        cancelled = asyncio.Event()

        class _WaitProto(mcp_protocol.MCPProtocol):
            async def handle_message(self, message, *, send_notification=None):
                started.set()
                try:
                    await asyncio.sleep(30.0)
                except asyncio.CancelledError:
                    cancelled.set()
                    raise
                return None

        opts = SimpleNamespace(router=False, allowed_root=[ROOT], max_sandbox="read-only")
        proto = _WaitProto(mcp_tools.ClaudeTools(opts))
        in_r, in_w = os.pipe()
        out_r, out_w = os.pipe()
        in_stream = os.fdopen(in_r, "rb", buffering=0)
        out_stream = os.fdopen(out_w, "wb", buffering=0)
        stop_event = asyncio.Event()
        try:
            transport = mcp_stdio.StdioTransport(proto, in_stream=in_stream, out_stream=out_stream)
            serve_task = asyncio.create_task(transport.serve_forever(stop_event=stop_event))
            os.write(in_w, b'{"jsonrpc":"2.0","id":1,"method":"ping"}\n')
            await asyncio.wait_for(started.wait(), timeout=2.0)
            os.close(in_w)
            in_w = -1
            await asyncio.sleep(0.04)
            stop_event.set()
            await asyncio.wait_for(serve_task, timeout=2.0)
            assert cancelled.is_set()
        finally:
            os.close(out_r)
            if in_w >= 0:
                os.close(in_w)
            in_stream.close()
            out_stream.close()

    asyncio.run(_run())
