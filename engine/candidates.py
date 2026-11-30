"""Stages 1 and 2: direct matches and the bounded lump-sum solver."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from itertools import combinations

from . import config
from .normalize import name_score


@dataclass
class Invoice:
    invoice_id: str
    customer_id: str
    customer_name: str
    invoice_date: date
    amount: int   # paise
    balance: int  # paise, reduced as auto matches are applied

    @property
    def ref_number(self) -> str:
        digits = "".join(ch for ch in self.invoice_id if ch.isdigit())
        return digits.lstrip("0") or digits


@dataclass
class Customer:
    customer_id: str
    name: str


def rank_customers(payer: str, customers: list[Customer]) -> list[tuple[float, Customer]]:
    scored = [(name_score(payer, c.name), c) for c in customers]
    scored.sort(key=lambda x: (-x[0], x[1].customer_id))
    return scored


def payer_confident(ranked: list[tuple[float, Customer]]) -> bool:
    if not ranked:
        return False
    top = ranked[0][0]
    second = ranked[1][0] if len(ranked) > 1 else 0.0
    return top >= config.PAYER_CONFIDENT_SCORE and top - second >= config.PAYER_CONFIDENT_MARGIN


def open_invoices(invoices: list[Invoice], on: date, customer_id: str | None = None) -> list[Invoice]:
    out = [i for i in invoices if i.balance > 0 and i.invoice_date <= on
           and (customer_id is None or i.customer_id == customer_id)]
    out.sort(key=lambda i: (i.invoice_date, i.invoice_id))
    return out


def invoices_by_ref(refs: list[str], open_invs: list[Invoice]) -> list[Invoice]:
    wanted = {r.lstrip("0") for r in refs}
    found = [i for i in open_invs if i.ref_number in wanted]
    return found


def exact_amount_candidates(amount: int, open_invs: list[Invoice]) -> list[Invoice]:
    return [i for i in open_invs if i.balance == amount]


def subset_solutions(amount: int, pool: list[Invoice], max_size: int | None = None) -> list[tuple[Invoice, ...]]:
    """All subsets of pool (oldest SOLVER_MAX_OPEN) whose balances sum exactly to amount."""
    max_size = max_size or config.SOLVER_MAX_SUBSET
    pool = pool[: config.SOLVER_MAX_OPEN]
    sols = []
    for k in range(1, min(max_size, len(pool)) + 1):
        for combo in combinations(pool, k):
            if sum(i.balance for i in combo) == amount:
                sols.append(combo)
    return sols


def solution_rank_key(sol: tuple[Invoice, ...], order: dict[str, int]) -> tuple:
    """Prefer older invoices (customers usually clear the oldest first), then fewer invoices."""
    return (sum(order[i.invoice_id] for i in sol) / len(sol), len(sol))
