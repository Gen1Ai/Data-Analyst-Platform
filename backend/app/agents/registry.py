"""Agent registry: builds each specialist's runnable agent from spec + user LLM."""
from dataclasses import dataclass
from typing import Any, Sequence

from langchain.agents import create_agent
from langchain_core.language_models import BaseChatModel
from langchain_core.tools import BaseTool

from app.agents.specialists.definitions import AgentSpec, SPEC_BY_ID, all_specs
from app.agents.base import make_toolsets

@dataclass
class RunnableAgent:
    spec: AgentSpec
    agent: Any  # compiled LangGraph agent

    @property
    def id(self) -> str:
        return self.spec.id

    async def run(self, task: str, context: str = "") -> str:
        """Run one specialist step. Returns the final text response."""
        user_msg = task
        if context:
            user_msg = f"{context}\n\n---\n\nTask: {task}"
        result = await self.agent.ainvoke(
            {"messages": [
                {"role": "user", "content": user_msg}
            ]},
            config={"recursion_limit": 24},
        )
        msgs = result.get("messages", [])
        if not msgs:
            return "(no output produced)"
        last = msgs[-1]
        content = getattr(last, "content", str(last))
        return content if isinstance(content, str) else str(content)


class AgentRegistry:
    """Holds built RunnableAgents for one execution context (user + datasets)."""

    def __init__(self, agent_specs: list[AgentSpec], llm: BaseChatModel,
                 tools_by_group: dict[str, list[BaseTool]]):
        self._by_id: dict[str, RunnableAgent] = {}
        for spec in agent_specs:
            tool_groups = spec.tool_groups
            tools: list[BaseTool] = []
            for g in tool_groups:
                tools.extend(tools_by_group.get(g, []))
            agent = create_agent(
                model=llm,
                tools=tools,
                system_prompt=spec.prompt,
                name=spec.id,
            )
            self._by_id[spec.id] = RunnableAgent(spec=spec, agent=agent)

    def get(self, agent_id: str) -> RunnableAgent:
        if agent_id not in self._by_id:
            raise KeyError(f"Unknown agent id: {agent_id}")
        return self._by_id[agent_id]

    def ids(self) -> list[str]:
        return list(self._by_id.keys())

    def specs(self) -> list[AgentSpec]:
        return [ra.spec for ra in self._by_id.values()]


def build_registry(llm: BaseChatModel, data_dir: str) -> AgentRegistry:
    state_holder: dict[str, Any] = {}
    toolsets = make_toolsets(data_dir, state_holder)
    return AgentRegistry(all_specs(), llm, toolsets)


def list_agent_metadata() -> list[dict[str, Any]]:
    """Public metadata for the /api/agents endpoint (no prompts or tools leaked)."""
    return [
        {"id": s.id, "name": s.name, "description": s.description,
         "tool_groups": list(s.tool_groups), "routing_hints": list(s.routing_hints)}
        for s in all_specs()
    ]
