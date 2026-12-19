"""End-to-end graph test with a mock LLM (no API keys):
proves planning, Send-based dependency dispatch, per-step execution, aggregation."""
import asyncio
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage
from langchain_core.outputs import ChatGeneration, ChatResult

from app.agents.registry import build_registry
from app.core import config as config_mod
from app.orchestration import graph as g
from app.orchestration.graph import ExecutionPlanModel, PlanStepModel, build_graph


class _SyncFn:
    """Callable object exposing .ainvoke for with_structured_output."""
    def __init__(self, fn):
        self._fn = fn
    async def ainvoke(self, messages, **kw):
        return self._fn(messages)


class MockLLM(BaseChatModel):
    @property
    def _llm_type(self):
        return "mock"

    def with_structured_output(self, schema, **kw):
        def fake(messages):
            return schema(steps=[
                PlanStepModel(agent="data_analyst", task="summarize the dataset", depends_on=[]),
                PlanStepModel(agent="data_visualization", task="make a chart", depends_on=[0]),
            ])
        return _SyncFn(fake)

    def _generate(self, messages, stop=None, run_manager=None, **kw):
        text = " ".join(str(m.content) for m in messages)
        if "TASK: " in text:
            msg = AIMessage(content="Step result: Total = 42.")
        else:
            msg = AIMessage(content="## Final\nEverything checked. Total revenue = 42.")
        return ChatResult(generations=[ChatGeneration(message=msg)])


def test_graph_end_to_end(tmp_path, monkeypatch):
    monkeypatch.setattr(config_mod.settings, "checkpoint_dir", tmp_path / "ck")
    monkeypatch.setattr(g.settings, "checkpoint_dir", tmp_path / "ck")

    llm = MockLLM()
    registry = build_registry(llm, str(tmp_path))
    graph = build_graph(llm, registry, checkpointer=None)

    result = asyncio.run(graph.ainvoke({
        "user_id": 999, "thread_id": "t-e2e",
        "request": "analyze my data", "dataset_refs": [],
    }))

    assert result["final_response"].startswith("## Final")
    statuses = sorted(s["status"] for s in result["step_outputs"])
    assert statuses == ["completed", "completed"], statuses
    types = [e["type"] for e in result["events"]]
    assert "plan_ready" in types
    assert types.count("agent_start") == 2
    # dependency ordering respected: data_analyst ran before data_visualization
    idx = {s["agent"]: i for i, s in enumerate(result["step_outputs"])}
    assert idx["data_analyst"] < idx["data_visualization"]
