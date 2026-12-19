"""The LangGraph multi-agent orchestration graph.

Shape:
    START -> understand -> dispatch --router--> execute_step (Send, parallel)
                          ^                      |
                          +----------------------+
                          dispatch --router--> aggregate -> END

- `understand`: profiles attached datasets into shared context; the manager
  LLM builds a validated execution plan (structured output w/ JSON fallback).
- `dispatch`: a node that cascade-marks skipped steps (deps failed) and a
  router that fans out parallel `Send`s for ready steps; routes to
  `aggregate` when nothing is left.
- `execute_step`: one specialist runs a real LLM tool-calling loop with its
  allowlisted tools. Human-in-the-loop: tools call interrupt(); GraphInterrupt
  propagates out of the node and the checkpointer pauses the run. Resume
  re-invokes the node; interrupt() then returns the approval.
- `aggregate`: manager LLM combines step results into the final response.

The compiled graph is per user run (holds the user's LLM), so no cross-user
state or credentials leak.
"""
import asyncio
import json
import logging
import re
import shutil
from pathlib import Path
from typing import Any

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_core.tools import BaseTool
from pydantic import BaseModel, Field
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.errors import GraphInterrupt
from langgraph.graph import END, START, StateGraph
from langgraph.types import Send

from app.agents.base import _load_dataset, _profile_dataframe, make_toolsets
from app.agents.prompts.manager import MANAGER_SYSTEM
from app.agents.registry import AgentRegistry
from app.agents.specialists.definitions import SPEC_BY_ID
from app.agents.state import AgentState, make_step
from app.core.config import settings

log = logging.getLogger(__name__)

MAX_LLM_ROUNDS = 12
MAX_CONTEXT_CHARS = 40_000
MAX_DEP_RESULT_CHARS = 8_000
MAX_TOOL_OUTPUT_CHARS = 20_000


class PlanStepModel(BaseModel):
    agent: str = Field(description="sub-agent id, one of: " + ", ".join(sorted(SPEC_BY_ID)))
    task: str = Field(description="specific task, 1-3 sentences, names the dataset file to use")
    depends_on: list[int] = Field(default_factory=list,
                                  description="indices of earlier steps whose results this step needs")


class ExecutionPlanModel(BaseModel):
    steps: list[PlanStepModel] = Field(description="the execution plan, in dependency order")


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------
def _emit(events: list, type_: str, agent: str, message: str, **data) -> None:
    ev: dict[str, Any] = {"type": type_, "agent": agent, "message": message}
    ev.update(data)
    events.append(ev)


def _runs_dir(user_id: int, thread_id: str) -> Path:
    d = Path(settings.checkpoint_dir).parent / "runs" / str(user_id) / thread_id
    d.mkdir(parents=True, exist_ok=True)
    return d


# ---------------------------------------------------------------------------
# nodes
# ---------------------------------------------------------------------------
async def node_understand(state: AgentState, *, llm: BaseChatModel, registry: AgentRegistry) -> dict:
    user_id = state["user_id"]
    thread_id = state.get("thread_id") or "default"
    data_dir = _runs_dir(user_id, thread_id)
    for ref in state.get("dataset_refs") or []:
        src = Path(ref)
        if src.exists() and not (data_dir / src.name).exists():
            shutil.copy2(src, data_dir / src.name)

    events: list = []
    _emit(events, "manager_thinking", "manager", "Understanding request and datasets...")

    profiles: list[dict] = []
    for name in sorted(p.name for p in data_dir.iterdir() if p.is_file()
                       and p.suffix.lower() in (".csv", ".xlsx", ".json", ".parquet", ".db")):
        try:
            df = _load_dataset(str(data_dir / name))
            prof = {"file": name, **_profile_dataframe(df)}
            profiles.append(prof)
            _emit(events, "dataset_profiled", "manager",
                  f"Profiled {name}: {prof['rows']} rows x {len(prof['columns'])} cols")
        except Exception as exc:  # noqa: BLE001
            _emit(events, "dataset_profile_failed", "manager",
                  f"Could not profile {name}: {type(exc).__name__}: {str(exc)[:200]}")
    dataset_context = json.dumps(profiles, default=str)[:MAX_CONTEXT_CHARS] if profiles else "(no dataset attached)"

    agent_list = "\n".join(f"- {s.id}: {s.description}" for s in registry.specs())
    sys_prompt = MANAGER_SYSTEM.format(agent_list=agent_list, max_steps=settings.max_plan_steps)
    user_prompt = (f"Request:\n{state['request']}\n\n"
                   f"Available datasets:\n{dataset_context}\n\n"
                   f"Produce the execution plan.")

    plan_raw: list[dict[str, Any]] = []
    try:
        structured = llm.with_structured_output(ExecutionPlanModel)
        plan_model = await asyncio.wait_for(
            structured.ainvoke([SystemMessage(sys_prompt), HumanMessage(user_prompt)]),
            timeout=settings.agent_timeout_seconds)
        plan_raw = [s.model_dump() for s in plan_model.steps]
    except Exception as exc:  # noqa: BLE001 - fallback to JSON-in-text
        log.warning("structured plan failed (%s); text fallback", type(exc).__name__)
        try:
            resp = await asyncio.wait_for(
                llm.ainvoke([SystemMessage(sys_prompt),
                             HumanMessage(user_prompt + "\nRespond with only the JSON object.")]),
                timeout=settings.agent_timeout_seconds)
            text = resp.content if isinstance(resp.content, str) else str(resp.content)
            m = re.search(r"\{.*\}", text, re.DOTALL)
            if m:
                plan_model = ExecutionPlanModel.model_validate(json.loads(m.group(0)))
                plan_raw = [s.model_dump() for s in plan_model.steps]
        except Exception as exc2:  # noqa: BLE001
            _emit(events, "plan_failed", "manager", f"{type(exc).__name__}: {str(exc)[:200]}")
    if not plan_raw:
        plan_raw = [{"agent": "data_analyst", "task": state["request"], "depends_on": []}]
    try:
        from app.orchestration.routing import PlanError, validate_plan
        plan = validate_plan(plan_raw, settings.max_plan_steps)
    except PlanError as exc:
        plan = [{"agent": "data_analyst",
                 "task": f"{state['request']} [plan error: {exc}]", "depends_on": []}]
        _emit(events, "plan_fallback", "manager", f"Plan invalid ({exc}); single-step fallback.")

    _emit(events, "plan_ready", "manager",
          "Plan: " + " -> ".join(f"[{i}]{s['agent']}" for i, s in enumerate(plan)),
          plan=[{k: s[k] for k in ("agent", "task", "depends_on")} for s in plan])
    return {
        "execution_plan": plan,
        "dataset_context": dataset_context,
        "dataset_summary": {"files": [p["file"] for p in profiles]},
        "events": events,
    }


def _completed(state: AgentState) -> dict[int, dict]:
    return {s["step_index"]: s for s in state.get("step_outputs") or []}


def node_dispatch(state: AgentState) -> dict:
    """Node: cascade-skip steps whose dependencies failed/skipped."""
    plan = state.get("execution_plan") or []
    done = _completed(state)
    new_skips: list[dict] = []
    for i in range(len(plan)):
        if i in done:
            continue
        deps = plan[i].get("depends_on") or []
        if any(done[d]["status"] in ("failed", "skipped") for d in deps if d in done):
            new_skips.append(make_step(i, plan[i]["agent"], plan[i].get("task", ""),
                                       "skipped",
                                       error="dependency failed or skipped"))
    if new_skips:
        events: list = []
        for s in new_skips:
            _emit(events, "step_skipped", "manager", f"Step {s['step_index']} ({s['agent']}) skipped: {s['error']}")
        return {"step_outputs": new_skips, "events": events}
    return {}


def dispatch_router(state: AgentState) -> list[Send] | str:
    """Router: parallel Sends for ready steps, or 'aggregate' when the wave is done."""
    plan = state.get("execution_plan") or []
    done = _completed(state)
    remaining = [i for i in range(len(plan)) if i not in done]
    ready = [i for i in remaining
             if all(d in done and done[d]["status"] in ("completed", "skipped")
                    for d in (plan[i].get("depends_on") or []))]
    if not ready:
        return "aggregate"
    sends: list[Send] = []
    for i in ready[: settings.max_parallel_agent_steps]:
        step = plan[i]
        deps_ctx: list[str] = []
        for d in (step.get("depends_on") or []):
            dep = done.get(d)
            if dep and dep.get("result"):
                res = json.dumps(dep["result"], default=str)[:MAX_DEP_RESULT_CHARS]
                deps_ctx.append(f"## Result of step {d} ({dep['agent']}, status {dep['status']}):\n{res}")
        context = f"## Shared dataset context\n{state.get('dataset_context') or '(none)'}"
        if deps_ctx:
            context += "\n\n" + "\n\n".join(deps_ctx)
        sends.append(Send("execute_step", {
            "user_id": state["user_id"],
            "thread_id": state.get("thread_id") or "default",
            "request": state["request"],
            "step_index": i,
            "step_agent": step["agent"],
            "step_task": step["task"],
            "step_context": context[:MAX_CONTEXT_CHARS],
        }))
    return sends


async def _agent_loop(llm: BaseChatModel, tools: list[BaseTool], spec, task: str,
                      context: str, agent_events: list) -> tuple[str, str, list[str]]:
    """Run one specialist as an LLM tool-calling loop.

    Returns (result_text, status, tool_log). GraphInterrupt propagates.
    """
    from langchain_core.language_models import BaseChatModel as _BCM  # noqa: F401
    messages: list = [SystemMessage(spec.prompt),
                      HumanMessage(f"{context}\n\n---\n\nTASK: {task}")]
    try:
        llm_step = llm.bind_tools(tools) if tools else llm
    except (NotImplementedError, AttributeError):
        llm_step = llm  # model without native tool-calling: plain Q&A loop
    tool_log: list[str] = []
    result_text = ""
    for _ in range(MAX_LLM_ROUNDS):
        resp = await llm_step.ainvoke(messages)
        messages.append(resp)
        tool_calls = getattr(resp, "tool_calls", None) or []
        if not tool_calls:
            result_text = resp.content if isinstance(resp.content, str) else str(resp.content)
            break
        for tc in tool_calls:
            name, args = tc["name"], tc.get("args", {})
            fn = next((t for t in tools if t.name == name), None)
            _emit(agent_events, "tool_call", spec.id,
                  f"{name}({json.dumps(args, default=str)[:300]})")
            if fn is None:
                out = json.dumps({"error": f"unknown tool {name!r}"})
            else:
                out = await fn.ainvoke(args)
            out_text = out if isinstance(out, str) else json.dumps(out, default=str)
            tool_log.append(f"{name} -> {out_text[:300]}")
            _emit(agent_events, "tool_result", spec.id, f"{name} ({len(out_text)} chars)")
            messages.append(ToolMessage(content=out_text[:MAX_TOOL_OUTPUT_CHARS],
                                        tool_call_id=str(tc.get("id", "tc"))))
    else:
        last = messages[-1]
        result_text = "(reached max tool rounds)\n" + (
            last.content if isinstance(last.content, str) else str(last.content))
    return result_text, "completed", tool_log


async def node_execute_step(state: AgentState, *, llm: BaseChatModel, registry: AgentRegistry) -> dict:
    user_id = state["user_id"]
    thread_id = state.get("thread_id") or "default"
    i, agent_id = state["step_index"], state["step_agent"]
    task, context = state["step_task"], state.get("step_context", "")
    data_dir = str(_runs_dir(user_id, thread_id))

    events: list = []
    _emit(events, "agent_start", agent_id, f"Starting: {task[:200]}")
    spec = SPEC_BY_ID[agent_id]
    state_holder: dict[str, Any] = {"run_dir": data_dir}
    toolsets = make_toolsets(data_dir, state_holder)
    tools: list[BaseTool] = []
    for g in spec.tool_groups:
        tools.extend(toolsets.get(g, []))

    try:
        result_text, status, tool_log = await _agent_loop(llm, tools, spec, task, context, events)
    except GraphInterrupt:
        _emit(events, "approval_required", agent_id, "Paused: waiting for user approval")
        raise
    except Exception as exc:  # noqa: BLE001
        result_text = f"(agent failed: {type(exc).__name__}: {str(exc)[:500]})"
        status, tool_log = "failed", []
        _emit(events, "agent_failed", agent_id, str(exc)[:300])
    if status == "completed":
        _emit(events, "agent_done", agent_id, f"Completed: {result_text[:200]}")

    step = make_step(i, agent_id, task, status,
                     result={"summary": result_text[:12_000], "tools_used": tool_log},
                     error=None if status == "completed" else result_text[:500])
    return {"step_outputs": [step], "events": events}


async def node_aggregate(state: AgentState, *, llm: BaseChatModel, registry: AgentRegistry) -> dict:
    plan = state.get("execution_plan") or []
    outs = _completed(state)
    events: list = []
    _emit(events, "manager_thinking", "manager", "Combining results...")
    findings: list[str] = []
    for i in range(len(plan)):
        step = outs.get(i)
        agent = plan[i]["agent"]
        if step is None:
            continue
        if step["status"] == "completed":
            findings.append(f"### [{agent}] {plan[i].get('task', '')}\n{step['result']['summary']}")
        elif step["status"] == "failed":
            findings.append(f"### [{agent}] FAILED: {step.get('error')}")
        else:
            findings.append(f"### [{agent}] SKIPPED: {step.get('error')}")
    if not findings:
        final = "(no agents produced results)"
        quality: dict = {"steps": len(plan)}
    else:
        qa = "\n\n".join(findings)
        sys_prompt = (
            "You are the Data Analyst Manager. Below are completed sub-agent findings. "
            "Write the final user-facing answer: a clear, professional markdown report. "
            "Lead with the direct answer to the user's request, then key findings (each with "
            "the number that supports it), then caveats/limitations. Surface any "
            "quality_assurance verdict prominently. Do not invent findings absent from the "
            "sub-agent outputs."
        )
        resp = await llm.ainvoke([SystemMessage(sys_prompt),
                                  HumanMessage(f"User request:\n{state['request']}\n\n"
                                               f"Sub-agent findings:\n{qa}")])
        final = resp.content if isinstance(resp.content, str) else str(resp.content)
        quality = {"steps": len(plan),
                   "completed": sum(1 for o in outs.values() if o["status"] == "completed"),
                   "failed": sum(1 for o in outs.values() if o["status"] == "failed")}
    _emit(events, "manager_final", "manager", "Final response ready", chars=len(final))
    return {"aggregated_findings": final, "final_response": final,
            "quality_report": quality, "events": events}


# ---------------------------------------------------------------------------
# graph factory
# ---------------------------------------------------------------------------
def build_graph(llm: BaseChatModel, registry: AgentRegistry,
                checkpointer: BaseCheckpointSaver | None = None):
    g = StateGraph(AgentState)

    async def understand(s: AgentState):
        return await node_understand(s, llm=llm, registry=registry)

    async def exec_step(s: AgentState):
        return await node_execute_step(s, llm=llm, registry=registry)

    async def aggregate(s: AgentState):
        return await node_aggregate(s, llm=llm, registry=registry)

    g.add_node("understand", understand)
    g.add_node("dispatch", node_dispatch)
    g.add_node("execute_step", exec_step)
    g.add_node("aggregate", aggregate)
    g.add_edge(START, "understand")
    g.add_edge("understand", "dispatch")
    g.add_edge("execute_step", "dispatch")
    g.add_conditional_edges("dispatch", dispatch_router, ["execute_step", "aggregate"])
    g.add_edge("aggregate", END)
    return g.compile(checkpointer=checkpointer)


async def direct_agent_run(llm: BaseChatModel, agent_id: str, task: str,
                           context: str = "", data_dir: str | None = None,
                           user_id: int = 1, thread_id: str = "direct") -> str:
    """Interact with one specialist directly (explicit selection path)."""
    spec = SPEC_BY_ID[agent_id]
    d = data_dir or str(_runs_dir(user_id, thread_id))
    state_holder: dict[str, Any] = {"run_dir": d}
    toolsets = make_toolsets(d, state_holder)
    tools: list[BaseTool] = []
    for gr in spec.tool_groups:
        tools.extend(toolsets.get(gr, []))
    events: list = []
    result, _, _ = await _agent_loop(llm, tools, spec, task, context, events)
    return result
