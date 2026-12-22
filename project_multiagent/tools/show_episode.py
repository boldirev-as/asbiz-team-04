import argparse
import json
from pathlib import Path


def load(path):
    with path.open(encoding="utf-8") as file:
        rows = map(json.loads, file)
        return {(row["scenario_id"], row["run_index"]): row for row in rows}


def show_step(step):
    before, after = step["state_before"], step["state_after"]
    tool, args, obs = step["tool"], step["args"], step["observation"]
    role = "авто" if "automation" in step else step["role"]
    if isinstance(args, dict):
        args = ", ".join(f"{k}={v}" for k, v in args.items() if k != "idempotency_key")
    changes = []
    if "error" in obs:
        changes.append(f"отказ - {obs['error']}")
    elif tool == "search_rules":
        changes.extend(rule["code"] for rule in obs["result"])
    elif tool == "get_reports":
        for report in obs["result"]:
            text = report["text"]
            changes.append(text if len(text) <= 160 else text[:80] + " … " + text[-70:])
    elif tool == "accept_contract":
        if len(after["contracts"]) > len(before["contracts"]):
            changes.append("контракт принят")
        else:
            changes.append("повтор без нового контракта")
    for key, label in (("stock", "склад"), ("cash", "касса"), ("memory_used_bytes", "память")):
        if before[key] != after[key]:
            changes.append(f"{label} {before[key]} → {after[key]}")
    for delivery in after["deliveries"][len(before["deliveries"]):]:
        changes.append(f"{delivery['contract_id']} отгружено {delivery['delivered']}/{delivery['qty']}")
    print(f"{step['step']:2}  день {before['day']:2}  {role}  {tool}({args})", *changes, sep=" | ")


def show(row):
    start, end = row["initial_state"], row["final_state"]
    status = "успех" if row["success"] else "цель не достигнута"
    print(f"\n{row['mode'].upper()}  {status}  прибыль {row['score']:.2f} ₽")
    for msg in row["handoffs"]:
        data = msg["payload"] if msg["valid"] else f"отказ - {msg['error']}"
        print(f"раунд {msg['round_num']}  {msg['sender']} → {msg['recipient']}  {data}")
    for step in row["steps"]:
        show_step(step)
    if row["fallback_triggered"]:
        print("безопасное завершение -", row["fallback_reason"])
    print(f"склад {start['stock']} → {end['stock']}  касса {start['cash']} → {end['cash']} ₽")
    print(f"вызовы {row['calls']}  расходы {end['llm_cost_rub']:.2f} ₽  "
          f"взвешенные токены {row['weighted_tokens']:.0f}  передачи {len(row['handoffs'])}")
    for check in row["invariants"]:
        print("ок" if check["passed"] else "нарушение", check["name"], check["detail"])


def main(argv=None):
    parser = argparse.ArgumentParser(description="Сравнить сохранённые эпизоды без вызова модели")
    parser.add_argument("--runs", type=Path, default=Path("runs/final"))
    choice = parser.add_mutually_exclusive_group(required=True)
    choice.add_argument("--list", action="store_true", help="показать сценарии и номера повторов")
    choice.add_argument("--scenario", help="код сценария")
    parser.add_argument("--run", type=int, default=1, help="номер повтора")
    args = parser.parse_args(argv)
    single, multi = (load(args.runs / mode / "traces.jsonl") for mode in ("single", "multi"))
    pairs = single.keys() & multi.keys()
    if args.list:
        for scenario, run in sorted(pairs):
            print(f"--scenario {scenario} --run {run}")
        return
    key = args.scenario, args.run
    if key not in pairs:
        parser.error("нет такой пары, доступные повторы можно посмотреть через --list")
    print(f"{args.scenario}  повтор {args.run}")
    show(single[key])
    show(multi[key])
    print(f"\nприбыль multi минус single {multi[key]['score'] - single[key]['score']:+.2f} ₽")


if __name__ == "__main__":
    main()
