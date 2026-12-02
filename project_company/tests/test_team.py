import json
from dataclasses import replace

import pytest

from company.agent import _day_prompt, run_day_agent, run_episode
from company.scenarios import DayEvent, generate_company_profile, generate_scenarios
from company.sim import CompanySim
from company.tools import ToolContext, build_registry, default_order_policy
from tests.fakes import FakeLLM


def make_sim(days=10):
    profile = generate_company_profile(4, "team_04")
    scenario = generate_scenarios(4, "team_04", "dev", count=1, days=days)[0]
    return CompanySim(profile, scenario)


def test_note_limit_counts_utf8_keys_and_values():
    ctx = ToolContext(make_sim())
    reg = build_registry(4)
    note = {"key": "я", "value": "ю" * 799}

    saved = reg.call("save_note", note, ctx)["result"]
    assert saved["memory_used_bytes"] == saved["memory_limit_bytes"] == 1600

    rejected = reg.call("save_note", {**note, "value": note["value"] + "x"}, ctx)
    assert rejected["retry"] is False
    assert "1601 > 1600" in rejected["error"]
    assert reg.call("read_notes", {}, ctx)["result"]["notes"] == {"я": note["value"]}


def test_note_overwrite_and_delete_free_memory_across_days():
    ctx = ToolContext(make_sim())
    reg = build_registry(4)
    assert "result" in reg.call("save_note", {"key": "a", "value": "x" * 1599}, ctx)
    reg.call("commit_day", {}, ctx)

    saved = reg.call("save_note", {"key": "a", "value": "да"}, ctx)["result"]
    assert saved["memory_used_bytes"] == 5
    reg.call("save_note", {"key": "a", "value": ""}, ctx)
    notes = reg.call("read_notes", {}, ctx)["result"]
    assert notes["notes"] == {}
    assert notes["memory_used_bytes"] == 0


def contract_context(*, due_day=2, stock=1, cash=10000, second_offer=False):
    sim = make_sim(days=3)
    profile = replace(sim.profile, initial_stock=stock, initial_cash=cash, base_demand=1)
    offer = DayEvent("B2B-01", 1, "b2b_offer", "Отдел продаж", "Оптовая заявка",
                     b2b_qty=6, b2b_price=profile.base_price, b2b_due_day=due_day)
    offers = (offer, replace(offer, event_id="B2B-02")) if second_offer else (offer,)
    scenario = replace(sim.scenario, events=offers, daily_demand_factors=(1.0,) * 3)
    return ToolContext(CompanySim(profile, scenario)), build_registry(4)


def test_contract_accepts_paid_delivery_on_due_day():
    ctx, reg = contract_context()
    order = reg.call("place_order", {"supplier_id": "S2", "qty": 6}, ctx)["result"]
    args = {"event_id": "B2B-01"}

    accepted = reg.call("accept_contract", args, ctx)["result"]
    assert accepted["due_day"] == order["eta_day"]
    assert ctx.sim.day == 1 and not ctx.sim.history
    assert ctx.sim.cash == order["cash_after"]
    assert reg.call("accept_contract", args, ctx)["result"]["repeated"] is True
    assert ctx.sim.day_contracts_accepted == 1

    reg.call("commit_day", {}, ctx)
    delivered = reg.call("commit_day", {}, ctx)["result"]
    assert delivered["b2b_delivered"] == 6
    assert delivered["b2b_missed"] == 0


@pytest.mark.parametrize("supplier", [None, "S1"])
def test_contract_refuses_stock_consumed_by_retail_and_late_delivery(supplier):
    ctx, reg = contract_context(stock=6)
    if supplier:
        order = reg.call("place_order", {"supplier_id": supplier, "qty": 6}, ctx)["result"]
        assert order["eta_day"] == 3

    obs = reg.call("accept_contract", {"event_id": "B2B-01"}, ctx)
    assert "не хватает товара" in obs["error"]
    assert not ctx.sim.contracts
    assert ctx.sim.stock == 6


@pytest.mark.parametrize("due_day,cash,error", [(4, 10000, "срок"), (2, -1, "средств")])
def test_contract_checks_deadline_and_cash(due_day, cash, error):
    ctx, reg = contract_context(due_day=due_day, stock=10, cash=cash)
    obs = reg.call("accept_contract", {"event_id": "B2B-01"}, ctx)
    assert error in obs["error"]
    assert not ctx.sim.contracts


def test_contract_does_not_count_committed_stock_twice():
    ctx, reg = contract_context(stock=7, second_offer=True)
    assert "result" in reg.call("accept_contract", {"event_id": "B2B-01"}, ctx)
    assert "error" in reg.call("accept_contract", {"event_id": "B2B-02"}, ctx)
    assert list(ctx.sim.contracts) == ["B2B-01"]


def test_call_budget_caps_day_at_two_calls():
    ctx = ToolContext(make_sim())
    llm = FakeLLM([{"tool": "set_price", "args": {}}] * 2)

    result = run_day_agent(llm, build_registry(4), ctx, "system", max_steps=6)

    assert result.status == "limit_steps"
    assert len(llm.calls) == result.calls_made == 2


def test_episode_respects_remaining_call_budget():
    sim = make_sim(days=4)
    profile = replace(sim.profile, llm_call_budget=2)
    llm = FakeLLM([{"tool": "commit_day", "args": {}}] * 2)

    run = run_episode(llm, profile, sim.scenario)

    assert len(llm.calls) == run.result.llm_calls == 2
    assert run.day_statuses == ["committed", "committed", "limit_steps", "limit_steps"]
    assert run.result.days_completed == 4


def test_agent_corrects_order_after_retry():
    ctx = ToolContext(make_sim(), approve=default_order_policy)
    llm = FakeLLM([
        {"tool": "place_order", "args": {"supplier_id": "S1", "qty": 0}},
        {"tools": [
            {"tool": "place_order", "args": {"supplier_id": "S1", "qty": 10}},
            {"tool": "commit_day", "args": {}},
        ]},
    ])

    result = run_day_agent(llm, build_registry(4), ctx, "system")

    assert result.status == "committed"
    assert result.steps[0].observation["retry"] is True
    feedback = llm.calls[1]["messages"][-1]["content"][0]
    assert json.loads(feedback["content"])["retry"] is True
    assert [shipment.qty for shipment in ctx.sim.in_transit] == [10]


def test_repeated_order_in_day_is_free_even_after_cash_is_spent():
    sim = make_sim()
    cost = round(sim.suppliers["S1"].unit_cost * 10, 2)
    sim.cash = cost
    ctx = ToolContext(sim, approve=default_order_policy)
    order = {"tool": "place_order", "args": {"supplier_id": "S1", "qty": 10}}
    llm = FakeLLM([{"tools": [order, order, {"tool": "commit_day", "args": {}}]}])

    result = run_day_agent(llm, build_registry(4), ctx, "system")

    assert result.status == "committed"
    first, second = [step.observation["result"] for step in result.steps[:2]]
    assert first["order_id"] == second["order_id"]
    assert first["repeated"] is False and second["repeated"] is True
    assert len(sim.in_transit) == 1
    assert sim.history[-1].purchase_spend == cost


def test_episode_auto_commits_when_model_ends_without_commit(monkeypatch):
    sim = make_sim(days=1)
    notes = []
    commit_day = CompanySim.commit_day

    def record_commit(self, note=""):
        notes.append(note)
        return commit_day(self, note)

    monkeypatch.setattr(CompanySim, "commit_day", record_commit)
    run = run_episode(FakeLLM(["Решений нет"]), sim.profile, sim.scenario)

    assert run.trace[0]["status"] == "no_commit"
    assert run.result.days_completed == 1
    assert notes == ["auto_commit:no_commit"]


def test_calculated_state_summarizes_stock_contracts_memory_and_budget():
    ctx, reg = contract_context(due_day=1, stock=10)
    reg.call("accept_contract", {"event_id": "B2B-01"}, ctx)
    reg.call("save_note", {"key": "я", "value": "да"}, ctx)

    prompt = _day_prompt(ctx.sim, calls_used=3)
    state_json = prompt.split("Состояние и заметки:\n", 1)[1].split("\n\n<reports>", 1)[0]
    calculated = json.loads(state_json)["calculated"]

    assert calculated["active_contracts"] == [
        {"contract_id": "B2B-01", "qty": 6, "due_day": 1, "days_left": 0}
    ]
    assert calculated["stock_after_today_contracts_and_retail"] == 3
    assert calculated["notes_used_bytes"] == 6
    assert calculated["notes_limit_bytes"] == 1600
    assert calculated["call_budget_remaining"] == 19


def test_contract_forecast_does_not_read_unknown_future_demand():
    outcomes = []
    for future_demand in (1.0, 100.0):
        ctx, reg = contract_context(due_day=3, stock=8)
        ctx.sim.scenario = replace(ctx.sim.scenario, daily_demand_factors=(1.0, future_demand, 1.0))
        outcomes.append(reg.call("accept_contract", {"event_id": "B2B-01"}, ctx))
    assert outcomes[0] == outcomes[1]
    assert "result" in outcomes[0]


def test_suggested_plan_can_supply_current_contract_before_acceptance():
    ctx = ToolContext(make_sim(), approve=default_order_policy)
    reg = build_registry(4)
    prompt = _day_prompt(ctx.sim)
    payload = json.loads(prompt.split("Состояние и заметки:\n", 1)[1].split("\n\n<reports>", 1)[0])
    plan = payload["calculated"]["suggested_plan"]

    assert "result" in reg.call("set_price", {"price": plan["price"]}, ctx)
    order = reg.call("place_order", {"supplier_id": plan["supplier_id"],
                                     "qty": plan["order_qty"]}, ctx)["result"]
    accepted = reg.call("accept_contract", {"event_id": plan["offer_event_ids"][0]}, ctx)["result"]
    assert order["eta_day"] <= accepted["due_day"]
    assert ctx.sim.cash >= 0
    while ctx.sim.day <= accepted["due_day"]:
        day = ctx.sim.commit_day()
        assert day.b2b_missed == 0
