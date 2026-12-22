"""Local MCP entry point. Start the regular launcher only for model calls."""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import math
import os
from pathlib import Path
import signal
import sys

_MCP_DIR = Path(__file__).resolve().parent
if str(_MCP_DIR) not in sys.path:
    sys.path.insert(0, str(_MCP_DIR))

from protocol import MCPProtocol, VERSION
from security import is_loopback_host
from tools import ClaudeTools
from transport_http import StreamableHttpTransport
from transport_stdio import StdioTransport


def _env_float(parser: argparse.ArgumentParser, name: str, default: float) -> float:
    raw = os.environ.get(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        return float(raw)
    except ValueError:
        parser.error(f"invalid {name}: expected a finite number")


async def serve(args: argparse.Namespace, token: str) -> None:
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        with contextlib.suppress(NotImplementedError):
            loop.add_signal_handler(sig, stop.set)
    extra_secrets = (token,) if token else ()
    tools = ClaudeTools(args, extra_secrets=extra_secrets)
    protocol = MCPProtocol(tools)
    if args.transport == "http":
        transport = StreamableHttpTransport(protocol, host=args.host, port=args.port, auth_token=token)
    else:
        transport = StdioTransport(protocol)
    try:
        await transport.serve_forever(stop)
    finally:
        await tools.shutdown()


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="iclaude --mcp-server", allow_abbrev=False)
    parser.add_argument("--version", action="version", version=f"iclaude-mcp {VERSION}")
    parser.add_argument("--router", action="store_true", help="Use CCR unless a call sets router=false")
    parser.add_argument(
        "--transport", choices=("stdio", "http"), default="stdio", help="HTTP requires ICLAUDE_MCP_AUTH_TOKEN"
    )
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8766)
    parser.add_argument("--allowed-root", action="append", type=Path, help="Repeatable. Defaults to cwd")
    parser.add_argument("--max-sandbox", choices=("read-only", "workspace-write"), default="workspace-write")
    parser.add_argument(
        "--default-timeout",
        type=float,
        default=None,
        help="Default sync/wait timeout in seconds before returning a running job_id (default: 120; env: ICLAUDE_MCP_DEFAULT_TIMEOUT)",
    )
    parser.add_argument(
        "--max-wait-timeout",
        type=float,
        default=None,
        help="Maximum allowed per-call sync/wait timeout in seconds; higher values are soft-clamped (default: 150; env: ICLAUDE_MCP_MAX_WAIT_TIMEOUT)",
    )
    parser.add_argument(
        "--heartbeat-interval",
        type=float,
        default=None,
        help="Periodic MCP progress heartbeat interval in seconds during waits (default: 10; 0 disables; env: ICLAUDE_MCP_HEARTBEAT_INTERVAL)",
    )
    args = parser.parse_args(argv)
    if args.default_timeout is None:
        args.default_timeout = _env_float(parser, "ICLAUDE_MCP_DEFAULT_TIMEOUT", 120.0)
    if args.max_wait_timeout is None:
        args.max_wait_timeout = _env_float(parser, "ICLAUDE_MCP_MAX_WAIT_TIMEOUT", 150.0)
    if args.heartbeat_interval is None:
        args.heartbeat_interval = _env_float(parser, "ICLAUDE_MCP_HEARTBEAT_INTERVAL", 10.0)

    if not math.isfinite(args.default_timeout) or args.default_timeout <= 0:
        parser.error("--default-timeout must be a positive finite number")
    if not math.isfinite(args.max_wait_timeout) or args.max_wait_timeout <= 0:
        parser.error("--max-wait-timeout must be a positive finite number")
    if not math.isfinite(args.heartbeat_interval) or args.heartbeat_interval < 0:
        parser.error("--heartbeat-interval must be a non-negative finite number")

    if os.getenv("ICLAUDE_MCP_DEPTH", "0") != "0" or os.getenv("ICODEX_MCP_DEPTH", "0") != "0":
        parser.error("nested MCP worker launch refused")
    token = os.environ.pop("ICLAUDE_MCP_AUTH_TOKEN", "")
    if args.transport == "http":
        if not token.strip() or not is_loopback_host(args.host) or not 0 <= args.port <= 65535:
            parser.error("HTTP requires loopback, a valid port and ICLAUDE_MCP_AUTH_TOKEN")
        if args.host == "localhost":
            args.host = "127.0.0.1"
    args.allowed_root = [p.resolve() for p in (args.allowed_root or [Path.cwd()])]
    if not all(p.is_dir() for p in args.allowed_root):
        parser.error("invalid allowed root")
    os.umask(0o077)
    asyncio.run(serve(args, token))


if __name__ == "__main__":
    main()
