"""MCP server connection + tool registry.

Each user configures their own MCP servers (stdio / streamable_http / sse).
Tools are grouped by allowlist so agents only see what their job needs:
  database  -> sql agent
  research  -> competitor_intelligence, marketing_analytics
  files     -> report_generator, data_cleaning
  default   -> anything unmatched is hidden (opt-in only).
"""
import json
import logging
from contextlib import asynccontextmanager
from typing import Any, AsyncIterator

from mcp import ClientSession
from mcp.client.sse import sse_client
from mcp.client.stdio import StdioServerParameters, stdio_client
from mcp.client.streamable_http import streamable_http_client

log = logging.getLogger(__name__)

# tool-name-group heuristics (first match wins)
_GROUP_RULES: list[tuple[str, tuple[str, ...]]] = [
    ("database", ("postgres", "mysql", "sqlite", "sql", "db_", "database")),
    ("research", ("search", "fetch", "web", "http", "brave", "google", "scrape")),
    ("files", ("fs_", "filesystem", "read_file", "write_file", "list_dir", "drive", "sheets")),
]


def group_for_tool(name: str) -> str:
    n = name.lower()
    for group, keys in _GROUP_RULES:
        if any(k in n for k in keys):
            return group
    return "default"


class MCPConnection:
    def __init__(self, session: ClientSession, transport: str, name: str):
        self.session = session
        self.transport = transport
        self.name = name
        self._tools: list[Any] | None = None

    async def tools(self) -> list[Any]:
        if self._tools is None:
            res = await self.session.list_tools()
            self._tools = res.tools
        return self._tools

    async def call(self, tool_name: str, args: dict[str, Any]) -> str:
        res = await self.session.call_tool(tool_name, args)
        parts = []
        for c in res.content:
            if hasattr(c, "text"):
                parts.append(c.text)
        return "\n".join(parts)


@asynccontextmanager
async def open_mcp_connection(cfg: dict[str, Any]) -> AsyncIterator[MCPConnection]:
    """Open one user-configured MCP server. cfg: {name, transport, command, args, url, env}."""
    transport = cfg.get("transport", "stdio")
    if transport == "stdio":
        params = StdioServerParameters(
            command=cfg["command"],
            args=json.loads(cfg.get("args") or "[]"),
            env={k: v for k, v in (json.loads(cfg.get("env") or "{}")).items()},
        )
        async with stdio_client(params) as (read, write):
            async with ClientSession(read, write) as session:
                yield MCPConnection(session, "stdio", cfg.get("name", "stdio"))
    elif transport == "streamable_http":
        headers = json.loads(cfg.get("headers") or "{}") or None
        async with streamable_http_client(cfg["url"], headers=headers) as (r, w, _):
            async with ClientSession(r, w) as session:
                yield MCPConnection(session, "streamable_http", cfg.get("name", "http"))
    elif transport == "sse":
        async with sse_client(cfg["url"]) as (r, w):
            async with ClientSession(r, w) as session:
                yield MCPConnection(session, "sse", cfg.get("name", "sse"))
    else:
        raise ValueError(f"unsupported mcp transport: {transport}")


class UserMCPManager:
    """Holds open connections for one user's configured servers."""

    def __init__(self, user_id: int):
        self.user_id = user_id
        self._connections: list[MCPConnection] = []

    @property
    def connections(self) -> list[MCPConnection]:
        return self._connections

    def add(self, conn: MCPConnection) -> None:
        self._connections.append(conn)

    async def list_tools(self, allowed_groups: tuple[str, ...] = ("database", "research", "files")) -> list[dict[str, Any]]:
        """Flatten tools across the user's servers, keep only allowlisted groups.
        Each: {server, name, description, group, input_schema}."""
        out: list[dict[str, Any]] = []
        for conn in self._connections:
            try:
                for t in await conn.tools():
                    group = group_for_tool(t.name)
                    if group not in allowed_groups:
                        continue
                    out.append({"server": conn.name, "name": t.name,
                                "description": t.description or "",
                                "group": group, "input_schema": t.inputSchema or {}})
            except Exception as exc:  # noqa: BLE001 - one bad server must not kill the rest
                log.warning("mcp list_tools failed for %s: %s", conn.name, exc)
        return out

    async def call_tool(self, server: str, tool_name: str, args: dict[str, Any]) -> str:
        for conn in self._connections:
            if conn.name == server:
                return await conn.call(tool_name, args)
        raise KeyError(f"no mcp server named {server!r} for user {self.user_id}")

    async def close(self) -> None:
        # ClientSession lifetimes are managed by open_mcp_connection context managers;
        # this hook exists so callers can hold the manager for the request lifetime.
        self._connections = []


def build_mcp_tools(user_id: int, server_cfgs: list[dict[str, Any]],
                    allowed_groups: tuple[str, ...]) -> "list":
    """Create LangChain tool wrappers for the user's MCP servers, filtered by group.

    Runs the full connect->list->wrap cycle. For production scale, persist
    sessions in a pool; the per-run model is correct and simple.
    """
    from langchain_core.tools import tool as _lc_tool
    from mcp import ClientSession as _CS
    import asyncio

    tools: list = []

    async def _run():
        for cfg in server_cfgs:
            try:
                async with open_mcp_connection(cfg) as conn:
                    for t in await conn.tools():
                        if group_for_tool(t.name) not in allowed_groups:
                            continue
                        server, tname, tschema, tdesc = conn.name, t.name, t.inputSchema or {}, t.description or ""
                        def _make(srv=server, tn=tname, schema=tschema):
                            @_lc_tool
                            async def mcp_tool(arguments: dict) -> str:
                                # Re-open per call: safe, stateless, avoids session leaks.
                                async with open_mcp_connection(cfg) as c:
                                    return await c.call(tn, arguments)
                            mcp_tool.name = f"mcp__{srv}__{tn}"
                            mcp_tool.description = f"[MCP {srv}] {tdesc}"
                            mcp_tool.args = {"arguments": dict[str, Any]}
                            return mcp_tool
                        tools.append(_make())
            except Exception as exc:  # noqa: BLE001
                log.warning("mcp server %s unavailable: %s", cfg.get("name"), exc)
    asyncio.get_event_loop().run_until_complete(_run()) if not _in_loop() else None
    return tools


def _in_loop() -> bool:
    try:
        import asyncio
        asyncio.get_running_loop()
        return True
    except RuntimeError:
        return False


async def mcp_tools_async(user_id: int, server_cfgs: list[dict[str, Any]],
                          allowed_groups: tuple[str, ...] = ("database", "research", "files")) -> list:
    """Async version of build_mcp_tools — use this from the API layer."""
    from langchain_core.tools import tool as _lc_tool
    tools: list = []
    for cfg in server_cfgs:
        try:
            async with open_mcp_connection(cfg) as conn:
                for t in await conn.tools():
                    if group_for_tool(t.name) not in allowed_groups:
                        continue
                    server, tname, tdesc = conn.name, t.name, t.description or ""
                    cfg_ref = cfg

                    @_lc_tool
                    async def mcp_tool(arguments: dict, _srv=server, _tn=tname, _cfg=cfg_ref) -> str:
                        async with open_mcp_connection(_cfg) as c:
                            return await c.call(_tn, arguments)
                    mcp_tool.name = f"mcp__{server}__{tname}"
                    mcp_tool.description = f"[MCP {server}] {tdesc}"
                    mcp_tool.args = {"arguments": dict[str, Any]}
                    tools.append(mcp_tool)
        except Exception as exc:  # noqa: BLE001
            log.warning("mcp server %s unavailable: %s", cfg.get("name"), exc)
    return tools
