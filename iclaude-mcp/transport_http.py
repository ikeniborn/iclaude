"""Pure-stdlib asyncio loopback-only Streamable HTTP transport for MCP.

Security invariants:
- Refuses any non-loopback bind host at startup.
- Validates HTTP Host header against loopback (prevents DNS rebinding).
- Validates Origin header when present (loopback only).
- Enforces constant-time Bearer token auth on /mcp.
- Enforces request body size limit (default 4 MiB).
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import re
import secrets
import sys
from typing import Any

from protocol import MCPProtocol
from security import (
    is_loopback_host,
    validate_bearer_token,
    validate_http_host_header,
    validate_http_origin,
)

MAX_BODY_BYTES = 4 * 1024 * 1024
MAX_HEADER_BYTES = 64 * 1024
_HEX_CHUNK_RE = re.compile(rb"^[0-9a-fA-F]+$")


class _BadRequestError(Exception):
    pass


class _BodyTooLargeError(Exception):
    pass


class StreamableHttpTransport:
    """Minimal pure-stdlib asyncio HTTP/1.1 Streamable HTTP server for MCP."""

    def __init__(
        self,
        protocol: MCPProtocol,
        *,
        host: str = "127.0.0.1",
        port: int = 0,
        auth_token: str,
        max_body_bytes: int = MAX_BODY_BYTES,
    ):
        if not is_loopback_host(host):
            raise ValueError(
                f"HTTP transport host '{host}' is not loopback; only 127.0.0.1, ::1, or localhost are allowed"
            )
        if not auth_token:
            raise ValueError("HTTP transport requires a non-empty bearer auth_token")
        self.protocol = protocol
        self.host = host
        self.port = port
        self.auth_token = auth_token
        self.max_body_bytes = max_body_bytes
        self._server: asyncio.AbstractServer | None = None
        self._sessions: dict[str, MCPProtocol] = {}
        self._client_tasks: set[asyncio.Task[None]] = set()
        self.bound_port: int | None = None

    async def start(self) -> tuple[str, int]:
        def _spawn_client(
            reader: asyncio.StreamReader, writer: asyncio.StreamWriter
        ) -> None:
            task = asyncio.create_task(self._handle_client(reader, writer))
            self._client_tasks.add(task)
            task.add_done_callback(self._client_tasks.discard)

        self._server = await asyncio.start_server(
            _spawn_client,
            host=self.host,
            port=self.port,
            limit=MAX_HEADER_BYTES,
        )
        sockets = self._server.sockets
        if sockets:
            sockname = sockets[0].getsockname()
            self.bound_port = int(sockname[1])
            bound_host = str(sockname[0])
        else:
            bound_host = self.host
            self.bound_port = self.port
        return bound_host, self.bound_port

    async def serve_forever(self, stop_event: asyncio.Event | None = None) -> None:
        host, port = await self.start()
        sys.stderr.write(
            f"[iclaude-mcp] Streamable HTTP listening on http://{host}:{port}/mcp\n"
        )
        sys.stderr.flush()
        assert self._server is not None
        try:
            if stop_event is not None:
                await stop_event.wait()
            else:
                await self._server.serve_forever()
        finally:
            await self.close()

    async def close(self) -> None:
        if self._server is not None:
            self._server.close()
            with contextlib.suppress(Exception):
                await self._server.wait_closed()
            self._server = None
        if self._client_tasks:
            for task in list(self._client_tasks):
                task.cancel()
            await asyncio.gather(*list(self._client_tasks), return_exceptions=True)
            self._client_tasks.clear()

    async def _handle_client(
        self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        try:
            raw_head = await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"), timeout=15.0)
        except (asyncio.IncompleteReadError, asyncio.LimitOverrunError, asyncio.TimeoutError, OSError):
            writer.close()
            with contextlib.suppress(Exception):
                await writer.wait_closed()
            return

        headers_sent = False
        try:
            head_text = raw_head[:-4].decode("latin-1")
            lines = head_text.split("\r\n")
            if not lines:
                await self._send_json(writer, 400, {"error": "Bad Request"})
                return
            req_parts = lines[0].split(" ", 2)
            if len(req_parts) != 3:
                await self._send_json(writer, 400, {"error": "Malformed request line"})
                return
            method, target, _version = req_parts
            path = target.split("?", 1)[0]

            headers: dict[str, str] = {}
            for line in lines[1:]:
                if ":" not in line:
                    continue
                k, v = line.split(":", 1)
                key = k.strip().lower()
                if key in headers and key in ("host", "origin", "authorization", "content-length", "transfer-encoding"):
                    await self._send_json(writer, 400, {"error": "Duplicate header"})
                    return
                headers[key] = v.strip()

            # 1. Host header check (DNS rebinding guard)
            if not validate_http_host_header(headers.get("host")):
                await self._send_json(writer, 403, {"error": "Forbidden host header"})
                return

            # 2. Origin header check (CSRF guard)
            if not validate_http_origin(headers.get("origin")):
                await self._send_json(writer, 403, {"error": "Forbidden Origin header"})
                return

            if path == "/health" and method == "GET":
                await self._send_json(writer, 200, {"status": "ok", "server": "iclaude-mcp"})
                return

            if path != "/mcp":
                await self._send_json(writer, 404, {"error": "Not Found"})
                return

            # 3. Bearer token authentication
            if not validate_bearer_token(headers.get("authorization"), self.auth_token):
                await self._send_json(
                    writer,
                    401,
                    {"error": "Unauthorized"},
                    extra_headers={"WWW-Authenticate": 'Bearer realm="iclaude-mcp"'},
                )
                return

            if method == "DELETE":
                sid = headers.get("mcp-session-id")
                if sid and sid in self._sessions:
                    del self._sessions[sid]
                    await self._send_json(writer, 200, {"closed": True})
                else:
                    await self._send_json(writer, 404, {"error": "Unknown session"})
                return

            if method != "POST":
                await self._send_json(
                    writer,
                    405,
                    {"error": "Method Not Allowed"},
                    extra_headers={"Allow": "POST, DELETE"},
                )
                return

            # 4. Read request body with strict byte cap (Content-Length or chunked)
            te = headers.get("transfer-encoding", "").lower()
            if te and (te != "chunked" or "content-length" in headers):
                await self._send_json(writer, 400, {"error": "Invalid framing"})
                return
            if te:
                body = await self._read_chunked_body(reader)
            else:
                cl_raw = headers.get("content-length", "0")
                try:
                    content_length = int(cl_raw)
                except ValueError:
                    await self._send_json(writer, 400, {"error": "Invalid Content-Length"})
                    return
                if content_length < 0:
                    await self._send_json(writer, 400, {"error": "Invalid Content-Length"})
                    return
                if content_length > self.max_body_bytes:
                    await self._send_json(writer, 413, {"error": "Request body exceeds limit"})
                    return
                body = await asyncio.wait_for(reader.readexactly(content_length), timeout=30.0)
            try:
                msg = json.loads(body.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                await self._send_json(
                    writer,
                    400,
                    {
                        "jsonrpc": "2.0",
                        "id": None,
                        "error": {"code": -32700, "message": f"Parse error: {exc}"},
                    },
                )
                return

            # Session handling
            sid = headers.get("mcp-session-id")
            is_init = isinstance(msg, dict) and msg.get("method") == "initialize"
            if is_init:
                sid = secrets.token_urlsafe(24)
                self._sessions[sid] = MCPProtocol(self.protocol.tools)
            elif sid and sid not in self._sessions:
                await self._send_json(writer, 404, {"error": "Unknown Mcp-Session-Id"})
                return

            protocol = self._sessions.get(sid, self.protocol)
            resp_headers: dict[str, str] = {}
            if sid:
                resp_headers["Mcp-Session-Id"] = sid

            if isinstance(msg, list):
                if not msg:
                    await self._send_json(
                        writer,
                        400,
                        {
                            "jsonrpc": "2.0",
                            "id": None,
                            "error": {"code": -32600, "message": "Invalid Request: empty batch"},
                        },
                        extra_headers=resp_headers,
                    )
                    return
                responses = []
                for item in msg:
                    item_resp = await protocol.handle_message(item)
                    if item_resp is not None:
                        responses.append(item_resp)
                if not responses:
                    await self._send_empty(writer, 202, extra_headers=resp_headers)
                else:
                    await self._send_json(writer, 200, responses, extra_headers=resp_headers)
                return

            accept = headers.get("accept", "")
            wants_sse = "text/event-stream" in accept and isinstance(msg, dict) and "id" in msg

            if wants_sse:
                headers_sent = True
                await self._handle_sse_request(protocol, writer, msg, resp_headers)
                return

            response = await protocol.handle_message(msg)
            if response is None:
                await self._send_empty(writer, 202, extra_headers=resp_headers)
            else:
                await self._send_json(writer, 200, response, extra_headers=resp_headers)
        except _BodyTooLargeError:
            if not headers_sent:
                await self._send_json(writer, 413, {"error": "Request body exceeds limit"})
        except (_BadRequestError, asyncio.IncompleteReadError):
            if not headers_sent:
                await self._send_json(writer, 400, {"error": "Bad or incomplete request body"})
        except asyncio.TimeoutError:
            if not headers_sent:
                await self._send_json(writer, 408, {"error": "Request Timeout"})
        except Exception:
            if not headers_sent:
                with contextlib.suppress(Exception):
                    await self._send_json(
                        writer,
                        500,
                        {
                            "jsonrpc": "2.0",
                            "id": None,
                            "error": {"code": -32603, "message": "Internal error"},
                        },
                    )
        finally:
            writer.close()
            with contextlib.suppress(Exception):
                await writer.wait_closed()

    async def _read_chunked_body(self, reader: asyncio.StreamReader) -> bytes:
        buf = bytearray()
        while True:
            try:
                size_line = await asyncio.wait_for(reader.readuntil(b"\r\n"), timeout=15.0)
            except asyncio.LimitOverrunError as exc:
                raise _BadRequestError("Chunk header too long") from exc
            size_str = size_line[:-2].split(b";", 1)[0].strip()
            if not _HEX_CHUNK_RE.match(size_str):
                raise _BadRequestError("Invalid chunk size")
            chunk_size = int(size_str, 16)
            if chunk_size == 0:
                trailer_bytes = 0
                while True:
                    try:
                        trailer = await asyncio.wait_for(reader.readuntil(b"\r\n"), timeout=15.0)
                    except asyncio.LimitOverrunError as exc:
                        raise _BadRequestError("Chunk trailer too long") from exc
                    if trailer == b"\r\n":
                        return bytes(buf)
                    trailer_bytes += len(trailer)
                    if trailer_bytes > MAX_HEADER_BYTES:
                        raise _BadRequestError("Chunk trailers exceed limit")
            if len(buf) + chunk_size > self.max_body_bytes:
                raise _BodyTooLargeError("Chunked body exceeds limit")
            chunk = await asyncio.wait_for(reader.readexactly(chunk_size), timeout=30.0)
            buf.extend(chunk)
            crlf = await asyncio.wait_for(reader.readexactly(2), timeout=15.0)
            if crlf != b"\r\n":
                raise _BadRequestError("Malformed chunk terminator")

    async def _handle_sse_request(
        self,
        protocol: MCPProtocol,
        writer: asyncio.StreamWriter,
        msg: dict[str, Any],
        extra_headers: dict[str, str],
    ) -> None:
        header_lines = [
            "HTTP/1.1 200 OK",
            "Content-Type: text/event-stream; charset=utf-8",
            "Cache-Control: no-cache",
            "Connection: close",
        ]
        for k, v in extra_headers.items():
            header_lines.append(f"{k}: {v}")
        try:
            writer.write(("\r\n".join(header_lines) + "\r\n\r\n").encode("latin-1"))
            await writer.drain()
        except (BrokenPipeError, ConnectionResetError, OSError):
            return

        write_lock = asyncio.Lock()
        disconnected = asyncio.Event()

        async def _send_sse(payload: dict[str, Any]) -> None:
            if disconnected.is_set():
                return
            frame = f"event: message\ndata: {json.dumps(payload, separators=(',', ':'), ensure_ascii=False)}\n\n"
            async with write_lock:
                if disconnected.is_set():
                    return
                try:
                    writer.write(frame.encode("utf-8"))
                    await writer.drain()
                except (BrokenPipeError, ConnectionResetError, OSError):
                    disconnected.set()

        handle_task = asyncio.create_task(
            protocol.handle_message(msg, send_notification=_send_sse)
        )
        disc_waiter = asyncio.create_task(disconnected.wait())
        try:
            done, pending = await asyncio.wait(
                {handle_task, disc_waiter}, return_when=asyncio.FIRST_COMPLETED
            )
            for p in pending:
                p.cancel()
            for p in pending:
                with contextlib.suppress(asyncio.CancelledError, Exception):
                    await p
        except asyncio.CancelledError:
            for t in (handle_task, disc_waiter):
                if not t.done():
                    t.cancel()
            for t in (handle_task, disc_waiter):
                with contextlib.suppress(asyncio.CancelledError, Exception):
                    await t
            raise
        if handle_task not in done:
            return
        response = handle_task.result()
        if response is not None and not disconnected.is_set():
            await _send_sse(response)

    async def _send_json(
        self,
        writer: asyncio.StreamWriter,
        status: int,
        payload: dict[str, Any] | list[Any],
        *,
        extra_headers: dict[str, str] | None = None,
    ) -> None:
        body = json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
        reason = _HTTP_REASONS.get(status, "OK")
        lines = [
            f"HTTP/1.1 {status} {reason}",
            "Content-Type: application/json; charset=utf-8",
            f"Content-Length: {len(body)}",
            "Connection: close",
        ]
        if extra_headers:
            for k, v in extra_headers.items():
                lines.append(f"{k}: {v}")
        writer.write(("\r\n".join(lines) + "\r\n\r\n").encode("latin-1") + body)
        await writer.drain()

    async def _send_empty(
        self,
        writer: asyncio.StreamWriter,
        status: int,
        *,
        extra_headers: dict[str, str] | None = None,
    ) -> None:
        reason = _HTTP_REASONS.get(status, "Accepted")
        lines = [
            f"HTTP/1.1 {status} {reason}",
            "Content-Length: 0",
            "Connection: close",
        ]
        if extra_headers:
            for k, v in extra_headers.items():
                lines.append(f"{k}: {v}")
        writer.write(("\r\n".join(lines) + "\r\n\r\n").encode("latin-1"))
        await writer.drain()


_HTTP_REASONS = {
    200: "OK",
    202: "Accepted",
    400: "Bad Request",
    401: "Unauthorized",
    403: "Forbidden",
    404: "Not Found",
    405: "Method Not Allowed",
    408: "Request Timeout",
    413: "Payload Too Large",
    500: "Internal Server Error",
}
