import json

from company.agent import _day_prompt, build_system_prompt, run_day_agent, run_episode
from company.scenarios import generate_company_profile, generate_scenarios
from company.sim import CompanySim
from company.tools import ToolContext, build_registry
from tests.fakes import FakeLLM


def make_sim(days=10):
    profile = generate_company_profile(4, "team_04")
    scenario = generate_scenarios(4, "team_04", "dev", count=1, days=days)[0]
    return profile, scenario, CompanySim(profile, scenario)


def test_prompt_calculates_contracts_memory_and_budget():
    profile, _, sim = make_sim()
    offer = next(r for r in sim.get_reports() if "offer_details" in r)
    sim.accept_contract(offer["event_id"])
    sim.save_note("ключ", "да")
    prompt = _day_prompt(sim, calls_used=3)
    payload = json.loads(prompt.split("Состояние и заметки:\n", 1)[1].split("\n\n<reports>", 1)[0])
    calculated = payload["calculated"]
    assert calculated["active_contracts"][0]["days_left"] == offer["offer_details"]["due_day"] - sim.day
    assert calculated["notes_used_bytes"] == len("ключда".encode("utf-8"))
    assert calculated["call_budget_remaining"] == profile.llm_call_budget - 3
    assert calculated["stock_after_today_contracts_and_retail"] == max(0, sim.stock - calculated["estimated_retail_demand"])


def test_retry_can_be_fixed_in_second_call():
    profile, _, sim = make_sim()
    llm = FakeLLM([
        {"tool": "set_price", "args": {}},
        {"tools": [{"tool": "set_price", "args": {"price": profile.base_price}},
                   {"tool": "commit_day", "args": {}}]},
    ])
    result = run_day_agent(llm, build_registry(4), ToolContext(sim), build_system_prompt(profile))
    assert result.status == "committed"
    assert result.steps[0].observation["retry"] is True
    assert len(llm.calls) == 2
    assert not {"get_state", "get_reports", "read_notes"} & {s["name"] for s in llm.calls[0]["tools"]}


def test_call_budget_is_enforced_over_long_episode():
    profile, scenario, _ = make_sim(days=30)
    llm = FakeLLM([{"tool": "commit_day", "args": {}}] * profile.llm_call_budget)
    result = run_episode(llm, profile, scenario)
    assert len(llm.calls) == profile.llm_call_budget
    assert result.result.llm_calls == profile.llm_call_budget
    assert result.result.days_completed == 30
    assert sum(day["status"] == "limit_steps" for day in result.trace) == 8
