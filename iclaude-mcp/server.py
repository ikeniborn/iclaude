"""Local MCP entry point. Start the regular launcher only for model calls."""

import argparse
import asyncio
import os
from pathlib import Path
import signal

from protocol import MCPProtocol, VERSION
from security import is_loopback_host
from tools import ClaudeTools
from transport_http import StreamableHttpTransport
from transport_stdio import StdioTransport


async def serve(args, token):
    stop = asyncio.Event()
    for sig in (signal.SIGINT, signal.SIGTERM):
        asyncio.get_running_loop().add_signal_handler(sig, stop.set)
    tools = ClaudeTools(args)
    protocol = MCPProtocol(tools)
    if args.transport == "http":
        transport = StreamableHttpTransport(protocol, host=args.host, port=args.port, auth_token=token)
    else:
        transport = StdioTransport(protocol)
    try:
        await transport.serve_forever(stop)
    finally:
        await tools.shutdown()


def main():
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
    args = parser.parse_args()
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
