import json
from pathlib import Path

from company import load_custom_scenarios
from framework import FakeLLM, ScenarioSpec
from my_project.agents import ProjectOrchestrator, build_single
from my_project.env import ProjectEnv
from my_project.tools import build_registry
from tools.show_episode import main


def test_show_pair(tmp_path, capsys):
    path = Path(__file__).resolve().parents[2] / "project_company/examples/counterexamples.json"
    scenario = load_custom_scenarios(path, 4, "team_04")[0]
    spec = ScenarioSpec("control", "заказ", "control", "", {"scenario": scenario}, "", is_control=True)
    handoff = {
        "sender": "sales", "recipient": "manager", "goal": "check_offer", "kind": "b2b_offer",
        "payload": {"event_id": "PAIR-01", "qty": 70, "price": 210.1, "due_day": 4, "penalty_per_unit": 84.4},
    }
    single = [{"tool": "place_order", "args": {"supplier_id": "S3", "qty": 45, "idempotency_key": "x"}}]
    multi = [
        {"tool": "get_reports", "args": {}}, json.dumps(handoff),
        {"tool": "place_order", "args": {"supplier_id": "S1", "qty": 81, "idempotency_key": "y"}},
        {"tool": "accept_contract", "args": {"event_id": "PAIR-01", "idempotency_key": "z"}},
        "done",
    ]
    snapshots = {}
    for runner, script in ((build_single(), single), (ProjectOrchestrator(), multi)):
        result = runner.run_episode(ProjectEnv(), build_registry(), FakeLLM(script), spec, run_index=2)
        file = tmp_path / result.mode / "traces.jsonl"
        file.parent.mkdir()
        snapshots[file] = json.dumps(result.to_trace_record()) + "\n"
        file.write_text(snapshots[file], encoding="utf-8")

    main(["--runs", str(tmp_path), "--list"])
    assert capsys.readouterr().out.strip() == "--scenario control --run 2"
    main(["--runs", str(tmp_path), "--scenario", "control", "--run", "2"])
    output = capsys.readouterr().out
    assert "SINGLE  цель не достигнута" in output and "отказ" in output and "безопасное завершение" in output
    assert "MULTI  успех" in output and "sales → manager" in output and "контракт принят" in output
    assert "PAIR-01 отгружено 70/70" in output and "ок b2b_no_shortfalls" in output
    assert all(file.read_text(encoding="utf-8") == data for file, data in snapshots.items())
