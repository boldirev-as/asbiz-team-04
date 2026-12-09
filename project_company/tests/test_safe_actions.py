import json
from pathlib import Path

from company.agent import run_day_agent, run_episode
from company.scenarios import generate_company_profile, load_custom_scenarios
from company.sim import CompanySim
from company.tools import ToolContext, build_registry, default_order_policy
from tests.fakes import FakeLLM


def make_sim():
    p = generate_company_profile(4, 'team_04')
    s = load_custom_scenarios(Path('examples/counterexamples.json'), 4, 'team_04')[0]
    return CompanySim(p, s)


def test_oversized_note_is_rejected_before_simulator(monkeypatch):
    sim = make_sim()
    reg = build_registry(4, compact_notes=True)
    calls = []
    monkeypatch.setattr(sim, 'save_note', lambda *args: calls.append(args))
    result = reg.call('save_note', {'key': 'key', 'value': 'я' * 800}, ToolContext(sim))
    assert 'error' in result and result['retry'] is False
    assert calls == []


def test_notes_remove_old_entries_and_keep_utf8_boundary():
    sim = make_sim()
    reg = build_registry(4, compact_notes=True)
    ctx = ToolContext(sim)
    reg.call('save_note', {'key': 'old', 'value': 'я' * 500}, ctx)
    result = reg.call('save_note', {'key': 'я', 'value': 'ю' * 799}, ctx)['result']
    assert result['memory_used_bytes'] == 1600
    assert result['removed_keys'] == ['old']
    assert sim.notes == {'я': 'ю' * 799}


def test_order_precedes_contract_and_commit_note_uses_actual_results():
    sim = make_sim()
    llm = FakeLLM([{'tools': [
        {'tool': 'accept_contract', 'args': {'event_id': 'PAIR-01'}},
        {'tool': 'place_order', 'args': {'supplier_id': 'S1', 'qty': 85}},
        {'tool': 'set_price', 'args': {'price': sim.profile.max_price}},
        {'tool': 'commit_day', 'args': {'note': 'несуществующий заказ и неправильный контракт'}},
    ]}])
    ctx = ToolContext(sim, approve=default_order_policy)
    outcome = run_day_agent(llm, build_registry(4, compact_notes=True), ctx, 'system', safe_actions=True)
    assert outcome.status == 'committed'
    tools = [s.tool for s in outcome.steps]
    assert tools.index('place_order') < tools.index('accept_contract') < tools.index('commit_day')
    assert 'PAIR-01' in sim.contracts
    commit = outcome.steps[-1]
    assert 'несуществующий' not in json.loads(commit.args)['note']
    assert 'неправильный' in commit.observation['guard']['proposed_args']
    assert 'PAIR-01' in json.loads(commit.args)['note']


def test_error_blocks_same_batch_commit_then_allows_honest_commit():
    sim = make_sim()
    llm = FakeLLM([
        {'tools': [
            {'tool': 'place_order', 'args': {'supplier_id': 'S1', 'qty': 100}},
            {'tool': 'commit_day', 'args': {'note': 'заказ выполнен'}},
        ]},
        {'tool': 'commit_day', 'args': {'note': 'заказ выполнен'}},
    ])
    outcome = run_day_agent(llm, build_registry(4, compact_notes=True),
                            ToolContext(sim, approve=default_order_policy), 'system', safe_actions=True)
    assert outcome.calls_made == 2 and outcome.status == 'committed'
    assert outcome.steps[1].observation['retry'] is True
    assert 'заказ выполнен' not in json.loads(outcome.steps[-1].args)['note']
    assert len(sim.history) == 1 and not sim.idempotency_orders
