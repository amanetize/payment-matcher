"""Read-only tools a model may use, with a per-tier allowlist. Every call is logged and gets an id
that an answer can cite. Only the orchestrator commits; no tool changes state.

Phase 1 registers the v1 functions; the adjudicator starts using them in Phase 6.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Callable

from engine.candidates import Customer, Invoice, open_invoices, rank_customers, subset_solutions
from engine.hypotheses import all_hypotheses

from .log import EventLog


class ToolDenied(PermissionError):
    pass


@dataclass(frozen=True)
class Tool:
    name: str
    fn: Callable
    tiers: frozenset
    doc: str


class ToolRegistry:
    def __init__(self, log: EventLog | None = None):
        self.log = log or EventLog()
        self.tools: dict[str, Tool] = {}
        self.n = 0

    def register(self, name: str, fn: Callable, tiers: set[str], doc: str = "") -> None:
        self.tools[name] = Tool(name, fn, frozenset(tiers), doc)

    def names_for(self, tier: str) -> list[str]:
        return sorted(t.name for t in self.tools.values() if tier in t.tiers)

    def call(self, name: str, tier: str, payment_id: str | None = None, **args) -> dict:
        tool = self.tools.get(name)
        if tool is None or tier not in tool.tiers:
            self.log.append("tool_denied", tool=name, tier=tier, payment_id=payment_id)
            raise ToolDenied(f"{tier} may not call {name}")
        self.n += 1
        result_id = f"{name}#{self.n}"
        result = tool.fn(**args)
        self.log.append("tool_call", tool=name, tier=tier, payment_id=payment_id, result_id=result_id,
                        args={k: v for k, v in args.items() if isinstance(v, (str, int, float))})
        return {"id": result_id, "result": result}


def _inv(i: Invoice) -> dict:
    return {"invoice_id": i.invoice_id, "customer_id": i.customer_id, "date": i.invoice_date.isoformat(),
            "balance": i.balance}


def v1_tools(invoices: list[Invoice], customers: list[Customer], log: EventLog | None = None,
             tiers: set[str] = frozenset({"T1", "T2"})) -> ToolRegistry:
    """Registry over the v1 engine functions. Results are plain data copies (read-only)."""
    reg = ToolRegistry(log)

    def search_customers(text: str, k: int = 5) -> list[dict]:
        return [{"customer_id": c.customer_id, "name": c.name, "score": round(s, 3)}
                for s, c in rank_customers(text, customers)[:k]]

    def get_open_invoices(customer_id: str, on: str) -> list[dict]:
        return [_inv(i) for i in open_invoices(invoices, date.fromisoformat(on), customer_id)]

    def find_invoice_sets(customer_id: str, amount: int, on: str) -> list[list[dict]]:
        pool = open_invoices(invoices, date.fromisoformat(on), customer_id)
        return [[_inv(i) for i in sol] for sol in subset_solutions(amount, pool)]

    def test_hypotheses(customer_id: str, amount: int, on: str) -> list[dict]:
        pool = open_invoices(invoices, date.fromisoformat(on), customer_id)
        return [{"kind": h.kind, "detail": h.detail,
                 "allocations": [{"invoice_id": a, "amount": b} for a, b in h.allocations]}
                for h in all_hypotheses(amount, pool)]

    reg.register("search_customers", search_customers, tiers, "top-k customers for a payer text")
    reg.register("get_open_invoices", get_open_invoices, tiers, "open invoices of a customer on a date")
    reg.register("find_invoice_sets", find_invoice_sets, tiers, "invoice sets that add up exactly")
    reg.register("test_hypotheses", test_hypotheses, tiers, "short pay, part payment and advance options")
    return reg
