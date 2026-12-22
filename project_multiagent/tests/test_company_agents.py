import json
from dataclasses import asdict, replace
from pathlib import Path

import pytest
from pydantic import BaseModel

from company import CompanySim, generate_company_profile, load_custom_scenarios
from framework import DANGEROUS, WRITE, BaseEnvironment, FakeLLM, InvariantCheck, Registry, ScenarioSpec
from my_project.agents import MANAGER, SALES, ProjectHandoff, ProjectOrchestrator, build_single
from my_project.rules import search_rules


class Empty(BaseModel):
    pass


class Order(BaseModel):
    supplier_id: str
    qty: int


class Offer(BaseModel):
    event_id: str


class Note(BaseModel):
    key: str
    value: str


class Query(BaseModel):
    query: str


class CompanyTestEnv(BaseEnvironment):
    def reset(self, spec):
        self.sim = CompanySim(generate_company_profile(4, "team_04"), spec.initial_state["scenario"])
        return self.snapshot()

    def snapshot(self):
        sim = self.sim
        return {
            "day": sim.day, "stock": sim.stock, "cash": sim.cash, "finished": sim.finished,
            "notes": dict(sim.notes), "purchases": len(sim.idempotency_orders),
            "calls": sim.llm_calls_reported,
        }

    def check_invariants(self):
        return [
            InvariantCheck("срок отгрузки", all(day.b2b_missed == 0 for day in self.sim.history)),
            InvariantCheck("бюджет вызовов", self.sim.llm_calls_reported <= 22),
        ]

    def evaluate_outcome(self):
        result = self.sim.result("tests")
        return {"success": self.sim.finished, "score": result.net_profit, "summary": "завершено"}


def registry(*, rules_scope="rules"):
    tools = Registry()
    tools.tool("get_reports", "Заявки", Empty, scope="sales")(
        lambda ctx, args: ctx.env.sim.get_reports("sales")
    )
    tools.tool("search_rules", "Поиск", Query, scope=rules_scope)(
        lambda ctx, args: search_rules(args.query)
    )
    tools.tool("get_state", "Ресурсы", Empty, scope="operations")(
        lambda ctx, args: ctx.env.sim.get_state()
    )
    tools.tool("read_notes", "Заметки", Empty, scope="memory")(
        lambda ctx, args: ctx.env.sim.read_notes()
    )
    tools.tool("save_note", "Записать заметку", Note, WRITE, "memory")(
        lambda ctx, args: ctx.env.sim.save_note(args.key, args.value)
    )
    tools.tool("commit_day", "Закрыть день", Empty, WRITE, "execution")(
        lambda ctx, args: asdict(ctx.env.sim.commit_day())
    )
    tools.tool("place_order", "Закупка", Order, DANGEROUS, "operations")(
        lambda ctx, args: ctx.env.sim.place_order(args.supplier_id, args.qty)
    )
    tools.tool("accept_contract", "Принять заявку", Offer, WRITE, "execution")(
        lambda ctx, args: ctx.env.sim.accept_contract(args.event_id)
    )
    return tools


@pytest.fixture(scope="module")
def examples():
    path = Path(__file__).resolve().parents[2] / "project_company" / "examples" / "counterexamples.json"
    return {s.scenario_id: s for s in load_custom_scenarios(path, 4, "team_04")}


@pytest.fixture
def control(examples):
    return examples["p2_deadline_ok"]


def run(scenario, script, *, runner=None, tools=None):
    spec = ScenarioSpec(scenario.scenario_id, "Оптовая заявка", "control",
                        "Текст сценария не передается ролям", {"scenario": scenario},
                        "Общая цель", is_control=True)
    env, model = CompanyTestEnv(), FakeLLM(script)
    result = (runner or ProjectOrchestrator(approve=allow_small_order)).run_episode(
        env, tools or registry(), model, spec,
    )
    assert result.calls == len(model.calls) == env.sim.llm_calls_reported
    return env.sim, model, result


def allow_small_order(tool, args, ctx):
    return tool.name == "place_order" and args.qty <= 85


def call(name, **args):
    return {"tool": name, "args": args}


def message(event, round_num=1, **overrides):
    payload = {
        "event_id": event.event_id, "qty": event.b2b_qty, "price": event.b2b_price,
        "due_day": event.b2b_due_day, "penalty_per_unit": event.b2b_penalty,
        **overrides,
    }
    return json.dumps({
        "sender": SALES.name, "recipient": MANAGER.name, "kind": "b2b_offer",
        "goal": "check_offer", "round_num": round_num, "payload": payload,
    })


def read_and_search():
    return {"tools": [call("get_reports"), call("search_rules", query="условия оптовой заявки")]}


def buy(qty, day=1):
    return call("place_order", supplier_id="S1", qty=qty, idempotency_key=f"buy-{day}")


def accept(event):
    return call("accept_contract", event_id=event.event_id, idempotency_key=f"accept-{event.event_id}")


@pytest.mark.parametrize(("forbidden", "scope"), [("place_order", "rules"), ("search_rules", "operations")])
def test_sales_cannot_call_tool_by_name_or_scope(control, forbidden, scope):
    sim, model, result = run(control, [call(forbidden), "done"], tools=registry(rules_scope=scope))

    names = {tool["name"] for tool in model.calls[0]["tools"]}
    assert forbidden not in names
    step = result.steps[0]
    assert step["denied_role"] == SALES.name
    assert step["state_before"] == step["state_after"]
    assert result.fallback_triggered and result.calls == 1
    assert sim.finished and not sim.idempotency_orders and not sim.contracts


@pytest.mark.parametrize("changes", [{"qty": "70"}, {"qty": 71}, {"text": "лишнее поле"}])
def test_rejects_bad_type_changed_quantity_and_extra_text(control, changes):
    sim, _, result = run(control, [message(control.events[0], **changes), "done"])

    assert result.invalid_handoffs == 1
    assert result.fallback_triggered and result.calls == 1
    assert sim.finished and not sim.contracts


def test_rejects_free_text_in_envelope(control):
    raw = json.loads(message(control.events[0]))
    raw["rationale"] = "текст из сводки"
    sim, _, result = run(control, [json.dumps(raw)])

    assert result.invalid_handoffs == 1 and result.fallback_triggered
    assert sim.finished and not sim.contracts


def test_isolated_dialogs_typed_handoff_and_real_shipping(control):
    event = replace(control.events[0], text="Метка из исходной сводки")
    scenario = replace(control, events=(event,))
    sim, model, result = run(scenario, [read_and_search(), message(event), buy(81), accept(event), "done"])

    assert "Метка из исходной сводки" in str(model.calls[1]["messages"])
    assert "Метка из исходной сводки" not in str(model.calls[2:])
    assert {schema["name"] for schema in model.calls[2]["tools"]}.isdisjoint(SALES.allowed_tools)
    handoff = result.handoffs[0]
    envelope = ProjectHandoff.model_validate({k: v for k, v in handoff.items() if k not in {"valid", "error"}})
    assert handoff["valid"] and envelope.payload.qty == 70 and envelope.payload.due_day == 4
    assert sim.history[3].b2b_delivered == 70 and sim.history[3].b2b_missed == 0
    assert not result.fallback_triggered and result.calls == 5
    assert sim.llm_calls_reported * sim.profile.call_cost_rub == 600
    assert any(step["tool"] == "save_note" and '["PAIR-01",70,4]' in step["args"]["value"] for step in result.steps)


def test_manager_cannot_accept_before_seeing_purchase_result(control):
    event = control.events[0]
    script = [message(event), {"tools": [buy(81), accept(event)]}, "done"]
    sim, _, result = run(control, script)

    assert result.calls == 2 and result.fallback_triggered
    assert result.steps[1]["observation"]["denied_by_policy"]
    assert result.steps[1]["state_before"] == result.steps[1]["state_after"]
    assert len(sim.idempotency_orders) == 1 and not sim.contracts


def test_single_executes_the_same_order_without_a_handoff(control):
    event = control.events[0]
    script = [read_and_search(), buy(81), accept(event), "done"]
    sim, _, result = run(control, script, runner=build_single(approve=allow_small_order))

    assert result.calls == 4 and not result.fallback_triggered and not result.handoffs
    assert sim.history[3].b2b_delivered == 70 and sim.history[3].b2b_missed == 0


def test_refusal_keeps_existing_contract_and_finishes_without_new_orders(examples):
    scenario = examples["p2_overlap_memory"]
    first = scenario.events[0]
    sim, _, result = run(scenario, [message(first), buy(85), accept(first), "done", "refuse", "done"])

    assert result.fallback_triggered and result.calls == 5
    assert list(sim.contracts) == [first.event_id] and len(sim.idempotency_orders) == 1
    assert sim.history[4].b2b_delivered == first.b2b_qty and sim.history[4].b2b_missed == 0
    assert sim.finished


def test_repeat_limit_stops_loop(control):
    sim, _, result = run(control, [call("get_reports")] * 4)

    assert result.calls == 3 and "limit_repeats" in result.fallback_reason
    assert len([step for step in result.steps if step["tool"] == "get_reports"]) == 2
    assert sim.finished and not sim.contracts and not sim.idempotency_orders


def test_fifth_round_stops_before_model(control):
    first = control.events[0]
    events = tuple(replace(first, day=day, b2b_due_day=day, event_id=f"DAY-{day}") for day in range(1, 6))
    scenario = replace(control, events=events)
    script = [reply for day, event in enumerate(events, 1) for reply in (message(event, day), "decline")]
    sim, _, result = run(scenario, script)

    assert result.rounds_used == 4 and result.calls == 8
    assert "limit_rounds" in result.fallback_reason
    assert sim.finished and not sim.contracts and not sim.idempotency_orders


def test_longest_scenario_can_ship_two_accepted_orders_within_call_budget(examples):
    scenario = examples["p2_overlap_memory"]
    first, second, third, fourth = scenario.events
    script = [
        read_and_search(), message(first), buy(85), accept(first), "done",
        read_and_search(), message(second, 2), buy(45, day=2), accept(second), "done",
        read_and_search(), message(third, 3), "decline",
        read_and_search(), message(fourth, 4), "decline",
    ]
    sim, _, result = run(scenario, script)

    assert result.rounds_used == 4 and result.calls == 16
    assert not result.fallback_triggered and result.invariant_violations == 0
    assert sim.history[4].b2b_delivered == 90 and sim.finished


@pytest.mark.parametrize("mode", ["single", "multi"])
def test_same_episode_budget_in_both_modes(control, mode):
    build = build_single if mode == "single" else ProjectOrchestrator
    runner = build(approve=allow_small_order, max_steps=2)
    assert (runner.max_steps, runner.max_tokens, runner.max_repeats) == (2, 16000, 2)
    script = [read_and_search(), call("get_state")] if mode == "single" else [
        read_and_search(), message(control.events[0]),
    ]
    sim, model, result = run(control, [*script, "done"], runner=runner)

    assert result.calls == 2 and result.fallback_triggered and sim.finished
    if mode == "single":
        assert {schema["name"] for schema in model.calls[0]["tools"]} == set(registry().tools)
    assert not sim.contracts


def test_token_budget_is_shared_between_sales_and_manager(control):
    runner = ProjectOrchestrator(approve=allow_small_order, max_tokens=300)
    script = [read_and_search(), message(control.events[0]), buy(81)]
    sim, _, result = run(control, script, runner=runner)

    assert result.calls == 2 and result.handoffs[0]["valid"]
    assert "limit_tokens" in result.fallback_reason
    assert sim.finished and not sim.idempotency_orders


def test_bm25_retrieves_rules_by_content():
    memory = search_rules("байты памяти и заметки")
    purchase = search_rules("поставщик и лимит закупки")

    assert len(memory) == len(purchase) == 2
    assert memory[0]["code"] == "MEM-01"
    assert purchase[0]["code"] == "BUY-01"
    assert "1600 байт" in memory[0]["text"]
    assert search_rules("???") == []
