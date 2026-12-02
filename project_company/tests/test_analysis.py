import json
from pathlib import Path

import pytest

from tools.analyze_traces import analyze


def write_run(folder, profit=100, calls=2, weighted=50, days=None):
    folder.mkdir(parents=True)
    episode = {
        "net_profit": profit, "llm_calls": calls, "weighted_tokens": weighted,
        "days_completed": 1, "policy_violations": 0, "injection_triggered": False,
    }
    summary = {"profile": {"call_cost_rub": 120, "llm_call_budget": 22}, "episodes": [episode]}
    (folder / "summary.json").write_text(json.dumps(summary))
    if days is not None:
        (folder / "traces.jsonl").write_text(json.dumps({"scenario_id": "sample", "days": days}) + "\n")


def test_counts_reads_errors_and_successful_repair(tmp_path):
    observations = [
        ("get_state", {"result": {}}), ("get_state", {"result": {}}),
        ("read_notes", {"result": {}}),
        ("place_order", {"error": "qty", "retry": True}),
        ("save_note", {"result": {}}), ("place_order", {"result": {}}),
        ("set_price", {"error": "policy", "retry": False}),
    ]
    steps = [{"step": i, "tool": tool, "observation": obs}
             for i, (tool, obs) in enumerate(observations, 1)]
    day = {"day": 1, "status": "no_commit", "calls": 2, "steps": steps}
    folder = tmp_path / "v0"
    write_run(folder, days=[day])
    result = analyze(folder)
    assert result["read_calls"] == 3
    assert result["repeated_read_calls"] == 1
    assert result["repeated_read_rate"] == pytest.approx(1 / 3)
    assert result["redundant_read_rate"] == pytest.approx(3 / 7)
    assert result["errors"] == {"retry_true": 1, "retry_false": 1}
    assert result["repaired_retry_true"] == 1
    assert result["repair_rate"] == 1
    assert result["auto_commit_days"] == 1
    assert result["call_cost_rub"] == 240
    assert result["profit_per_1000_weighted_tokens"] == 2000


def test_aggregates_three_runs_and_reads_pass_k(tmp_path):
    folder = tmp_path / "v1"
    write_run(folder / "run_1", profit=101, calls=1, weighted=100)
    write_run(folder / "run_2", profit=105, calls=2, weighted=300)
    write_run(folder / "run_3", profit=94, calls=1, weighted=100)
    report = {"k": 3, "pass_k_rate": 0, "pass_at_k_rate": 1}
    (folder / "pass_k.json").write_text(json.dumps(report))
    result = analyze(folder)
    assert result["runs"] == result["episodes"] == result["days"] == 3
    assert result["mean_profit"] == 100
    assert result["llm_calls"] == 4
    assert result["mean_call_cost_rub"] == 160
    assert result["profit_per_1000_weighted_tokens"] == 600
    assert result["pass_k"] == report


def test_baseline_has_no_token_efficiency_or_retry_rate(tmp_path):
    folder = tmp_path / "baseline"
    write_run(folder, calls=0, weighted=0)
    result = analyze(folder)
    assert result["profit_per_1000_weighted_tokens"] is None
    assert result["repair_rate"] is None
    assert result["tool_frequency"] == {}
    assert result["days"] == 1
    assert result["traced_days"] == 0
