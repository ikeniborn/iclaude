"""MCP JSON-RPC requests, logging/progress notifications, and connection-local cancellation."""

from __future__ import annotations

import asyncio
import contextlib
import json
import os
import sys
import time
from typing import Any, Awaitable, Callable

from security import redact_secrets
from tools import TOOLS, ToolError

VERSION = "1.0.0"
SUPPORTED_PROTOCOL_VERSIONS = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")
DEFAULT_PROTOCOL_VERSION = "2025-03-26"

_LOG_LEVEL_SEVERITY: dict[str, int] = {
    "debug": 10,
    "info": 20,
    "notice": 25,
    "warning": 30,
    "error": 40,
    "critical": 50,
    "alert": 60,
    "emergency": 70,
}

NotificationSender = Callable[[dict[str, Any]], Awaitable[None]]
CancelHook = Callable[[], Awaitable[None]]


class MCPProtocol:
    def __init__(self, tools: Any):
        self.tools = tools
        self.pending: dict[str | int, asyncio.Task[Any]] = {}
        self._in_flight_cancels: dict[str | int, CancelHook] = {}
        self._client_cancelled_ids: set[str | int] = set()
        self.log_level: str = "info"
        self._initialized: bool = False

    def _redact(self, text: str) -> str:
        redact_fn = getattr(self.tools, "redact", None)
        if callable(redact_fn):
            return str(redact_fn(text))
        return redact_secrets(text)

    def _redact_data(self, value: Any) -> Any:
        if isinstance(value, str):
            return self._redact(value)
        if isinstance(value, dict):
            return {k: self._redact_data(v) for k, v in value.items()}
        if isinstance(value, list):
            return [self._redact_data(v) for v in value]
        return value

    def _debug_enabled(self) -> bool:
        return os.environ.get("ICLAUDE_MCP_DEBUG_PROTOCOL") == "1"

    def _debug_log(self, event: str, **fields: Any) -> None:
        if not self._debug_enabled():
            return
        parts = [f"{k}={v}" for k, v in fields.items() if v is not None]
        line = f"[iclaude-mcp:proto] {event}" + (" " + " ".join(parts) if parts else "")
        with contextlib.suppress(Exception):
            sys.stderr.write(self._redact(line) + "\n")
            sys.stderr.flush()

    def _should_emit_log(self, level: str) -> bool:
        return _LOG_LEVEL_SEVERITY.get(level, 20) >= _LOG_LEVEL_SEVERITY.get(self.log_level, 20)

    async def emit_log(
        self,
        send_notification: NotificationSender | None,
        level: str,
        message: str,
        data: dict[str, Any] | None = None,
    ) -> None:
        if send_notification is None or not self._should_emit_log(level):
            return
        payload_data: Any = (
            self._redact_data(dict(data)) if data is not None else self._redact(message)
        )
        await send_notification(
            {
                "jsonrpc": "2.0",
                "method": "notifications/message",
                "params": {
                    "level": level,
                    "logger": "iclaude-mcp",
                    "data": payload_data,
                },
            }
        )

    async def cancel_request(self, request_id: str | int) -> bool:
        hook = self._in_flight_cancels.get(request_id)
        task = self.pending.get(request_id)
        cancelled = False
        if hook is not None or (task is not None and not task.done()):
            self._client_cancelled_ids.add(request_id)
        if hook is not None:
            cancelled = True
            with contextlib.suppress(Exception):
                await hook()
        if task is not None and self.pending.get(request_id) is task and not task.done():
            cancelled = True
            task.cancel()
        return cancelled

    async def handle_message(
        self,
        message: Any,
        *,
        send_notification: NotificationSender | None = None,
    ) -> dict[str, Any] | None:
        reply: dict[str, Any] = {"jsonrpc": "2.0", "id": None}

        def error(code: int, text: str) -> dict[str, Any]:
            return {**reply, "error": {"code": code, "message": text}}

        if not isinstance(message, dict) or message.get("jsonrpc") != "2.0":
            return error(-32600, "Invalid request")
        method = message.get("method")
        params = message.get("params", {})
        ident = message.get("id")
        if not isinstance(method, str) or not method or ("id" in message and type(ident) not in (str, int)):
            return error(-32600, "Invalid request")
        reply["id"] = ident
        if params is None:
            params = {}
        if not isinstance(params, dict):
            return error(-32602, "Invalid params") if "id" in message else None
        if "id" not in message:
            self._debug_log("recv_notification", method=method)
            if method in ("notifications/initialized", "initialized"):
                self._initialized = True
                return None
            target = params.get("requestId")
            if method == "notifications/cancelled" and type(target) in (str, int):
                self._debug_log("client_cancelled", request_id=target)
                await self.cancel_request(target)
            return None

        self._debug_log("recv_request", id=ident, method=method)

        if method == "initialize":
            self._initialized = True
            version = params.get("protocolVersion")
            if not isinstance(version, str) or version not in SUPPORTED_PROTOCOL_VERSIONS:
                version = DEFAULT_PROTOCOL_VERSION
            self._debug_log("initialize", requested=params.get("protocolVersion"), negotiated=version)
            result: dict[str, Any] = {
                "protocolVersion": version,
                "capabilities": {"tools": {}, "logging": {}},
                "serverInfo": {"name": "iclaude-mcp", "version": VERSION},
            }
        elif method == "ping":
            result = {}
        elif method == "logging/setLevel":
            level = params.get("level")
            if not isinstance(level, str) or level not in _LOG_LEVEL_SEVERITY:
                return error(-32602, f"Invalid params: unsupported logging level {level!r}")
            self._initialized = True
            self.log_level = level
            result = {}
        elif method == "tools/list":
            result = {"tools": list(TOOLS.values())}
        elif method == "tools/call":
            name = params.get("name")
            args = params.get("arguments", {})
            if args is None:
                args = {}
            if not isinstance(name, str) or name not in TOOLS or not isinstance(args, dict):
                return error(-32602, "Unknown tool or invalid arguments")
            if ident in self.pending:
                return error(-32600, "Duplicate request id")

            meta = params.get("_meta")
            raw_token = meta.get("progressToken") if isinstance(meta, dict) else None
            progress_token = (
                raw_token
                if raw_token is not None and type(raw_token) in (str, int)
                else None
            )
            started = time.monotonic()
            self._debug_log(
                "tool_call_start",
                id=ident,
                tool=name,
                has_progress_token=progress_token is not None,
            )

            progress_sender = None
            if progress_token is not None and send_notification is not None:

                async def _send_progress(progress: float, total: float | None, msg_text: str) -> None:
                    notif_params: dict[str, Any] = {
                        "progressToken": progress_token,
                        "progress": progress,
                        "message": self._redact(msg_text),
                    }
                    if total is not None:
                        notif_params["total"] = total
                    self._debug_log("send_progress", id=ident, tool=name, progress=progress)
                    await send_notification(
                        {
                            "jsonrpc": "2.0",
                            "method": "notifications/progress",
                            "params": notif_params,
                        }
                    )

                progress_sender = _send_progress

            log_sender = None
            if send_notification is not None and (self._initialized or progress_token is not None):

                async def _send_log(level: str, msg_text: str, data: dict[str, Any] | None = None) -> None:
                    if self._should_emit_log(level):
                        self._debug_log("send_log", id=ident, tool=name, level=level)
                    await self.emit_log(send_notification, level, msg_text, data)

                log_sender = _send_log

            def _register_cancel(hook: CancelHook) -> None:
                self._in_flight_cancels[ident] = hook

            cur_task = asyncio.current_task()
            if cur_task is not None:
                self.pending[ident] = cur_task
            try:
                payload = await self.tools.call(
                    name,
                    args,
                    progress_sender=progress_sender,
                    log_sender=log_sender,
                    on_register_cancel=_register_cancel,
                )
            except ToolError as exc:
                payload = {"status": "failed", "error": self._redact(str(exc))}
            except asyncio.CancelledError:
                if ident not in self._client_cancelled_ids:
                    raise
                elapsed_ms = int((time.monotonic() - started) * 1000)
                self._debug_log("tool_call_cancelled", id=ident, tool=name, elapsed_ms=elapsed_ms)
                return error(-32800, "Request cancelled")
            except Exception:
                return error(-32603, "Tool execution failed")
            finally:
                was_client_cancelled = ident in self._client_cancelled_ids
                self.pending.pop(ident, None)
                self._in_flight_cancels.pop(ident, None)
                self._client_cancelled_ids.discard(ident)
            if was_client_cancelled:
                elapsed_ms = int((time.monotonic() - started) * 1000)
                self._debug_log("tool_call_cancelled", id=ident, tool=name, elapsed_ms=elapsed_ms)
                return error(-32800, "Request cancelled")
            elapsed_ms = int((time.monotonic() - started) * 1000)
            self._debug_log(
                "tool_call_done",
                id=ident,
                tool=name,
                status=payload.get("status"),
                is_error=payload.get("status") == "failed",
                elapsed_ms=elapsed_ms,
            )
            result = {
                "structuredContent": payload,
                "isError": payload.get("status") == "failed",
                "content": [{"type": "text", "text": json.dumps(payload)}],
            }
        else:
            return error(-32601, "Method not found")
        return {**reply, "result": result}
