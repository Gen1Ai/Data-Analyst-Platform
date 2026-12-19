"""Typed shared state for the LangGraph multi-agent platform."""
import operator
from typing import Annotated, Any, TypedDict

# Event shapes emitted to the SSE stream (frontend execution activity panel).
AgentEvent = dict[str, Any]  # {type, agent, message, data}


class AgentState(TypedDict, total=False):
    # --- Identity / routing ---
    user_id: int
    conversation_id: int | None
    thread_id: str
    request: str
    # Manager's dynamic execution plan: list of {agent, task, depends_on[]}
    execution_plan: list[dict[str, Any]]

    # --- Dataset context (loaded once, shared by all agents) ---
    dataset_refs: list[str]        # stored paths of datasets attached to this run
    dataset_context: str           # compact profile: columns, dtypes, rows, head
    dataset_summary: dict[str, Any]

    # --- Per-step execution records ---
    step_outputs: Annotated[list[dict[str, Any]], operator.add]
    # each: {step_index, agent, task, status, result, error}

    # --- Events for the frontend activity panel (streamed) ---
    events: Annotated[list[AgentEvent], operator.add]

    # --- Aggregation / final ---
    aggregated_findings: str
    quality_report: dict[str, Any]
    final_response: str
    generated_artifacts: Annotated[list[dict[str, Any]], operator.add]
    # each: {kind, name, path, mime}


def make_step(index: int, agent: str, task: str, status: str,
              result: Any = None, error: str | None = None) -> dict[str, Any]:
    return {"step_index": index, "agent": agent, "task": task,
            "status": status, "result": result, "error": error}

# Per-`Send` payload keys (declared so parallel execute_step tasks type-check).
class _StepPayload(TypedDict, total=False):
    user_id: int
    thread_id: str
    request: str
    step_index: int
    step_agent: str
    step_task: str
    step_context: str


class AgentState(AgentState, _StepPayload):  # type: ignore[misc]
    pass
