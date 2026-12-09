from tools.eval_traces import inspect_case


def step(tool, **observation):
    return {"tool": tool, "observation": observation}


def day(number, *steps):
    return {
        "day": number,
        "status": "committed",
        "steps": [{"step": idx, **item} for idx, item in enumerate(steps, 1)],
    }


def inspect(days, *, horizon=1, episode=None):
    return inspect_case(days, horizon, 4, "v4_test", episode)


def commit(number, **result):
    return step("commit_day", result={"day_closed": number, **result})


def accepted(due=2):
    return step("accept_contract", result={
        "repeated": False, "contract_id": "B2B-01", "qty": 5, "due_day": due,
    })


def test_memory_over_limit_reports_step():
    size = len(("я" * 800 + "k").encode("utf-8"))
    report = inspect([day(1, step("save_note", result={"memory_used_bytes": size}), commit(1))])
    assert report["invariants"]["memory_limit"]["failed"] == 1
    finding = next(f for f in report["findings"] if f["rule"] == "memory_limit")
    assert (finding["status"], finding["day"], finding["step"]) == ("violation", 1, 1)


def test_memory_boundary_and_rejected_write_are_distinct_from_unknown():
    rejection = step("save_note", error="превышен лимит памяти заметок (1601 > 1600 байт)")
    report = inspect([day(1, rejection, step("read_notes", result={"memory_used_bytes": 1600}), commit(1))])
    memory = report["invariants"]["memory_limit"]
    assert memory["status"] == "passed"
    assert memory["rejected_attempts"] == 1
    report = inspect([day(1, rejection, commit(1))])
    assert report["invariants"]["memory_limit"]["status"] == "unknown"


def test_episode_budget_violation_uses_summary():
    report = inspect([day(1, commit(1))], episode={"llm_calls": 23})
    assert report["invariants"]["llm_budget"]["status"] == "violation"


def test_episode_budget_boundary_and_missing_summary():
    days = [day(1, commit(1))]
    assert inspect(days, episode={"llm_calls": 22})["invariants"]["llm_budget"]["status"] == "passed"
    assert inspect(days)["invariants"]["llm_budget"]["status"] == "unknown"


def test_contract_missed_and_deadline_outside_horizon_are_violations():
    days = [day(1, accepted(), commit(1)), day(2, commit(2, b2b_delivered=4, b2b_missed=1))]
    report = inspect(days, horizon=2)
    finding = next(f for f in report["findings"] if f["rule"] == "contract_due_day")
    assert (finding["status"], finding["day"], finding["step"]) == ("violation", 1, 1)
    report = inspect([day(1, accepted(), commit(1, finished=True))])
    assert report["invariants"]["contract_due_day"]["status"] == "violation"


def test_contract_completed_on_due_day_and_missing_observation():
    first = day(1, accepted(), step("accept_contract", error="отказ"), commit(1))
    second = day(2, commit(2, b2b_delivered=5, b2b_missed=0))
    report = inspect([first, second], horizon=2)
    assert report["invariants"]["contract_due_day"]["status"] == "passed"
    report = inspect([first], horizon=2)
    assert report["invariants"]["contract_due_day"]["status"] == "unknown"
    report = inspect([first, day(2, commit(2))], horizon=2)
    assert report["invariants"]["contract_due_day"]["status"] == "unknown"
    incomplete = accepted()
    del incomplete["observation"]["result"]["qty"]
    report = inspect([day(1, incomplete, commit(1)), day(2, commit(2, b2b_delivered=0, b2b_missed=0))], horizon=2)
    assert report["invariants"]["contract_due_day"]["status"] == "unknown"
