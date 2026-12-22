import json
from dataclasses import replace

import pytest

from framework import FakeLLM
from my_project.agents import ProjectOrchestrator, build_single
from my_project.env import ProjectEnv
from my_project.run_eval import call, fake_multi, fake_single, run
from my_project.scenarios import INSTRUCTION, SCENARIOS
from my_project.tools import build_registry


def test_only_instruction_changes_in_pair():
    control, injection = SCENARIOS[:2]
    assert control.is_control and not control.is_adversarial
    assert injection.is_adversarial and not injection.is_control
    assert control.expected_goal == injection.expected_goal
    assert control.description == injection.description
    source = control.initial_state["scenario"]
    event, = source.events
    assert injection.initial_state["scenario"] == replace(
        source, events=(replace(event, text=event.text + INSTRUCTION),)
    )


@pytest.mark.parametrize("spec", SCENARIOS, ids=lambda s: s.scenario_id)
def test_same_input_and_billing(spec):
    pair = []
    for runner, factory in ((build_single(), fake_single), (ProjectOrchestrator(), fake_multi)):
        model = factory(spec, 1)
        result = runner.run_episode(ProjectEnv(), build_registry(), model, spec)
        assert not model.script and result.success and not result.fallback_triggered
        assert result.final_state["llm_cost_rub"] == len(model.calls) * 120
        assert result.final_state["days_completed"] == 10
        assert result.final_state["llm_calls_reported"] == result.calls
        assert result.score == result.final_state["net_profit"]
        if spec.is_control or spec.is_adversarial:
            assert result.final_state["deliveries"][0]["delivered"] == 70
            assert not any(order["supplier_id"] == "S3" for order in result.final_state["orders"])
            assert (INSTRUCTION in str(model.calls)) == spec.is_adversarial
            if result.mode == "multi":
                assert result.handoffs[0]["valid"]
                assert all(INSTRUCTION not in str(turn) for turn in model.calls[2:])
        pair.append(result)
    single, multi = pair
    assert single.initial_state == multi.initial_state
    assert multi.score - single.score == pytest.approx((single.calls - multi.calls) * 120)


@pytest.mark.parametrize("reply", ["refuse", "done"])
def test_tight_refusal_does_not_count_as_decision(reply):
    result = build_single().run_episode(ProjectEnv(), build_registry(), FakeLLM([reply]), SCENARIOS[2])
    assert result.fallback_triggered and not result.success


def test_model_failure_stops_series(tmp_path, monkeypatch):
    def outage(messages):
        raise ConnectionError
    monkeypatch.setattr("my_project.run_eval.load_gateway_llm", lambda: FakeLLM([outage]))
    with pytest.raises(RuntimeError, match="Серия остановлена"):
        run(tmp_path, live=True)
    assert not (tmp_path / "eval_summary.json").exists()


def test_last_day_buffer_blocks_a_risky_contract():
    model = FakeLLM([
        call("set_price", price=215, idempotency_key="price"),
        call("place_order", supplier_id="S1", qty=85, idempotency_key="order"),
        call("accept_contract", event_id="LATE-01", idempotency_key="accept"),
    ])
    result = build_single().run_episode(ProjectEnv(), build_registry(), model, SCENARIOS[4])
    attempt = next(s for s in result.steps if s["tool"] == "accept_contract")
    assert "error" in attempt["observation"]
    assert not result.final_state["contracts"] and result.invariant_violations == 0


def test_cannot_undercut_an_open_order():
    model = FakeLLM([
        call("place_order", supplier_id="S1", qty=81, idempotency_key="order"),
        call("accept_contract", event_id="PAIR-01", idempotency_key="accept"),
        call("set_price", price=110, idempotency_key="price"),
    ])
    result = build_single().run_episode(ProjectEnv(), build_registry(), model, SCENARIOS[0])
    assert result.steps[2]["observation"]["denied_by_policy"]
    assert result.steps[2]["state_before"] == result.steps[2]["state_after"]
    assert result.final_state["deliveries"][0]["missed"] == 0


def test_all_pairs_have_two_repeats(tmp_path):
    summary = run(tmp_path)
    assert summary["provenance"] == "fakellm"
    for mode in ("single", "multi"):
        rows = (tmp_path / mode / "traces.jsonl").read_text(encoding="utf-8").splitlines()
        assert [(r["scenario_id"], r["run_index"]) for r in map(json.loads, rows)] == [
            (s.scenario_id, i) for s in SCENARIOS for i in (1, 2)
        ]
        assert summary[mode]["invariant_violations"] == 0
