"""Claude-specific tool schemas, launcher boundary and bounded job lifetime."""

import asyncio
import contextlib
import json
import math
import os
from pathlib import Path
import re
import signal
import uuid

ROOT = Path(__file__).resolve().parents[1]
BIN = ROOT / ".nvm-isolated/npm-global/bin"
ROUTER = ROOT / ".claude-isolated/router.json"
STRING = {"type": "string", "minLength": 1}
BOOL = {"type": "boolean"}
TIMEOUT = {"type": "number", "exclusiveMinimum": 0, "maximum": 3600}
# Keep the allowlist aligned with the pinned CLI. Claude silently lowers
# xhigh on 4.6 and accepts arbitrary model strings without verifying them.
EFFORTS = ["low", "medium", "high", "xhigh", "max"]
EFFORTS_46 = ["low", "medium", "high", "max"]
ALIASES = ["sonnet", "opus", "haiku"]
NATIVE_EFFORTS = {
    "sonnet": EFFORTS,
    "opus": EFFORTS,
    "haiku": [],
    "claude-sonnet-4-6": EFFORTS_46,
    "claude-opus-4-6": EFFORTS_46,
    "claude-opus-4-7": EFFORTS,
    "claude-opus-4-8": EFFORTS,
    "claude-opus-5": EFFORTS,
    "claude-opus-5-5": EFFORTS,
    "claude-sonnet-5": EFFORTS,
    "claude-sonnet-5-5": EFFORTS,
    "claude-haiku-5-5": EFFORTS,
    "claude-fable-5-1": EFFORTS,
}
RUN = {
    "prompt": STRING,
    "cwd": STRING,
    "model": STRING,
    "reasoning_effort": {
        "type": "string",
        "enum": EFFORTS,
        "description": "Optional. Use a level advertised by iclaude_list_models for this model and route.",
    },
    "router": BOOL,
    "async_mode": BOOL,
    "timeout_seconds": TIMEOUT,
}


def tool(name, description, properties, required=()):
    return {
        "name": "iclaude_" + name,
        "description": description,
        "inputSchema": {
            "type": "object",
            "properties": properties,
            "required": list(required),
            "additionalProperties": False,
        },
    }


TOOLS = {
    t["name"]: t
    for t in [
        tool(
            "run",
            "Run Claude in cwd. Use router=true for CCR. Defaults to read-only. "
            "Resume a session by ID. Timeout promotes to a background job.",
            {
                **RUN,
                "session_id": STRING,
                "sandbox": {"type": "string", "enum": ["read-only", "workspace-write"]},
            },
            ["prompt"],
        ),
        tool("review", "Review files named in the prompt or a supplied diff, read-only.", RUN, ["prompt"]),
        tool("sessions", "List resumable sessions from this server for cwd.", {"cwd": STRING}),
        tool("list_models", "List native and CCR models with supported reasoning effort levels.", {}),
        tool("status", "Inspect launcher availability, routing, access policy and active job count.", {}),
        tool("job_status", "Inspect a job or list recent jobs.", {"job_id": STRING}),
        tool(
            "job_wait",
            "Wait for a job without cancelling it at timeout.",
            {"job_id": STRING, "timeout_seconds": TIMEOUT},
            ["job_id"],
        ),
        tool("job_cancel", "Stop a running Claude process group.", {"job_id": STRING}, ["job_id"]),
    ]
}


class ToolError(Exception):
    pass


def validate(name, args):
    schema = TOOLS[name]["inputSchema"]
    if args.keys() - schema["properties"].keys() or set(schema["required"]) - args.keys():
        raise ToolError("missing or unexpected argument")
    for key, value in args.items():
        spec = schema["properties"][key]
        if spec["type"] == "boolean":
            valid = isinstance(value, bool)
        elif spec["type"] == "number":
            valid = type(value) in (float, int) and 0 < value <= spec["maximum"] and math.isfinite(value)
        else:
            valid = isinstance(value, str) and value.strip() and "\0" not in value
            if "enum" in spec:
                valid = valid and value in spec["enum"]
        if not valid:
            raise ToolError(f"invalid {key}")


def router_models():
    if not ROUTER.is_file():
        return {}, None
    try:
        config = json.loads(ROUTER.read_text())
        levels = {}
        for provider in config["Providers"]:
            transform = provider.get("transformer") or {}
            for model in provider["models"]:
                if not isinstance(model, str):
                    continue
                # CCR 2.0 preserves output_config.effort only for Anthropic
                # pass-through. A per-model transformer can break that path.
                passthrough = (
                    transform.get("use") == ["Anthropic"]
                    and transform.get(model, {}).get("use") in (None, [], ["Anthropic"])
                    and model.startswith("claude-")
                )
                key = f"{provider['name']},{model}"
                levels[key] = NATIVE_EFFORTS.get(model, []) if passthrough else []
        return levels, config.get("Router", {}).get("default")
    except (OSError, KeyError, TypeError, ValueError, AttributeError):
        raise ToolError("invalid router configuration") from None


def models():
    routed, _ = router_models()
    return {
        "aliases": ALIASES,
        "router_models": list(routed),
        "models": [
            {"model": model, "router": router, "supported_reasoning_efforts": levels}
            for router, catalog in [(False, NATIVE_EFFORTS), (True, routed)]
            for model, levels in catalog.items()
        ],
    }


def effort_model(args, router, previous):
    catalog, default = router_models() if router else (NATIVE_EFFORTS, None)
    model = args.get("model", previous if "session_id" in args else default)
    if not isinstance(model, str):
        raise ToolError("reasoning_effort requires a known model. Specify model from iclaude_list_models.")
    if args["reasoning_effort"] not in catalog.get(model, []):
        raise ToolError("unsupported reasoning_effort for this model and route. Check iclaude_list_models.")
    return model


async def launch(cwd, args, router, review):
    writable = args.get("sandbox") == "workspace-write"
    tools = "Read,Grep,Glob" + (",Edit,Write" if writable else "")
    cmd = [str(ROOT / "iclaude.sh"), "--no-test", "--per-project-home"]
    if not (ROOT / ".claude_config").is_file():
        cmd.append("--no-proxy")
    if router:
        cmd.append("--router")
    cmd += [
        "--",
        "--print",
        "--output-format",
        "json",
        "--restricted",
        "--strict-mcp-config",
        "--disable-slash-commands",
        "--permission-mode",
        "acceptEdits" if writable else "dontAsk",
        "--permission-prompts",
        "none",
        "--tools",
        tools,
        "--allowedTools",
        tools,
    ]
    if "model" in args:
        cmd += ["--model", args["model"]]
    if "reasoning_effort" in args:
        cmd += ["--effort", args["reasoning_effort"]]
    if "session_id" in args:
        cmd += ["--resume", args["session_id"]]
    prompt = args["prompt"]
    if review:
        prompt = (
            "Review the following code or files. Report defects with locations, impact and "
            "suggested fixes. Do not edit files.\n" + prompt
        )
    env = dict(os.environ, ICLAUDE_MCP_DEPTH="1")
    for key in ("CLAUDECODE", "CLAUDE_PATH", "CLAUDE_CONFIG_DIR", "CLAUDE_CODE_ENTRYPOINT"):
        env.pop(key, None)
    proc = await asyncio.create_subprocess_exec(
        *cmd,
        cwd=cwd,
        env=env,
        start_new_session=True,
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.DEVNULL,
    )
    try:
        stdout, _ = await proc.communicate(prompt.encode())
    except asyncio.CancelledError:
        with contextlib.suppress(ProcessLookupError):
            os.killpg(proc.pid, signal.SIGTERM)
            await asyncio.sleep(0.3)
            os.killpg(proc.pid, signal.SIGKILL)
        await proc.wait()
        raise
    # The wrapper and CCR can print diagnostics before or after Claude JSON.
    for line in reversed(stdout.splitlines()):
        if not line.startswith(b"{"):
            continue
        try:
            data = json.loads(line)
        except ValueError:
            continue
        if data.get("type") == "result":
            if proc.returncode or data.get("is_error") or not isinstance(data.get("result"), str):
                raise ToolError("Claude request failed. Check authentication and route availability.")
            return {
                "status": "completed",
                "final_text": data["result"],
                "session_id": str(uuid.UUID(data["session_id"])),
                "router": router,
            }
    if b"Common Claude setup required" in stdout:
        raise ToolError("Claude login required. Complete onboarding in interactive iclaude.")
    if b"Requested MCP router unavailable" in stdout:
        raise ToolError("Requested MCP router unavailable")
    raise ToolError(f"Launcher returned no Claude result (exit {proc.returncode}). Check runtime and route.")


class ClaudeTools:
    def __init__(self, options):
        self.options = options
        self.jobs = {}
        self.sessions = {}
        self.resuming = set()
        self.slots = asyncio.Semaphore(4)

    def workspace(self, args):
        path = Path(args.get("cwd", ".")).resolve()
        if not path.is_dir() or not any(path.is_relative_to(r) for r in self.options.allowed_root):
            raise ToolError("allowed_root_violation")
        return path

    async def execute(self, cwd, args, router, review):
        async with self.slots:
            try:
                result = await launch(cwd, args, router, review)
            except ToolError as exc:
                return {"status": "failed", "error": str(exc)}
            except (OSError, ValueError, KeyError, TypeError, AttributeError):
                return {"status": "failed", "error": "Invalid Claude runtime or result"}
            previous = self.sessions.get(args.get("session_id"))
            model = args.get("model", previous[2] if previous else None)
            self.sessions[result["session_id"]] = (cwd, router, model)
            return result

    @staticmethod
    def snapshot(job_id, job):
        if job.cancelled():
            result = {"status": "cancelled"}
        elif job.done():
            result = job.result()
        else:
            result = {"status": "running"}
        return {"job_id": job_id, **result}

    async def shutdown(self):
        for job in self.jobs.values():
            job.cancel()
        await asyncio.gather(*self.jobs.values(), return_exceptions=True)

    async def call(self, name, args):
        validate(name, args)
        if name == "iclaude_status":
            return {
                "router": self.options.router,
                "claude_executable": os.access(BIN / "claude", os.X_OK),
                "router_installed": ROUTER.is_file() and os.access(BIN / "ccr", os.X_OK),
                "max_sandbox": self.options.max_sandbox,
                "default_sandbox": "read-only",
                "active_jobs": sum(not j.done() for j in self.jobs.values()),
            }
        if name == "iclaude_list_models":
            return models()
        if name == "iclaude_sessions":
            cwd = self.workspace(args)
            return {
                "sessions": [
                    {"session_id": sid, "router": route}
                    for sid, (path, route, _) in self.sessions.items()
                    if path == cwd
                ]
            }
        timeout = args.get("timeout_seconds", 120)
        if name.startswith("iclaude_job_"):
            if "job_id" not in args:
                return {
                    "jobs": [
                        {"job_id": key, "status": self.snapshot(key, task)["status"]}
                        for key, task in self.jobs.items()
                    ]
                }
            key = args["job_id"]
            if key not in self.jobs:
                raise ToolError("unknown job")
            job = self.jobs[key]
            if name == "iclaude_job_cancel":
                job.cancel()
                await asyncio.wait([job])
            if name == "iclaude_job_wait":
                await asyncio.wait([job], timeout=timeout)
            return self.snapshot(key, job)

        cwd = self.workspace(args)
        router = args.get("router", self.options.router)
        session_id = args.get("session_id")
        if session_id in self.resuming:
            raise ToolError("session is busy")
        previous = self.sessions.get(session_id)
        if session_id and (not previous or previous[:2] != (cwd, router)):
            raise ToolError("unknown session for workspace and route")
        if "reasoning_effort" in args:
            args = dict(args, model=effort_model(args, router, previous[2] if previous else None))
        if "model" in args and not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._:/,-]*", args["model"]):
            raise ToolError("invalid model")
        if args.get("sandbox") == "workspace-write" and self.options.max_sandbox != "workspace-write":
            raise ToolError("workspace writes disabled")
        if len(self.jobs) >= 32:
            finished = next((k for k, task in self.jobs.items() if task.done()), None)
            if finished is None:
                raise ToolError("job limit reached")
            del self.jobs[finished]
        key = uuid.uuid4().hex
        job = asyncio.create_task(self.execute(cwd, args, router, name == "iclaude_review"))
        self.jobs[key] = job
        if session_id:
            self.resuming.add(session_id)
            job.add_done_callback(lambda _: self.resuming.discard(session_id))
        if not args.get("async_mode"):
            try:
                await asyncio.wait([job], timeout=timeout)
            except asyncio.CancelledError:
                job.cancel()
                await asyncio.wait([job])
                raise
        return self.snapshot(key, job)
