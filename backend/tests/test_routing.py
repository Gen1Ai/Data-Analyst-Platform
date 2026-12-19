from app.orchestration.routing import PlanError, validate_plan


def test_valid_plan():
    plan = validate_plan([
        {"agent": "data_analyst", "task": "profile", "depends_on": []},
        {"agent": "data_visualization", "task": "chart", "depends_on": [0]},
        {"agent": "quality_assurance", "task": "verify", "depends_on": [0, 1]},
    ], max_steps=8)
    assert plan[1]["depends_on"] == [0]


def test_cycle_rejected():
    # forward-only rule: dep on later step is invalid
    try:
        validate_plan([
            {"agent": "data_analyst", "task": "a", "depends_on": [1]},
            {"agent": "data_visualization", "task": "b", "depends_on": []},
        ], 8)
        assert False, "should have raised"
    except PlanError:
        pass


def test_unknown_agent_falls_back():
    plan = validate_plan([{"agent": "nonexistent", "task": "x", "depends_on": []}], 8)
    assert plan[0]["agent"] == "data_analyst"


def test_cap():
    plan = validate_plan([{"agent": "data_analyst", "task": str(i), "depends_on": []}
                          for i in range(20)], max_steps=5)
    assert len(plan) == 5
