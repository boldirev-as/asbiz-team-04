from dataclasses import replace

import pytest

from company.scenarios import DayEvent, generate_company_profile, generate_scenarios
from company.sim import CompanySim
from company.tools import ToolContext, build_registry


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
