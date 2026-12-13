"""Claude-specific tool schemas, launcher boundary, telemetry, and bounded job lifetime."""

from __future__ import annotations

import asyncio
import collections
import contextlib
from dataclasses import dataclass, field
import json
import math
import os
from pathlib import Path
import re
import signal
import time
from typing import Any, Awaitable, Callable
import uuid

from security import collect_env_secrets, redact_secrets

ProgressSender = Callable[[float, float | None, str], Awaitable[None]]
LogSender = Callable[[str, str, dict[str, Any] | None], Awaitable[None]]
CancelHook = Callable[[], Awaitable[None]]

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


def tool(name: str, description: str, properties: dict[str, Any], required: tuple[str, ...] | list[str] = ()) -> dict[str, Any]:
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


def validate(name: str, args: dict[str, Any]) -> None:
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
            valid = isinstance(value, str) and bool(value.strip()) and "\0" not in value
            if "enum" in spec:
                valid = valid and value in spec["enum"]
        if not valid:
            raise ToolError(f"invalid {key}")


def router_models() -> tuple[dict[str, list[str]], str | None]:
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


def models() -> dict[str, Any]:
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


def effort_model(args: dict[str, Any], router: bool, previous: str | None) -> str:
    catalog, default = router_models() if router else (NATIVE_EFFORTS, None)
    model = args.get("model", previous if "session_id" in args else default)
    if not isinstance(model, str):
        raise ToolError("reasoning_effort requires a known model. Specify model from iclaude_list_models.")
    if args["reasoning_effort"] not in catalog.get(model, []):
        raise ToolError("unsupported reasoning_effort for this model and route. Check iclaude_list_models.")
    return model


@dataclass
class JobRecord:
    job_id: str
    kind: str
    status: str = "running"  # running | completed | failed | cancelled
    phase: str = "queued"
    created_at: float = field(default_factory=time.time)
    started_at: float = field(default_factory=time.monotonic)
    finished_at: float | None = None
    last_activity_mono: float = field(default_factory=time.monotonic)
    last_activity_at: float = field(default_factory=time.time)
    progress_count: int = 0
    last_progress_message: str | None = None
    partial_text: str = ""
    recent_activity: collections.deque[dict[str, Any]] = field(
        default_factory=lambda: collections.deque(maxlen=10)
    )
    effective_timeout_seconds: float | None = None
    timeout_clamped: bool = False
    result: dict[str, Any] | None = None
    error: str | None = None
    done_event: asyncio.Event = field(default_factory=asyncio.Event)
    task: asyncio.Task[None] | None = None
    proc: asyncio.subprocess.Process | None = None
    _redact_fn: Callable[[str], str] = field(default=redact_secrets)
    _terminal: bool = False
    _cancel_requested: bool = False
    _progress_listeners: list[ProgressSender] = field(default_factory=list)
    _log_listeners: list[LogSender] = field(default_factory=list)
    _last_log_emit_at: float = 0.0
    _last_logged_phase: str | None = None
    _log_throttle_seconds: float = 2.0

    def is_terminal(self) -> bool:
        return self._terminal or self.done_event.is_set() or self.status != "running"

    @property
    def elapsed_seconds(self) -> float:
        end = self.finished_at if self.finished_at is not None else time.monotonic()
        return round(max(0.0, end - self.started_at), 3)

    @property
    def seconds_since_last_activity(self) -> float:
        end = self.finished_at if self.finished_at is not None else time.monotonic()
        return round(max(0.0, end - self.last_activity_mono), 3)

    @property
    def worker_alive(self) -> bool:
        if self.is_terminal():
            return False
        if self.proc is not None:
            return self.proc.returncode is None
        return self.task is not None and not self.task.done()

    def add_progress_listener(self, sender: ProgressSender | None) -> None:
        if sender is not None and sender not in self._progress_listeners:
            self._progress_listeners.append(sender)

    def remove_progress_listener(self, sender: ProgressSender | None) -> None:
        if sender is not None and sender in self._progress_listeners:
            self._progress_listeners.remove(sender)

    def add_log_listener(self, sender: LogSender | None) -> None:
        if sender is not None and sender not in self._log_listeners:
            self._log_listeners.append(sender)

    def remove_log_listener(self, sender: LogSender | None) -> None:
        if sender is not None and sender in self._log_listeners:
            self._log_listeners.remove(sender)

    def touch_activity(self, *, event: str | None = None, detail: str = "") -> bool:
        if self.is_terminal():
            return False
        self.last_activity_mono = time.monotonic()
        self.last_activity_at = time.time()
        if event:
            entry: dict[str, Any] = {"ts": round(self.last_activity_at, 3), "event": event}
            if detail:
                entry["detail"] = self._redact_fn(detail)[:160]
            self.recent_activity.append(entry)
        return True

    def set_phase(self, new_phase: str, *, message: str | None = None) -> bool:
        if self.is_terminal():
            return False
        changed = new_phase != self.phase
        self.phase = new_phase
        clean_msg = self._redact_fn(message) if message else None
        self.touch_activity(
            event="phase",
            detail=f"{new_phase}: {clean_msg}" if clean_msg else new_phase,
        )
        if clean_msg:
            self.last_progress_message = clean_msg
        return changed

    def append_partial_text(self, text: str) -> bool:
        if self.is_terminal() or not text:
            return False
        self.partial_text += self._redact_fn(text)
        return True

    async def emit_progress(
        self,
        message: str,
        *,
        is_heartbeat: bool = False,
        target_sender: ProgressSender | None = None,
    ) -> None:
        if self.is_terminal():
            return
        clean = self._redact_fn(message)
        self.progress_count += 1
        if not is_heartbeat:
            self.last_activity_mono = time.monotonic()
            self.last_activity_at = time.time()
            self.last_progress_message = clean
        senders = [target_sender] if target_sender is not None else list(self._progress_listeners)
        for sender in senders:
            with contextlib.suppress(Exception):
                await sender(float(self.progress_count), None, clean)

    async def emit_phase_log(
        self,
        phase: str,
        message: str | None = None,
        *,
        force: bool = False,
    ) -> None:
        if not self._log_listeners:
            return
        now = time.monotonic()
        if not force and phase == self._last_logged_phase:
            return
        if not force and self._last_log_emit_at > 0.0 and (now - self._last_log_emit_at) < self._log_throttle_seconds:
            return
        self._last_logged_phase = phase
        self._last_log_emit_at = now
        text = self._redact_fn(message or f"job {self.job_id} ({self.kind}) phase={phase}")
        data: dict[str, Any] = {
            "job_id": self.job_id,
            "kind": self.kind,
            "status": self.status,
            "phase": phase,
            "elapsed_seconds": self.elapsed_seconds,
            "message": text,
        }
        for sender in list(self._log_listeners):
            with contextlib.suppress(Exception):
                await sender("info", text, data)

    def mark_terminal(
        self,
        status: str,
        *,
        result: dict[str, Any] | None = None,
        error: str | None = None,
    ) -> bool:
        if self._terminal:
            return False
        self.touch_activity(event="finished", detail=status)
        self._terminal = True
        self.status = status
        self.phase = status
        self.result = result
        self.error = self._redact_fn(error) if error is not None else None
        self.finished_at = time.monotonic()
        return True

    def to_snapshot(
        self,
        *,
        include_result: bool = True,
        effective_timeout_seconds: float | None = None,
        timeout_clamped: bool | None = None,
    ) -> dict[str, Any]:
        eff_timeout = (
            effective_timeout_seconds
            if effective_timeout_seconds is not None
            else self.effective_timeout_seconds
        )
        clamped = self.timeout_clamped if timeout_clamped is None else bool(timeout_clamped)
        payload: dict[str, Any] = {
            "job_id": self.job_id,
            "status": self.status,
        }
        if include_result and self.result is not None:
            for key, value in self.result.items():
                if key != "status":
                    payload[key] = value
        if self.error is not None:
            payload["error"] = self.error
        payload.update(
            {
                "phase": self.phase,
                "elapsed_seconds": self.elapsed_seconds,
                "progress_count": self.progress_count,
                "last_activity_at": round(self.last_activity_at, 3),
                "seconds_since_last_activity": self.seconds_since_last_activity,
                "last_progress_message": self.last_progress_message,
                "recent_activity": list(self.recent_activity),
                "worker_alive": self.worker_alive,
                "effective_timeout_seconds": eff_timeout,
                "timeout_clamped": clamped,
                "partial_text": self.partial_text,
            }
        )
        return payload


async def launch(
    cwd: Path,
    args: dict[str, Any],
    router: bool,
    review: bool,
    *,
    job: JobRecord | None = None,
) -> dict[str, Any]:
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

    async def _terminate_proc_group() -> None:
        if proc.returncode is not None:
            return
        with contextlib.suppress(ProcessLookupError, PermissionError):
            os.killpg(proc.pid, signal.SIGTERM)
        wait_task = asyncio.create_task(proc.wait())
        try:
            await asyncio.wait_for(asyncio.shield(wait_task), timeout=0.5)
        except (asyncio.TimeoutError, asyncio.CancelledError):
            if proc.returncode is None:
                with contextlib.suppress(ProcessLookupError, PermissionError):
                    os.killpg(proc.pid, signal.SIGKILL)
            with contextlib.suppress(Exception):
                await wait_task
        else:
            with contextlib.suppress(Exception):
                await wait_task

    async def _write_stdin() -> None:
        assert proc.stdin is not None
        try:
            proc.stdin.write(prompt.encode("utf-8"))
            await proc.stdin.drain()
        except (BrokenPipeError, ConnectionResetError, OSError):
            pass
        finally:
            with contextlib.suppress(Exception):
                proc.stdin.close()
            with contextlib.suppress(Exception):
                await proc.stdin.wait_closed()

    async def _read_stdout() -> bytes:
        assert proc.stdout is not None
        chunks: list[bytes] = []
        while True:
            chunk = await proc.stdout.read(65536)
            if not chunk:
                break
            chunks.append(chunk)
            if job is not None:
                job.touch_activity(event="stdout", detail=f"received {len(chunk)} bytes")
        return b"".join(chunks)

    writer_task: asyncio.Task[None] | None = None
    try:
        if job is not None:
            job.proc = proc
            if job.is_terminal():
                raise asyncio.CancelledError
            active_phase = "reviewing" if review else "running"
            job.set_phase(active_phase, message=f"claude {job.kind} process started")
            await job.emit_progress(f"started {job.kind} worker (phase={active_phase})")
            await job.emit_phase_log(active_phase, f"{active_phase} {job.kind} ({job.job_id})")
        writer_task = asyncio.create_task(_write_stdin())
        stdout = await _read_stdout()
        await writer_task
        await proc.wait()
    except asyncio.CancelledError:
        if writer_task is not None and not writer_task.done():
            writer_task.cancel()
        if writer_task is not None:
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await writer_task
        await _terminate_proc_group()
        raise
    finally:
        if writer_task is not None and not writer_task.done():
            writer_task.cancel()
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await writer_task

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
    def __init__(self, options: Any, *, extra_secrets: tuple[str, ...] = ()):
        self.options = options
        self.default_timeout = float(getattr(options, "default_timeout", 120.0))
        self.max_wait_timeout = float(getattr(options, "max_wait_timeout", 150.0))
        self.heartbeat_interval = max(0.0, float(getattr(options, "heartbeat_interval", 10.0)))
        self._extra_secrets = collect_env_secrets(os.environ, extra=extra_secrets)
        self.jobs: dict[str, JobRecord] = {}
        self.sessions: dict[str, tuple[Path, bool, str | None]] = {}
        self.resuming: set[str] = set()
        self.slots = asyncio.Semaphore(4)

    def redact(self, text: str) -> str:
        return redact_secrets(text, self._extra_secrets)

    def _resolve_wait_timeout(self, raw_timeout: Any) -> tuple[float, bool]:
        requested = self.default_timeout if raw_timeout is None else float(raw_timeout)
        if self.max_wait_timeout > 0 and requested > self.max_wait_timeout:
            return round(max(0.001, self.max_wait_timeout), 3), True
        return round(max(0.001, requested), 3), False

    def workspace(self, args: dict[str, Any]) -> Path:
        path = Path(args.get("cwd", ".")).resolve()
        if not path.is_dir() or not any(path.is_relative_to(r) for r in self.options.allowed_root):
            raise ToolError("allowed_root_violation")
        return path

    async def _run_job(
        self,
        job: JobRecord,
        cwd: Path,
        args: dict[str, Any],
        router: bool,
        review: bool,
    ) -> None:
        try:
            async with self.slots:
                if job.is_terminal():
                    return
                job.set_phase("starting", message=f"acquired execution slot for {job.kind}")
                await job.emit_phase_log("starting", f"starting {job.kind} ({job.job_id})", force=True)
                try:
                    result = await launch(cwd, args, router, review, job=job)
                except ToolError as exc:
                    job.mark_terminal("failed", error=str(exc))
                    return
                except (OSError, ValueError, KeyError, TypeError, AttributeError):
                    job.mark_terminal("failed", error="Invalid Claude runtime or result")
                    return
                previous = self.sessions.get(args.get("session_id"))
                model = args.get("model", previous[2] if previous else None)
                if job.mark_terminal("completed", result=result):
                    self.sessions[result["session_id"]] = (cwd, router, model)
        except asyncio.CancelledError:
            job.mark_terminal("cancelled")
        except Exception:
            job.mark_terminal("failed", error="Invalid Claude runtime or result")
        finally:
            if not job._terminal:
                job.mark_terminal("failed", error="Job terminated unexpectedly")
            await job.emit_phase_log(
                job.status,
                f"finished {job.kind} ({job.job_id}): {job.status}",
                force=True,
            )
            job.done_event.set()

    async def _await_with_heartbeat(
        self,
        job: JobRecord,
        timeout_seconds: float,
        *,
        progress_sender: ProgressSender | None,
    ) -> bool:
        heartbeat_task: asyncio.Task[None] | None = None
        if progress_sender is not None and self.heartbeat_interval > 0:

            async def _heartbeat_loop() -> None:
                while not job.done_event.is_set():
                    await asyncio.sleep(self.heartbeat_interval)
                    if job.done_event.is_set():
                        return
                    msg = (
                        f"heartbeat: status={job.status} phase={job.phase} "
                        f"elapsed={job.elapsed_seconds:.1f}s "
                        f"idle={job.seconds_since_last_activity:.1f}s "
                        f"worker_alive={job.worker_alive}"
                    )
                    await job.emit_progress(
                        msg,
                        is_heartbeat=True,
                        target_sender=progress_sender,
                    )

            heartbeat_task = asyncio.create_task(_heartbeat_loop())

        try:
            await asyncio.wait_for(
                asyncio.shield(job.done_event.wait()),
                timeout=max(0.001, float(timeout_seconds)),
            )
            return True
        except asyncio.TimeoutError:
            return False
        finally:
            if heartbeat_task is not None and not heartbeat_task.done():
                heartbeat_task.cancel()
                with contextlib.suppress(asyncio.CancelledError, Exception):
                    await heartbeat_task

    async def cancel_job(self, key: str) -> JobRecord:
        job = self.jobs[key]
        if not job.done_event.is_set():
            job.mark_terminal("cancelled")
            if job.task is not None and not job.task.done():
                if not job._cancel_requested:
                    job._cancel_requested = True
                    job.task.cancel()
                with contextlib.suppress(asyncio.CancelledError, Exception):
                    await asyncio.shield(job.task)
            if job.task is None or job.task.done():
                job.done_event.set()
        return job

    async def shutdown(self) -> None:
        running = [key for key, job in list(self.jobs.items()) if not job.done_event.is_set()]
        await asyncio.gather(*(self.cancel_job(key) for key in running), return_exceptions=True)

    async def call(
        self,
        name: str,
        args: dict[str, Any],
        *,
        progress_sender: ProgressSender | None = None,
        log_sender: LogSender | None = None,
        on_register_cancel: Callable[[CancelHook], None] | None = None,
    ) -> dict[str, Any]:
        validate(name, args)
        if name == "iclaude_status":
            return {
                "router": self.options.router,
                "claude_executable": os.access(BIN / "claude", os.X_OK),
                "router_installed": ROUTER.is_file() and os.access(BIN / "ccr", os.X_OK),
                "max_sandbox": self.options.max_sandbox,
                "default_sandbox": "read-only",
                "active_jobs": sum(not j.done_event.is_set() for j in self.jobs.values()),
                "default_timeout_seconds": self.default_timeout,
                "max_wait_timeout_seconds": self.max_wait_timeout,
                "heartbeat_interval_seconds": self.heartbeat_interval,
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
        if name.startswith("iclaude_job_"):
            if "job_id" not in args:
                return {
                    "jobs": [
                        job.to_snapshot(include_result=False)
                        for job in self.jobs.values()
                    ]
                }
            key = args["job_id"]
            if key not in self.jobs:
                raise ToolError("unknown job")
            job = self.jobs[key]
            if name == "iclaude_job_cancel":
                await self.cancel_job(key)
                return job.to_snapshot()
            if name == "iclaude_job_wait":
                eff_timeout, timeout_clamped = self._resolve_wait_timeout(args.get("timeout_seconds"))
                if not job.done_event.is_set():
                    job.add_progress_listener(progress_sender)
                    job.add_log_listener(log_sender)
                    try:
                        await self._await_with_heartbeat(
                            job,
                            eff_timeout,
                            progress_sender=progress_sender,
                        )
                    finally:
                        job.remove_progress_listener(progress_sender)
                        job.remove_log_listener(log_sender)
                return job.to_snapshot(
                    effective_timeout_seconds=eff_timeout,
                    timeout_clamped=timeout_clamped,
                )
            return job.to_snapshot()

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
            finished = next((k for k, j in self.jobs.items() if j.done_event.is_set()), None)
            if finished is None:
                raise ToolError("job limit reached")
            del self.jobs[finished]

        eff_timeout, timeout_clamped = self._resolve_wait_timeout(args.get("timeout_seconds"))
        key = uuid.uuid4().hex
        is_review = name == "iclaude_review"
        job = JobRecord(
            job_id=key,
            kind="review" if is_review else "run",
            effective_timeout_seconds=eff_timeout,
            timeout_clamped=timeout_clamped,
            _redact_fn=self.redact,
        )
        job.touch_activity(event="queued", detail=f"kind={job.kind}")
        self.jobs[key] = job
        job.add_progress_listener(progress_sender)
        job.add_log_listener(log_sender)
        job.task = asyncio.create_task(self._run_job(job, cwd, args, router, is_review))
        if session_id:
            self.resuming.add(session_id)
            job.task.add_done_callback(lambda _: self.resuming.discard(session_id))
        if on_register_cancel is not None:

            async def _cancel_for_mcp() -> None:
                await self.cancel_job(key)

            on_register_cancel(_cancel_for_mcp)

        try:
            if not args.get("async_mode"):
                await self._await_with_heartbeat(
                    job,
                    eff_timeout,
                    progress_sender=progress_sender,
                )
        finally:
            job.remove_progress_listener(progress_sender)
            job.remove_log_listener(log_sender)
        return job.to_snapshot(
            effective_timeout_seconds=eff_timeout,
            timeout_clamped=timeout_clamped,
        )
