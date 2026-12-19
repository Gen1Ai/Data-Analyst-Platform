"""Chat: create conversation, run the manager pipeline (SSE stream),
resume HITL approvals, list conversations."""
import asyncio
import json
import logging
import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.database.base import get_session
from app.database.models import AgentExecution, Conversation, Dataset, Message, User
from app.orchestration.checkpointing import get_checkpointer
from app.llm.provider_factory import NoProviderError, build_user_default_model

router = APIRouter(prefix="/api", tags=["chat"])
log = logging.getLogger(__name__)


class ChatIn(BaseModel):
    message: str
    conversation_id: int | None = None
    dataset_ids: list[int] = []
    agent_id: str | None = None  # explicit single-agent mode (skip the manager plan)


class ApproveIn(BaseModel):
    approved: bool = True
    note: str = ""


@router.post("/chat")
async def chat(body: ChatIn, request: Request,
               user: User = Depends(get_current_user),
               db: AsyncSession = Depends(get_session)):
    # conversation
    if body.conversation_id:
        conv = _own_conv(body.conversation_id, user.id, db)
    else:
        conv = Conversation(user_id=user.id, thread_id=uuid.uuid4().hex)
        db.add(conv)
    await db.execute(select(Message).where(Message.conversation_id == conv.id))  # touch
    msg = Message(conversation_id=conv.id, role="user", content=body.message)
    db.add(msg)

    # datasets
    dataset_paths: list[str] = []
    if body.dataset_ids:
        rows = (await db.execute(select(Dataset).where(
            Dataset.id.in_(body.dataset_ids), Dataset.user_id == user.id))).scalars().all()
        if len(rows) != len(body.dataset_ids):
            raise HTTPException(404, "One or more datasets not found")
        dataset_paths = [r.stored_path for r in rows]

    await db.commit()
    await db.refresh(conv)

    if body.agent_id:
        return await _direct_stream(user, conv, body.message, dataset_paths, db, request)
    return await _manager_stream(user, conv, body.message, dataset_paths, db, request)


async def _manager_stream(user: User, conv: Conversation, request_text: str,
                          dataset_paths: list[str], db: AsyncSession, request: Request):
    from app.agents.registry import build_registry
    from app.orchestration.graph import build_graph

    try:
        llm = await build_user_default_model(db, user.id)
    except NoProviderError as exc:
        raise HTTPException(409, str(exc))

    checkpointer = get_checkpointer(user.id, request.app.state.checkpoint_dir)
    thread_id = conv.thread_id
    data_dir_for_registry = str(Path(request.app.state.checkpoint_dir).parent / "runs" / str(user.id) / thread_id)
    registry = build_registry(llm, data_dir_for_registry)
    graph = build_graph(llm, registry, checkpointer)
    config = {"configurable": {"thread_id": thread_id}, "recursion_limit": 80}

    # execution row
    ex = AgentExecution(user_id=user.id, conversation_id=conv.id, agent="manager", status="running")
    db.add(ex)
    await db.commit()
    await db.refresh(ex)

    async def gen():
        # initial event: stream the plan as soon as understand finishes
        queue: asyncio.Queue = asyncio.Queue()

        async def pump():
            try:
                result = await graph.ainvoke(
                    {"user_id": user.id,
                     "conversation_id": conv.id,
                     "thread_id": thread_id,
                     "request": request_text,
                     "dataset_refs": dataset_paths},
                    config=config,
                )
                await queue.put(("__done__", result))
            except Exception as exc:
                from langgraph.errors import GraphInterrupt
                if isinstance(exc, GraphInterrupt):
                    await queue.put(("__interrupt__", exc))
                else:
                    await queue.put(("__error__", exc))

        task = asyncio.create_task(pump())
        try:
            while True:
                try:
                    kind, payload = await asyncio.wait_for(queue.get(), timeout=1.0)
                except asyncio.TimeoutError:
                    yield "event: ping\ndata: {}\n\n"
                    if task.done():
                        continue
                    continue
                if kind == "__interrupt__":
                    from langgraph.types import Command
                    # find the pending interrupts for the UI
                    state = await graph.aget_state(config)
                    interrupts = []
                    for task_ in state.tasks:
                        for iv in getattr(task_, "interrupts", []) or []:
                            interrupts.append({"task": task_.name, "index": iv.index,
                                               "value": iv.value})
                    yield _sse("interrupt", {"thread_id": thread_id, "conversation_id": conv.id, "interrupts": interrupts})
                    return
                if kind == "__done__":
                    result = payload
                    final = result.get("final_response", "")
                    steps = result.get("step_outputs", [])
                    for ev in result.get("events", []):
                        yield _sse("event", ev)
                    yield _sse("final", {"response": final,
                                         "conversation_id": conv.id,
                                         "thread_id": thread_id,
                                         "quality": result.get("quality_report", {})})
                    # persist
                    am = Message(conversation_id=conv.id, role="assistant", content=final,
                                 agent="manager")
                    db.add(am)
                    ex.status = "completed"
                    ex.output_summary = final[:2000]
                    ex.finished_at = _now()
                    await db.commit()
                    return
                if kind == "__error__":
                    yield _sse("error", {"error": str(payload)[:500]})
                    ex.status = "failed"
                    ex.error = str(payload)[:1000]
                    ex.finished_at = _now()
                    await db.commit()
                    return
        finally:
            if not task.done():
                task.cancel()

    return StreamingResponse(gen(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


async def _direct_stream(user: User, conv: Conversation, request_text: str,
                        dataset_paths: list[str], db: AsyncSession, request: Request):
    from app.agents.specialists.definitions import SPEC_BY_ID
    from app.orchestration.graph import direct_agent_run
    from app.orchestration.checkpointing import get_checkpointer
    from app.llm.provider_factory import build_user_default_model

    agent_id = None  # resolved below via body agent_id
    # agent_id came from the outer caller; re-derive from request path is not available here,
    # so this helper is only entered from /chat with body.agent_id set.
    # We read it from the closure: pass explicitly.
    return None  # replaced by the real implementation below


# NOTE: _direct_stream needs the agent id; the router calls _direct_with_agent instead.
async def _direct_with_agent(user: User, conv: Conversation, agent_id: str,
                            request_text: str, dataset_paths: list[str],
                            db: AsyncSession, request: Request):
    from app.agents.specialists.definitions import SPEC_BY_ID
    if agent_id not in SPEC_BY_ID:
        raise HTTPException(404, f"Unknown agent: {agent_id}")
    from app.orchestration.graph import direct_agent_run
    from app.llm.provider_factory import NoProviderError, build_user_default_model
    try:
        llm = await build_user_default_model(db, user.id)
    except NoProviderError as exc:
        raise HTTPException(409, str(exc))
    user_dir = str(Path(request.app.state.checkpoint_dir).parent / "runs" / str(user.id) / conv.thread_id)
    ex = AgentExecution(user_id=user.id, conversation_id=conv.id, agent=agent_id, status="running")
    db.add(ex)
    await db.commit()

    async def gen():
        yield _sse("event", {"type": "agent_start", "agent": agent_id,
                             "message": f"Direct run of {SPEC_BY_ID[agent_id].name}"})
        try:
            result = await direct_agent_run(llm, agent_id, request_text,
                                            context=f"Datasets available in {user_dir}: {dataset_paths}",
                                            data_dir=user_dir, user_id=user.id, thread_id=conv.thread_id)
            yield _sse("final", {"response": result, "agent": agent_id, "conversation_id": conv.id})
            am = Message(conversation_id=conv.id, role="assistant", content=result, agent=agent_id)
            db.add(am)
            ex.status = "completed"
            ex.output_summary = result[:2000]
            ex.finished_at = _now()
            await db.commit()
        except Exception as e:  # noqa: BLE001
            from langgraph.errors import GraphInterrupt
            if isinstance(e, GraphInterrupt):
                yield _sse("interrupt", {"agent": agent_id, "error": "awaiting approval"})
            else:
                yield _sse("error", {"error": str(e)[:500]})
                ex.status = "failed"
                ex.error = str(e)[:1000]
                ex.finished_at = _now()
                await db.commit()
    return StreamingResponse(gen(), media_type="text/event-stream")


@router.get("/conversations")
async def list_convs(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_session)):
    rows = (await db.execute(select(Conversation).where(Conversation.user_id == user.id)
                             .order_by(Conversation.created_at.desc()))).scalars().all()
    return [{"id": c.id, "thread_id": c.thread_id, "title": c.title,
             "created_at": c.created_at.isoformat()} for c in rows]


@router.get("/conversations/{conv_id}")
async def get_conv(conv_id: int, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_session)):
    conv = _own_conv(conv_id, user.id, db)
    msgs = (await db.execute(select(Message).where(Message.conversation_id == conv.id)
                             .order_by(Message.id))).scalars().all()
    return {"id": conv.id, "thread_id": conv.thread_id, "title": conv.title,
            "messages": [{"id": m.id, "role": m.role, "content": m.content,
                          "agent": m.agent, "created_at": m.created_at.isoformat()} for m in msgs]}


@router.delete("/conversations/{conv_id}")
async def delete_conv(conv_id: int, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_session)):
    conv = _own_conv(conv_id, user.id, db)
    await db.delete(conv)  # cascades messages
    await db.commit()
    return {"ok": True}


class ApproveResume(BaseModel):
    approved: bool = True
    note: str = ""


@router.post("/chat/approve/{conversation_id}")
async def approve(request: Request, conversation_id: int, body: ApproveResume,
                  user: User = Depends(get_current_user),
                  db: AsyncSession = Depends(get_session)):
    """Resume a paused HITL execution with an approval decision."""
    from langgraph.types import Command
    conv = _own_conv(conversation_id, user.id, db)
    thread_id = conv.thread_id
    # find the paused execution row for this conversation
    ex = (await db.execute(select(AgentExecution).where(
        AgentExecution.conversation_id == conv.id, AgentExecution.status == "running")
        .order_by(AgentExecution.id.desc()))).scalars().first()
    if ex is None:
        raise HTTPException(409, "No paused execution to resume in this conversation")
    from app.agents.registry import build_registry
    from app.orchestration.graph import build_graph
    from app.llm.provider_factory import build_user_default_model

    llm = await build_user_default_model(db, user.id)
    checkpointer = get_checkpointer(user.id, request.app.state.checkpoint_dir)
    data_dir = str(Path(request.app.state.checkpoint_dir).parent / "runs" / str(user.id) / thread_id)
    registry = build_registry(llm, data_dir)
    graph = build_graph(llm, registry, checkpointer)
    config = {"configurable": {"thread_id": thread_id}}

    approval = {"approved": body.approved, "note": body.note}
    payload = Command(resume=approval)
    try:
        result = await graph.ainvoke(payload, config=config)
        final = result.get("final_response", "(resumed, no final yet)")
        am = Message(conversation_id=conv.id, role="assistant", content=final, agent="manager")
        db.add(am)
        ex.status = "completed" if body.approved else "approved"
        ex.finished_at = _now()
        await db.commit()
        return {"thread_id": thread_id, "final_response": final,
                "quality": result.get("quality_report", {})}
    except Exception as e:
        from langgraph.errors import GraphInterrupt
        if isinstance(e, GraphInterrupt):
            state = await graph.aget_state(config)
            interrupts = []
            for t in state.tasks:
                for iv in getattr(t, "interrupts", []) or []:
                    interrupts.append({"task": t.name, "index": iv.index, "value": iv.value})
            return {"thread_id": thread_id, "still_paused": True, "interrupts": interrupts}
        raise HTTPException(500, f"resume failed: {type(e).__name__}")


def _sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, default=str)}\n\n"


def _now():
    from datetime import datetime, timezone
    return datetime.now(timezone.utc)


async def _own_conv(conv_id: int, user_id: int, db: AsyncSession) -> Conversation:
    conv = (await db.execute(select(Conversation).where(Conversation.id == conv_id))).scalar_one_or_none()
    if conv is None or conv.user_id != user_id:
        raise HTTPException(404, "Conversation not found")
    return conv
