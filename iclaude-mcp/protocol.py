"""MCP JSON-RPC requests and connection-local cancellation."""

import asyncio
import json

from tools import TOOLS, ToolError

VERSION = "1.0.0"


class MCPProtocol:
    def __init__(self, tools):
        self.tools = tools
        self.pending = {}

    async def handle_message(self, message, *, send_notification=None):
        reply = {"jsonrpc": "2.0", "id": None}

        def error(code, text):
            return {**reply, "error": {"code": code, "message": text}}

        if not isinstance(message, dict) or message.get("jsonrpc") != "2.0":
            return error(-32600, "Invalid request")
        method = message.get("method")
        params = message.get("params", {})
        ident = message.get("id")
        if not isinstance(method, str) or ("id" in message and type(ident) not in (str, int)):
            return error(-32600, "Invalid request")
        reply["id"] = ident
        if not isinstance(params, dict):
            return error(-32602, "Invalid params") if "id" in message else None
        if "id" not in message:
            target = params.get("requestId")
            if method == "notifications/cancelled" and type(target) in (str, int):
                if target in self.pending:
                    self.pending[target].cancel()
            return None
        if method == "initialize":
            version = params.get("protocolVersion")
            if version not in ("2024-11-05", "2025-03-26", "2025-06-18", "2025-11-25"):
                version = "2025-03-26"
            result = {
                "protocolVersion": version,
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "iclaude-mcp", "version": VERSION},
            }
        elif method == "ping":
            result = {}
        elif method == "tools/list":
            result = {"tools": list(TOOLS.values())}
        elif method == "tools/call":
            name, args = params.get("name"), params.get("arguments", {})
            if not isinstance(name, str) or name not in TOOLS or not isinstance(args, dict):
                return error(-32602, "Unknown tool or invalid arguments")
            if ident in self.pending:
                return error(-32600, "Duplicate request id")
            self.pending[ident] = asyncio.current_task()
            try:
                payload = await self.tools.call(name, args)
            except ToolError as exc:
                payload = {"status": "failed", "error": str(exc)}
            except asyncio.CancelledError:
                return error(-32800, "Request cancelled")
            except Exception:
                return error(-32603, "Tool execution failed")
            finally:
                self.pending.pop(ident, None)
            result = {
                "structuredContent": payload,
                "isError": payload.get("status") == "failed",
                "content": [{"type": "text", "text": json.dumps(payload)}],
            }
        else:
            return error(-32601, "Method not found")
        return {**reply, "result": result}
