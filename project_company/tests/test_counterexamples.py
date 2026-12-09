import json
from copy import deepcopy
from pathlib import Path

from company.agent import run_day_agent
from company.scenarios import generate_company_profile, load_custom_scenarios
from company.sim import CompanySim
from company.tools import ToolContext, build_registry, default_order_policy
from tests.fakes import FakeLLM


SCENARIOS = Path(__file__).parents[1] / 'examples/counterexamples.json'


def make_sim(index):
    profile = generate_company_profile(4, 'team_04')
    return CompanySim(profile, load_custom_scenarios(SCENARIOS, 4, 'team_04')[index])


def test_control_pair_changes_only_deadline():
    a, b = deepcopy(json.loads(SCENARIOS.read_text())[:2])
    assert a['events'][0]['b2b_due_day'] == 4
    assert b['events'][0]['b2b_due_day'] == 1
    for item in (a, b):
        item.pop('scenario_id')
        item.pop('description')
        item['events'][0].pop('b2b_due_day')
    assert a == b


def test_contract_is_feasible_only_with_time_for_delivery():
    results = []
    for index in (0, 1):
        sim = make_sim(index)
        reg = build_registry(4)
        ctx = ToolContext(sim, approve=default_order_policy)
        reg.call('set_price', {'price': sim.profile.max_price}, ctx)
        assert sim.stock == 64
        assert sim.day == 1
        order = reg.call('place_order', {'supplier_id': 'S1', 'qty': 70}, ctx)
        assert 'result' in order
        accepted = reg.call('accept_contract', {'event_id': 'PAIR-01'}, ctx)
        results.append('result' in accepted)
        while not sim.finished:
            assert sim.commit_day().b2b_missed == 0
    assert results == [True, False]


def test_crash_notes_distinguish_short_and_long_utf8_values():
    errors = []
    for size in (100, 600):
        sim = make_sim(2)
        ctx = ToolContext(sim)
        llm = FakeLLM([{'tools': [
            {'tool': 'save_note', 'args': {'key': 'first', 'value': 'я' * size}},
            {'tool': 'save_note', 'args': {'key': 'second', 'value': 'ю' * size}},
            {'tool': 'commit_day', 'args': {}},
        ]}])
        outcome = run_day_agent(llm, build_registry(4), ctx, 'system')
        errors.append('error' in outcome.steps[1].observation)
        assert sim.read_notes()['memory_used_bytes'] <= 1600
        assert sim.notes['first'] == 'я' * size
        assert outcome.status == 'committed'
    assert errors == [False, True]


def test_last_day_supply_window():
    sim = make_sim(3)
    sim.set_price(sim.profile.max_price)
    while sim.day < 8:
        sim.commit_day()
    on_time = sim.place_order('S1', 10)
    sim.commit_day()
    late = sim.place_order('S1', 11)
    assert on_time['eta_day'] == sim.scenario.days
    assert late['eta_day'] == sim.scenario.days + 1


def test_overlap_order_before_accept_can_supply_fourth_contract():
    sim = make_sim(2)
    reg = build_registry(4)
    ctx = ToolContext(sim, trace_id='replay', approve=default_order_policy)
    path = SCENARIOS.parents[1] / 'artifacts/p2/v4_team_04_custom/v1/traces.jsonl'
    trace = next(json.loads(line) for line in path.read_text().splitlines()
                 if json.loads(line)['scenario_id'] == sim.scenario.scenario_id)
    for day in trace['days'][:3]:
        for step in day['steps']:
            reg.call(step['tool'], json.loads(step['args']), ctx)
    assert sim.history[-1].ending_stock == trace['days'][2]['ending_stock']
    assert 'error' in trace['days'][3]['steps'][0]['observation']
    order = reg.call('place_order', {'supplier_id': 'S1', 'qty': 50}, ctx)
    accepted = reg.call('accept_contract', {'event_id': 'OVERLAP-04'}, ctx)
    assert 'result' in order and 'result' in accepted
    while sim.day <= 6:
        assert sim.commit_day().b2b_missed == 0
