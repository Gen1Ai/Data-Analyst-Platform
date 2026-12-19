"""Agent catalog + execution history + direct execution."""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.api.chat import _direct_with_agent, _sse  # reuse direct stream
from app.agents.registry import list_agent_metadata
from app.database.base import get_session
from app.database.models import AgentExecution, User
import uuid

router = APIRouter(prefix="/api/agents", tags=["agents"])


@router.get("")
async def list_agents():
    return list_agent_metadata()


@router.get("/{agent_id}")
async def get_agent(agent_id: str):
    for a in list_agent_metadata():
        if a["id"] == agent_id:
            return a
    raise HTTPException(404, "Unknown agent")


class ExecuteIn(BaseModel):
    task: str
    conversation_id: int | None = None


@router.post("/{agent_id}/execute")
async def execute(agent_id: str, body: ExecuteIn, request: "Request",
                  user: User = Depends(get_current_user),
                  db: AsyncSession = Depends(get_session)):
    from fastapi import Request as _R  # noqa
    # create ad-hoc conversation if none given
    from app.database.models import Conversation, Message
    if body.conversation_id:
        from app.api.chat import _own_conv
        conv = _own_conv(body.conversation_id, user.id, db)
    else:
        conv = Conversation(user_id=user.id, thread_id=uuid.uuid4().hex, title=f"Direct: {agent_id}")
        db.add(conv)
        await db.commit()
        await db.refresh(conv)
    db.add(Message(conversation_id=conv.id, role="user", content=body.task, agent=agent_id))
    await db.commit()
    return await _direct_with_agent(user, conv, agent_id, body.task, [], db, request)


@router.get("/executions")
async def executions(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_session)):
    rows = (await db.execute(select(AgentExecution).where(AgentExecution.user_id == user.id)
                             .order_by(AgentExecution.started_at.desc()).limit(100))).scalars().all()
    return [{"id": r.id, "agent": r.agent, "status": r.status,
             "conversation_id": r.conversation_id,
             "started_at": r.started_at.isoformat(),
             "finished_at": r.finished_at.isoformat() if r.finished_at else None,
             "output_summary": r.output_summary} for r in rows]
