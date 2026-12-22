"""Async newline-delimited JSON-RPC stdio transport for MCP."""

from __future__ import annotations

import asyncio
import contextlib
import json
import sys
from typing import Any, BinaryIO

from protocol import MCPProtocol


class StdioTransport:
    """Reads NDJSON requests from stdin and writes JSON-RPC responses/notifications to stdout."""

    def __init__(
        self,
        protocol: MCPProtocol,
        *,
        in_stream: BinaryIO | None = None,
        out_stream: BinaryIO | None = None,
        stream_limit: int = 16 * 1024 * 1024,
    ):
        self.protocol = protocol
        self._in_stream = in_stream or sys.stdin.buffer
        self._out_stream = out_stream or sys.stdout.buffer
        self._stream_limit = stream_limit
        self._write_lock = asyncio.Lock()
        self._tasks: set[asyncio.Task[None]] = set()
        self._closed = False
        self._closed_event = asyncio.Event()

    def _mark_closed(self) -> None:
        self._closed = True
        self._closed_event.set()

    async def write_message(self, payload: dict[str, Any]) -> None:
        if self._closed:
            return
        data = (json.dumps(payload, separators=(",", ":"), ensure_ascii=False) + "\n").encode("utf-8")
        async with self._write_lock:
            if self._closed:
                return
            try:
                self._out_stream.write(data)
                self._out_stream.flush()
            except (BrokenPipeError, OSError):
                self._mark_closed()

    async def _handle_line(self, raw_line: bytes) -> None:
        text = raw_line.decode("utf-8", errors="replace").strip()
        if not text:
            return
        try:
            msg = json.loads(text)
        except json.JSONDecodeError as exc:
            await self.write_message(
                {
                    "jsonrpc": "2.0",
                    "id": None,
                    "error": {"code": -32700, "message": f"Parse error: {exc}"},
                }
            )
            return

        if isinstance(msg, list):
            if not msg:
                await self.write_message(
                    {
                        "jsonrpc": "2.0",
                        "id": None,
                        "error": {"code": -32600, "message": "Invalid Request: empty batch"},
                    }
                )
                return
            responses = []
            for item in msg:
                resp = await self.protocol.handle_message(item, send_notification=self.write_message)
                if resp is not None:
                    responses.append(resp)
            if responses:
                raw_out = (json.dumps(responses, separators=(",", ":"), ensure_ascii=False) + "\n").encode("utf-8")
                async with self._write_lock:
                    if not self._closed:
                        try:
                            self._out_stream.write(raw_out)
                            self._out_stream.flush()
                        except (BrokenPipeError, OSError):
                            self._mark_closed()
            return

        resp = await self.protocol.handle_message(msg, send_notification=self.write_message)
        if resp is not None:
            await self.write_message(resp)

    async def _open_async_reader(self) -> tuple[asyncio.StreamReader | None, asyncio.BaseTransport | None]:
        loop = asyncio.get_running_loop()
        reader = asyncio.StreamReader(limit=self._stream_limit)
        proto = asyncio.StreamReaderProtocol(reader)
        try:
            transport, _ = await loop.connect_read_pipe(lambda: proto, self._in_stream)
            return reader, transport
        except (OSError, ValueError, AttributeError, NotImplementedError):
            return None, None

    async def serve_forever(self, stop_event: asyncio.Event | None = None) -> None:
        reader, read_transport = await self._open_async_reader()
        stopped_by_signal = False
        try:
            while not self._closed:
                if stop_event is not None and stop_event.is_set():
                    stopped_by_signal = True
                    break

                if reader is not None:
                    read_task = asyncio.create_task(reader.readuntil(b"\n"))
                else:
                    raw_line = self._in_stream.readline()
                    if not raw_line:
                        break
                    task = asyncio.create_task(self._handle_line(raw_line))
                    self._tasks.add(task)
                    task.add_done_callback(self._tasks.discard)
                    await asyncio.sleep(0)
                    continue

                closed_waiter = asyncio.create_task(self._closed_event.wait())
                wait_set: set[asyncio.Task[Any]] = {read_task, closed_waiter}
                stop_waiter: asyncio.Task[Any] | None = None
                if stop_event is not None:
                    stop_waiter = asyncio.create_task(stop_event.wait())
                    wait_set.add(stop_waiter)

                try:
                    done, pending = await asyncio.wait(
                        wait_set, return_when=asyncio.FIRST_COMPLETED
                    )
                except asyncio.CancelledError:
                    for t in wait_set:
                        if not t.done():
                            t.cancel()
                    for t in wait_set:
                        with contextlib.suppress(asyncio.CancelledError, Exception):
                            await t
                    raise
                for p in pending:
                    p.cancel()
                for p in pending:
                    with contextlib.suppress(asyncio.CancelledError, Exception):
                        await p

                if stop_waiter is not None and stop_waiter in done:
                    stopped_by_signal = True
                    break
                if closed_waiter in done and read_task not in done:
                    break

                try:
                    raw_line = read_task.result()
                except asyncio.IncompleteReadError as exc:
                    if exc.partial:
                        raw_line = exc.partial
                    else:
                        break
                except asyncio.LimitOverrunError as exc:
                    await self._drain_oversized_line(reader, exc.consumed)
                    await self.write_message(
                        {
                            "jsonrpc": "2.0",
                            "id": None,
                            "error": {
                                "code": -32600,
                                "message": f"Invalid Request: line exceeds {self._stream_limit} bytes",
                            },
                        }
                    )
                    continue

                if not raw_line:
                    break

                task = asyncio.create_task(self._handle_line(raw_line))
                self._tasks.add(task)
                task.add_done_callback(self._tasks.discard)
        finally:
            if read_transport is not None:
                with contextlib.suppress(Exception):
                    read_transport.close()

        if self._tasks:
            if stopped_by_signal or self._closed:
                for task in list(self._tasks):
                    task.cancel()
                await asyncio.gather(*list(self._tasks), return_exceptions=True)
            else:
                drain_task = asyncio.gather(*list(self._tasks), return_exceptions=True)
                closed_waiter = asyncio.create_task(self._closed_event.wait())
                drain_wait_set: set[asyncio.Future[Any]] = {drain_task, closed_waiter}
                drain_stop_waiter: asyncio.Task[Any] | None = None
                if stop_event is not None:
                    drain_stop_waiter = asyncio.create_task(stop_event.wait())
                    drain_wait_set.add(drain_stop_waiter)
                try:
                    done, pending = await asyncio.wait(
                        drain_wait_set, return_when=asyncio.FIRST_COMPLETED
                    )
                except asyncio.CancelledError:
                    for t in (closed_waiter, drain_stop_waiter):
                        if t is not None and not t.done():
                            t.cancel()
                            with contextlib.suppress(asyncio.CancelledError, Exception):
                                await t
                    for task in list(self._tasks):
                        task.cancel()
                    await drain_task
                    self._tasks.clear()
                    self._mark_closed()
                    raise
                for p in pending:
                    if p is not drain_task:
                        p.cancel()
                        with contextlib.suppress(asyncio.CancelledError, Exception):
                            await p
                if drain_task not in done:
                    for task in list(self._tasks):
                        task.cancel()
                    await drain_task
            self._tasks.clear()
        self._mark_closed()

    async def _drain_oversized_line(
        self, reader: asyncio.StreamReader, initial_consumed: int
    ) -> None:
        if initial_consumed > 0:
            with contextlib.suppress(asyncio.IncompleteReadError):
                await reader.readexactly(initial_consumed)
        while True:
            try:
                await reader.readuntil(b"\n")
                return
            except asyncio.LimitOverrunError as exc:
                await reader.readexactly(exc.consumed)
            except asyncio.IncompleteReadError:
                return
