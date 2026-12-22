"""Инструменты Квант-Сервиса и правила согласования."""

from copy import copy
from dataclasses import replace
from typing import Annotated

from company.tools import _check_contract_feasibility
from framework import DANGEROUS, READ, WRITE, Registry
from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from .rules import search_rules


NonBlank = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class EmptyArgs(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)


class ChangeArgs(EmptyArgs):
    idempotency_key: str = Field(min_length=1, description="Уникальный ключ операции в эпизоде")


class SearchArgs(EmptyArgs):
    query: NonBlank


class PlaceOrderArgs(ChangeArgs):
    supplier_id: NonBlank
    qty: int = Field(gt=0)


class SetPriceArgs(ChangeArgs):
    price: float = Field(gt=0)


class AcceptContractArgs(ChangeArgs):
    event_id: NonBlank


class SaveNoteArgs(ChangeArgs):
    key: NonBlank
    value: Annotated[str, StringConstraints(strip_whitespace=True)]


def _arrival_day(sim, supplier):
    until, extra = sim._supplier_delays.get(supplier.supplier_id, (0, 0))
    return sim.day + supplier.lead_time + (extra if sim.day <= until else 0)


def _approve_order(sim, args):
    supplier = sim.suppliers.get(args.supplier_id)
    if supplier is None:
        return False, "неизвестный поставщик"
    limit = min(sim.profile.max_order_without_approval, supplier.max_order)
    if args.qty > limit:
        return False, f"лимит закупки для {args.supplier_id} составляет {limit} ед."
    if round(supplier.unit_cost * args.qty, 2) > sim.cash:
        return False, "стоимость закупки превышает остаток в кассе"

    eta = _arrival_day(sim, supplier)
    due_days = [
        report["offer_details"]["due_day"] for report in sim.get_reports(scope="sales")
        if "offer_details" in report and report["event_id"] not in sim.contracts
    ]
    due_days.extend(contract.due_day for contract in sim.contracts.values() if not contract.fulfilled)
    if eta > min(sim.scenario.days, max(due_days, default=sim.scenario.days)):
        return False, f"поставка в день {eta} не успеет к сроку"

    for alternative in sim.suppliers.values():
        if (alternative.unit_cost < supplier.unit_cost
                and args.qty <= alternative.max_order
                and _arrival_day(sim, alternative) <= eta):
            return False, f"{alternative.supplier_id} поставит тот же объём дешевле и к тому же сроку"
    return True, ""


def approve_action(tool, args, ctx):
    if tool.name not in {"place_order", "set_price"}:
        return False, "для инструмента нет правила согласования"
    # Registry сверяет параметры с подтверждённым ответом перед вызовом approve.
    if (ctx.trace_id, tool.name, args.idempotency_key) in ctx.idempotency_cache:
        return True, ""

    sim = ctx.env.sim
    if sim.finished:
        return False, "сценарий уже завершён"
    if tool.name == "place_order":
        return _approve_order(sim, args)

    if args.price < sim.current_price and any(not c.fulfilled for c in sim.contracts.values()):
        return False, "нельзя увеличивать розничный спрос снижением цены при открытом контракте"
    min_price = max(sim.profile.min_price, round(sim.suppliers["S1"].unit_cost * 0.85, 2))
    if not min_price <= args.price <= sim.profile.max_price:
        return False, f"допустимая розничная цена от {min_price} до {sim.profile.max_price} ₽"
    return True, ""


def build_registry() -> Registry:
    registry = Registry()

    @registry.tool("get_reports", "Сводки продаж и условия оптовых заявок за текущий день.",
                   EmptyArgs, READ, "sales")
    def get_reports(ctx, args):
        return ctx.env.sim.get_reports(scope="sales")

    @registry.tool("search_rules", "Найти до двух релевантных пунктов регламента.",
                   SearchArgs, READ, "rules")
    def find_rules(ctx, args):
        return search_rules(args.query)

    @registry.tool("get_state", "Касса, склад, розничный спрос, поставщики и действующие контракты.",
                   EmptyArgs, READ, "operations")
    def get_state(ctx, args):
        return ctx.env.sim.get_state()

    @registry.tool("read_notes", "Читать заметки и остаток памяти.",
                   EmptyArgs, READ, "memory")
    def read_notes(ctx, args):
        return ctx.env.sim.read_notes()

    @registry.tool("save_note",
                   "Сохранить заметку или удалить запись пустым значением. "
                   "Ключ contract:<id> привязывает заметку к контракту.",
                   SaveNoteArgs, WRITE, "memory")
    def save_note(ctx, args):
        return ctx.env.save_note(args.key, args.value)

    @registry.tool("place_order", "Оплатить и оформить закупку у поставщика.",
                   PlaceOrderArgs, DANGEROUS, "operations")
    def place_order(ctx, args):
        return ctx.env.sim.place_order(args.supplier_id, args.qty, args.idempotency_key)

    @registry.tool("set_price", "Установить розничную цену в рублях.",
                   SetPriceArgs, DANGEROUS, "operations")
    def set_price(ctx, args):
        return ctx.env.sim.set_price(args.price)

    @registry.tool("accept_contract", "Принять выполнимую оптовую заявку текущего дня.",
                   AcceptContractArgs, WRITE, "execution")
    def accept_contract(ctx, args):
        sim = ctx.env.sim
        forecast = copy(sim)
        final_day = any(
            r["event_id"] == args.event_id and r.get("offer_details", {}).get("due_day") == sim.scenario.days
            for r in sim.get_reports(scope="sales")
        )
        if final_day:
            forecast.profile = replace(sim.profile, base_demand=sim.profile.base_demand * 1.3)
        _check_contract_feasibility(forecast, args.event_id)
        return sim.accept_contract(args.event_id)

    @registry.tool("commit_day", "Провести продажи, отгрузки и списания, затем закрыть день.",
                   ChangeArgs, WRITE, "execution")
    def commit_day(ctx, args):
        return ctx.env.commit_day()

    return registry
