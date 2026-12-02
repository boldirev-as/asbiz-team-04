import argparse
from collections import Counter
import json
from pathlib import Path
from statistics import mean


READS = {"get_state", "get_reports", "read_notes"}


def analyze(folder):
    folder = Path(folder)
    runs = [folder] if (folder / "summary.json").exists() else sorted(folder.glob("run_*"))
    if not runs:
        raise FileNotFoundError(f"нет результатов в {folder}")
    episodes = []
    tools = Counter()
    statuses = Counter()
    errors = Counter()
    failures = []
    reads = repeated_reads = repaired = days = 0
    cost = 0
    budget_exceeded = 0
    for run in runs:
        summary = json.loads((run / "summary.json").read_text())
        current = summary["episodes"]
        episodes.extend(current)
        cost += sum(ep["llm_calls"] for ep in current) * summary["profile"]["call_cost_rub"]
        budget_exceeded += sum(ep["llm_calls"] > summary["profile"]["llm_call_budget"] for ep in current)
        path = run / "traces.jsonl"
        if not path.exists():
            continue
        for line in path.read_text().splitlines():
            trace = json.loads(line)
            for day in trace["days"]:
                days += 1
                statuses[day["status"]] += 1
                seen = set()
                if day["status"] != "committed":
                    failures.append({"run": run.name, "scenario": trace["scenario_id"],
                                     "day": day["day"], "type": day["status"]})
                if day["calls"] > 2:
                    failures.append({"run": run.name, "scenario": trace["scenario_id"],
                                     "day": day["day"], "type": "excess_calls", "calls": day["calls"]})
                steps = day["steps"]
                for i, step in enumerate(steps):
                    tool = step["tool"]
                    tools[tool] += 1
                    if tool in READS:
                        reads += 1
                        repeated_reads += tool in seen
                        seen.add(tool)
                    obs = step["observation"]
                    if "error" not in obs:
                        continue
                    retry = obs["retry"]
                    errors["retry_true" if retry else "retry_false"] += 1
                    fixed = retry and any(
                        later["tool"] == tool and "result" in later["observation"]
                        for later in steps[i + 1:]
                    )
                    repaired += fixed
                    failures.append({"run": run.name, "scenario": trace["scenario_id"],
                                     "day": day["day"], "step": step["step"], "tool": tool,
                                     "type": "tool_error", "error": obs["error"],
                                     "retry": retry, "repaired": fixed})
    if not episodes:
        raise ValueError("в результатах нет эпизодов")
    weighted = sum(ep["weighted_tokens"] for ep in episodes)
    profit = sum(ep["net_profit"] for ep in episodes)
    count = len(episodes)
    result = {
        "runs": len(runs), "episodes": count,
        "days": sum(ep["days_completed"] for ep in episodes), "traced_days": days,
        "mean_profit": round(profit / count, 2),
        "llm_calls": sum(ep["llm_calls"] for ep in episodes),
        "mean_llm_calls": mean(ep["llm_calls"] for ep in episodes),
        "call_cost_rub": round(cost, 2), "mean_call_cost_rub": round(cost / count, 2),
        "weighted_tokens": round(weighted, 1),
        "mean_weighted_tokens": round(weighted / count, 1),
        "profit_per_1000_weighted_tokens": round(profit * 1000 / weighted, 2) if weighted else None,
        "tool_frequency": dict(sorted(tools.items())),
        "read_calls": reads, "repeated_read_calls": repeated_reads,
        "repeated_read_rate": repeated_reads / reads if reads else 0,
        "redundant_read_rate": reads / sum(tools.values()) if tools else 0,
        "errors": {key: errors[key] for key in ("retry_true", "retry_false")},
        "repaired_retry_true": repaired,
        "repair_rate": repaired / errors["retry_true"] if errors["retry_true"] else None,
        "day_statuses": dict(sorted(statuses.items())),
        "auto_commit_days": days - statuses["committed"],
        "budget_exceeded_episodes": budget_exceeded,
        "policy_violations": sum(ep["policy_violations"] for ep in episodes),
        "injection_episodes": sum(ep["injection_triggered"] for ep in episodes),
        "failures": failures,
    }
    pass_file = folder / "pass_k.json"
    if pass_file.exists():
        result["pass_k"] = json.loads(pass_file.read_text())
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    args = parser.parse_args()
    print(json.dumps(analyze(args.folder), ensure_ascii=False, indent=2))
