"""Plan validation: dependency bounds + acyclicity."""
from typing import Any

from app.agents.specialists.definitions import SPEC_BY_ID


class PlanError(ValueError):
    pass


def validate_plan(plan: list[dict[str, Any]], max_steps: int) -> list[dict[str, Any]]:
    """Normalize and validate a manager-produced execution plan.

    Rules: forward-only dependencies, every agent id must exist, step cap,
    at least one step. Returns the normalized plan (with defaults filled in).
    """
    if not plan:
        raise PlanError("Empty execution plan")
    if len(plan) > max_steps:
        plan = plan[:max_steps]

    n = len(plan)
    for i, step in enumerate(plan):
        agent_id = step.get("agent")
        if agent_id not in SPEC_BY_ID:
            step["agent"] = "data_analyst"
            step["task"] = (step.get("task", "") +
                           f" [note: requested unknown agent {agent_id!r}; routed to default]").strip()
        step["task"] = (step.get("task") or "").strip()
        deps = step.get("depends_on") or []
        if not isinstance(deps, list):
            raise PlanError(f"step {i}: depends_on must be a list, got {type(deps).__name__}")
        for d in deps:
            if not isinstance(d, int) or isinstance(d, bool):
                raise PlanError(f"step {i}: non-integer dependency {d!r}")
            if d < 0 or d >= i:
                raise PlanError(f"step {i}: dependency {d} must be an earlier step index")
        step["depends_on"] = sorted({d for d in deps})

    # acyclicity: forward-only deps guarantee it, but verify via fixed-point
    done: set[int] = set()
    changed = True
    while changed:
        changed = False
        for i in range(n):
            if i not in done and set(plan[i]["depends_on"]) <= done:
                done.add(i)
                changed = True
    if len(done) != n:
        raise PlanError("Cycle detected in plan dependencies")
    return plan
