"""User-configured MCP server management + live tool discovery."""
import json

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.database.base import get_session
from app.database.models import MCPServerConfig, User
from app.mcp.manager import mcp_tools_async, open_mcp_connection

router = APIRouter(prefix="/api/mcp", tags=["mcp"])


class ServerIn(BaseModel):
    name: str
    transport: str = "stdio"  # stdio | streamable_http | sse
    command: str | None = None
    args: list[str] | None = None
    url: str | None = None
    headers: dict[str, str] | None = None
    env: dict[str, str] | None = None


def _cfg_dict(row: MCPServerConfig) -> dict:
    return {"name": row.name, "transport": row.transport, "command": row.command,
            "args": row.args, "url": row.url, "headers": row.headers, "env": row.env}


@router.get("/servers")
async def list_servers(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_session)):
    rows = (await db.execute(select(MCPServerConfig).where(MCPServerConfig.user_id == user.id))).scalars().all()
    return [{"id": r.id, "name": r.name, "transport": r.transport, "command": r.command,
            "url": r.url, "created_at": r.created_at.isoformat()} for r in rows]


@router.post("/servers")
async def add_server(body: ServerIn, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_session)):
    if body.transport == "stdio" and not body.command:
        raise HTTPException(400, "stdio transport requires 'command'")
    if body.transport in ("streamable_http", "sse") and not body.url:
        raise HTTPException(400, f"{body.transport} transport requires 'url'")
    row = MCPServerConfig(
        user_id=user.id, name=body.name, transport=body.transport,
        command=body.command,
        args=json.dumps(body.args or []),
        url=body.url,
        headers=json.dumps(body.headers or {}),
        env=json.dumps(body.env or {}),
    )
    db.add(row)
    await db.commit()
    await db.refresh(row)
    return {"id": row.id, "name": row.name, "transport": row.transport}


@router.delete("/servers/{row_id}")
async def delete_server(row_id: int, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_session)):
    row = (await db.execute(select(MCPServerConfig).where(MCPServerConfig.id == row_id))).scalar_one_or_none()
    if row is None or row.user_id != user.id:
        raise HTTPException(404, "MCP server not found")
    await db.delete(row)
    await db.commit()
    return {"ok": True}


@router.get("/tools")
async def discover_tools(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_session)):
    """Connect to each of the user's MCP servers and return the tool list.
    Read-only discovery — no tool calls happen here."""
    rows = (await db.execute(select(MCPServerConfig).where(MCPServerConfig.user_id == user.id))).scalars().all()
    tools = []
    errors = []
    for row in rows:
        cfg = _cfg_dict(row)
        try:
            async with open_mcp_connection(cfg) as conn:
                for t in await conn.tools():
                    tools.append({"server": row.name, "name": t.name,
                                  "description": (t.description or "")[:300]})
        except Exception as exc:  # noqa: BLE001
            errors.append({"server": row.name, "error": f"{type(exc).__name__}: {str(exc)[:200]}"})
    return {"tools": tools, "connection_errors": errors}
