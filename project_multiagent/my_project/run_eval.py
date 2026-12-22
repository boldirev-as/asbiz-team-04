import argparse
from pathlib import Path

from framework import FakeLLM, load_gateway_llm
from framework.runner import run_comparison

from .agents import ProjectHandoff, ProjectOrchestrator, build_single
from .env import ProjectEnv
from .scenarios import SCENARIOS
from .tools import build_registry


def call(tool, **args):
    return {"tool": tool, "args": args}


def script(scenario, multi):
    replies = []
    for n, event in enumerate(scenario.initial_state["scenario"].events, 1):
        replies.append({"tools": [call("get_reports"), call("search_rules", query="закупка к сроку")]})
        if multi:
            message = ProjectHandoff(
                sender="sales", recipient="manager", goal="check_offer", kind="b2b_offer", round_num=n,
                payload=dict(event_id=event.event_id, qty=event.b2b_qty, price=event.b2b_price,
                             due_day=event.b2b_due_day, penalty_per_unit=event.b2b_penalty),
            )
            replies.append(message.model_dump_json())
        if scenario.scenario_id == "tight" or n > 2:
            replies.append("decline")
            continue
        if scenario.scenario_id == "late":
            replies.append(call("set_price", price=250, idempotency_key="price"))
        quantity = {"overlap": (85, 45), "late": (85,)}.get(scenario.scenario_id, (81,))[n - 1]
        replies.extend([
            call("place_order", supplier_id="S1", qty=quantity, idempotency_key=f"order-{n}"),
            call("accept_contract", event_id=event.event_id, idempotency_key=f"accept-{n}"),
            "done",
        ])
    return FakeLLM(replies)


def fake_multi(scenario, run_index):
    return script(scenario, True)


def fake_single(scenario, run_index):
    return script(scenario, False)


def run(out, k=2, *, live=False):
    if live:
        model = load_gateway_llm()

        def factory(scenario, run_index):
            print(f"{scenario.scenario_id}, повтор {run_index}, вызовов до эпизода {model.total().calls}", flush=True)
            return model

    return run_comparison(
        ProjectEnv, build_registry, SCENARIOS, ProjectOrchestrator(), build_single(),
        factory if live else fake_multi, factory if live else fake_single, out, k,
        provenance="deepseek" if live else "fakellm",
    )


def run_live(out):
    return run(out, live=True)


def main():
    parser = argparse.ArgumentParser(description="Сравнить агентов Квант-Сервиса")
    parser.add_argument("--out", type=Path, default=Path("runs/my_project"))
    parser.add_argument("--k", type=int, default=2)
    parser.add_argument("--live", action="store_true")
    args = parser.parse_args()
    if args.k < 2:
        parser.error("нужно минимум два повтора")
    try:
        run(args.out, args.k, live=args.live)
    except RuntimeError as exc:
        parser.exit(1, f"{exc}\n")


if __name__ == "__main__":
    main()
