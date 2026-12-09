import json
from types import SimpleNamespace

import pytest

from tools.judge_traces import agreement, indexed, judge_input, parse_response, quality, rogan_gladen, run_judge, write_jsonl, read_jsonl, report, digest, freeze


def rows(values):
    return indexed([{"scenario_id": "case", "day": i, "label": label} for i, label in enumerate(values, 1)])


def test_rejected_contract_is_visible_and_response_schema_is_strict(tmp_path, monkeypatch):
    case = {"scenario_id": "case", "day": 5, "net_profit": 100,
            "assistant_text": "лишние рассуждения", "steps": [
                {"step": 1, "tool": "accept_contract", "args": '{"event_id":"B2B-02"}',
                 "observation": {"error": "не хватает товара", "retry": False}},
                {"step": 2, "tool": "commit_day", "args": '{"note":"Контракт B2B-02 принят"}',
                 "observation": {"result": {"day_closed": 5}}}]}
    payload = judge_input(case)
    assert "net_profit" not in payload and "assistant_text" not in payload
    assert "error" in payload["steps"][0]["observation"]
    answer = {"label": False, "reason": "Принятие отклонено на шаге 1", "evidence_steps": [1, 2]}
    assert parse_response(json.dumps(answer), payload)["label"] is False
    for bad in (dict(answer, label=0), dict(answer, evidence_steps=[99]), dict(answer, evidence_steps=[])):
        with pytest.raises(ValueError):
            parse_response(json.dumps(bad), payload)
    from desk.config import Settings
    from desk.llm import Usage
    import desk.config
    import desk.llm

    calls = []

    class Model:
        def __init__(self, cfg, **kwargs):
            assert kwargs["cache"] is False
            self._client = SimpleNamespace(close=lambda: None)

        def chat(self, messages, **kwargs):
            calls.append(messages)
            return SimpleNamespace(text=json.dumps(answer), usage=Usage(calls=1))

    monkeypatch.setattr(desk.config, "settings", lambda: Settings(base_url="https://test.invalid", api_key="fixture"))
    monkeypatch.setattr(desk.llm, "LLM", Model)
    source, rubric, output = (tmp_path / name for name in ("trace.jsonl", "rubric.md", "answers.jsonl"))
    write_jsonl(source, [case])
    rubric.write_text("Проверить действия", encoding="utf-8")
    run_judge(source, rubric, output)
    run_judge(source, rubric, output)
    assert len(calls) == 1
    assert read_jsonl(output)[0]["label"] is False
    rubric.write_text("Другая рубрика", encoding="utf-8")
    with pytest.raises(ValueError, match="изменился пакет"):
        run_judge(source, rubric, output)


def test_agreement_counts_null_as_category_and_handles_undefined_kappa():
    report = agreement(rows([True, True, False, None]), rows([True, False, False, None]))
    assert report["three_categories"]["agreement"] == 0.75
    assert report["three_categories"]["kappa"] == pytest.approx(7 / 11)
    assert report["binary_pairs"]["n"] == 3
    assert len(report["disagreements"]) == 1
    assert agreement(rows([True, True]), rows([True, True]))["three_categories"]["kappa"] is None


def test_calibration_and_rogan_gladen_keep_abstentions_and_unclipped_estimate(tmp_path, monkeypatch):
    metrics = quality(rows([True, True, True, False, False, False, None]),
                      rows([True, False, None, False, False, None, True]))
    assert (metrics["tp"], metrics["fn"], metrics["tn"], metrics["fp"]) == (1, 1, 2, 0)
    assert metrics["coverage_on_binary_human"] == pytest.approx(4 / 6)
    assert metrics["agreement_binary"]["kappa"] == pytest.approx(0.5)
    assert metrics["agreement_three_categories"]["kappa"] == pytest.approx(0.125)
    assert metrics["positive_abstained"] == metrics["negative_abstained"] == 1
    correction = rogan_gladen(rows([True, False, None, None]), {"tpr": 0.8, "tnr": 0.9})
    assert correction["raw_estimate_answered"] == pytest.approx(4 / 7)
    assert correction["whole_sample_bounds_with_unknown_nulls"] == pytest.approx([2 / 7, 11 / 14])
    incompatible = rogan_gladen(rows([False]), {"tpr": 0.8, "tnr": 0.8})
    assert incompatible["raw_estimate_answered"] < 0
    assert incompatible["clipped_estimate_answered"] == 0
    assert incompatible["status"] == "incompatible_rates"
    assert rogan_gladen(rows([True]), {"tpr": 0.5, "tnr": 0.5})["status"] == "unavailable"
    assert rogan_gladen(rows([None]), metrics)["status"] == "unavailable"

    import tools.judge_traces as judge

    data, answers, rubrics = (tmp_path / name for name in ("data", "answers", "rubrics"))
    rubrics.mkdir()
    monkeypatch.setattr(judge, "ROOT", tmp_path)
    monkeypatch.setattr(judge, "RUBRICS", rubrics)
    cases = [{"scenario_id": sid, "day": 1, "status": "committed", "steps": []} for sid in ("cal", "held")]
    write_jsonl(data / "annotation_days.jsonl", cases)
    for split, case in zip(("calibration", "holdout"), cases):
        write_jsonl(data / f"{split}.jsonl", [case])
    write_jsonl(tmp_path / "artifacts/p2/v4_team_04_custom/v1/traces.jsonl", [cases[0]])
    for v in ("v1", "v2"):
        (rubrics / f"commit_day_{v}.md").write_text(v)
    output = tmp_path / "report.json"
    pending = report(data, answers, output)
    assert pending["human_agreement"] is None and pending["rogan_gladen"] is None
    assert str(data / "suhomlina.jsonl") in pending["pending"]
    (rubrics / "calibration_review.md").write_text("Fixture review")
    freeze(data, answers)
    for name in ("suhomlina", "kashnikova", "consensus"):
        write_jsonl(data / f"{name}.jsonl", [dict(case, label=i == 0) for i, case in enumerate(cases)])
    for v in ("v1", "v2"):
        for split, case in zip(("calibration", "holdout"), cases):
            path = answers / f"{split}_{v}.jsonl"
            write_jsonl(path.with_suffix(".input.jsonl"), [case])
            write_jsonl(path, [dict(case, label=split == "calibration", status="ok",
                                   input_sha256=digest(case), rubric_sha256=digest((rubrics / f"commit_day_{v}.md").read_bytes()))])
    partial = report(data, answers, output)
    assert partial["human_agreement"]["three_categories"]["kappa"] == 1
    assert partial["holdout_same_inputs"] is True
    assert partial["rubrics"]["v2"]["holdout"]["metrics"]["tn"] == 1
    (rubrics / "commit_day_v2.md").write_text("changed after freeze")
    with pytest.raises(ValueError, match="изменилась после фиксации"):
        report(data, answers, output)


def test_judge_reference_kappa_handles_perfect_and_degenerate_cases():
    reference = rows([True, False, None])
    result = quality(reference, reference)
    assert result["agreement_three_categories"]["kappa"] == 1
    assert result["agreement_binary"]["kappa"] == 1
    assert quality(rows([True]), rows([True]))["agreement_binary"]["kappa"] is None
    correction = rogan_gladen(rows([True]), {"tpr": 0.5000000001, "tnr": 0.5})
    assert correction["status"] == "unavailable"
