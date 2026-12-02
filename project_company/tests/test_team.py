from company.scenarios import generate_company_profile, generate_scenarios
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
