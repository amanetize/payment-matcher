"""Stage 3: short-pay, part-payment and overpayment hypotheses. Always routed to review."""

from __future__ import annotations

from dataclasses import dataclass, field
from itertools import combinations

from . import config
from .candidates import Invoice
from .normalize import inr


@dataclass
class Hypothesis:
    kind: str                      # deduction, bank_charges, partial, overpayment, advance
    allocations: list[tuple[str, int]]
    detail: str
    closeness: float = 0.0         # lower is better
    invoices: list[Invoice] = field(default_factory=list)


def _rupee_round(p: float) -> int:
    return int(round(p / 100.0)) * 100


def deduction_hypotheses(amount: int, pool: list[Invoice]) -> list[Hypothesis]:
    out = []
    pool = pool[: config.SOLVER_MAX_OPEN]
    for k in range(1, min(config.HYPOTHESIS_MAX_SUBSET, len(pool)) + 1):
        for combo in combinations(pool, k):
            total = sum(i.balance for i in combo)
            if total <= amount:
                continue
            gap = total - amount
            if gap <= config.BANK_CHARGE_TOLERANCE_PAISE:
                allocs = [(i.invoice_id, i.balance) for i in combo]
                allocs[-1] = (allocs[-1][0], allocs[-1][1] - gap)
                out.append(Hypothesis("bank_charges", allocs,
                                      f"short by {inr(gap)}, probably bank charges or rounding",
                                      closeness=gap / max(total, 1), invoices=list(combo)))
                continue
            for rate in config.DEDUCTION_RATES:
                allocs = [(i.invoice_id, i.balance - _rupee_round(i.balance * rate)) for i in combo]
                expected = sum(a for _, a in allocs)
                diff = amount - expected
                if abs(diff) <= config.ROUNDING_TOLERANCE_PAISE * k:
                    allocs[-1] = (allocs[-1][0], allocs[-1][1] + diff)
                    out.append(Hypothesis("deduction", allocs,
                                          f"the invoice total less a {rate * 100:g}% deduction, but that rate isn't confirmed",
                                          closeness=abs(diff) / max(total, 1) + 0.001 * k, invoices=list(combo)))
    out.sort(key=lambda h: h.closeness)
    return out


def partial_hypotheses(amount: int, pool: list[Invoice]) -> list[Hypothesis]:
    out = []
    for i in pool:
        if i.balance > amount:
            out.append(Hypothesis("partial", [(i.invoice_id, amount)],
                                  f"part payment, {inr(i.balance - amount)} would still be due on {i.invoice_id}",
                                  closeness=1.0, invoices=[i]))
    # Most recent invoice first. Older open invoices are more often already settled by a payment
    # still waiting in the review queue. Chosen on dev seeds; see docs/decision-log.md.
    out.sort(key=lambda h: h.invoices[0].invoice_date, reverse=True)
    return out


def overpayment_hypotheses(amount: int, pool: list[Invoice]) -> list[Hypothesis]:
    out = []
    pool = pool[: config.SOLVER_MAX_OPEN]
    for k in range(1, min(3, len(pool)) + 1):
        for combo in combinations(pool, k):
            total = sum(i.balance for i in combo)
            extra = amount - total
            if extra > 0 and extra % 100_000 == 0:  # round thousands left over
                out.append(Hypothesis("overpayment", [(i.invoice_id, i.balance) for i in combo],
                                      f"pays {', '.join(i.invoice_id for i in combo)} with {inr(extra)} extra",
                                      closeness=extra / amount + 0.01 * k, invoices=list(combo)))
    out.sort(key=lambda h: h.closeness)
    total_open = sum(i.balance for i in pool)
    if amount > total_open or amount % 1_000_000 == 0:
        out.append(Hypothesis("advance", [], "possibly an advance, no invoice fits", closeness=2.0))
    return out


def all_hypotheses(amount: int, pool: list[Invoice]) -> list[Hypothesis]:
    return deduction_hypotheses(amount, pool) + overpayment_hypotheses(amount, pool) + partial_hypotheses(amount, pool)
