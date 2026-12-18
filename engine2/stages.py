"""engine2 stages: v1's per-payment matcher with the payer step made pluggable (Phase 4).

Copied from engine/pipeline.py (v1 stays untouched as the baseline). With resolver=None and reading=None
this is exactly v1, which tests/test_engine2.py checks on every ledger.
"""

from __future__ import annotations

import re
from datetime import date

from engine import config
from engine.candidates import (Customer, Invoice, exact_amount_candidates, invoices_by_ref, open_invoices,
                               payer_confident, rank_customers, solution_rank_key, subset_solutions)
from engine.hypotheses import all_hypotheses
from engine.normalize import inr, parse_narration, to_date, to_paise
from engine.pipeline import AUTO, MAX_SUGGESTIONS, REVIEW, UNMATCHED, _allocs, _fmt, _suggestion, alias_key


def match_payment(pay: dict, invoices: list[Invoice], customers: list[Customer], mode: str,
                  aliases: dict[str, str] | None = None, resolver=None, reading=None) -> dict:
    """v1's match_payment (engine/pipeline.py) with one change: when a resolver is given, it decides
    who paid (ranked customers and whether that is confident). Everything after that is v1, unchanged."""
    amount = to_paise(pay["amount"])
    on: date = to_date(pay["date"])
    narr = reading.narr if reading is not None else parse_narration(pay["narration"])
    how = None
    if resolver is not None:
        resolution = resolver.resolve(reading)
        ranked, confident, how = resolution.ranked, resolution.confident, resolution.how
    else:
        ranked = rank_customers(narr.payer, customers)
        confident = payer_confident(ranked)
    # A payer name the reviewer confirmed before. It only settles WHO paid: every later stage still
    # needs the amounts to add up exactly before anything is applied automatically.
    learned = None
    if aliases and not confident:
        cid = aliases.get(alias_key(narr.payer))
        learned = next((c for _, c in ranked if c.customer_id == cid), None)
        if learned is not None:
            ranked = [(1.0, learned)] + [(s, c) for s, c in ranked if c is not learned]
            confident = True
    top_score, top_cust = ranked[0] if ranked else (0.0, None)
    res = {
        "payment_id": pay["payment_id"], "date": on.isoformat(), "amount": amount, "narration": narr.raw,
        "payer": narr.payer, "channel": narr.channel, "refs": narr.refs,
        "customer_id": top_cust.customer_id if top_cust and top_score >= config.PAYER_MIN_SCORE else None,
        "payer_score": top_score, "payer_confident": confident,
        "status": UNMATCHED, "stage": None, "confidence": 0.0, "allocations": [], "suggestions": [],
        "reason": "", "needs_llm": [],
    }
    if learned is not None:
        res["alias"] = {"payer": narr.payer, "customer_id": learned.customer_id, "customer_name": learned.name}
    if resolver is not None:
        res["payer_read"] = {"text": reading.payer, "source": reading.source, "upi_id_shown": bool(reading.vpa),
                             "account_digits_shown": bool(reading.last4), "resolved_by": "alias" if learned else how}

    def finish(status, stage, suggestions, reason, confidence):
        if learned is not None and stage != 0:
            reason = f"You confirmed earlier that {narr.payer} is {learned.name}. {reason}"
            confidence = min(confidence, 0.9)  # a learned name is a person's word, not a name match
        res.update(status=status, stage=stage, reason=reason, confidence=round(confidence, 3),
                   suggestions=suggestions[:MAX_SUGGESTIONS])
        res["allocations"] = suggestions[0]["allocations"] if status == AUTO and suggestions else []
        return res

    if narr.non_invoice:
        return finish(UNMATCHED, 0, [], "Looks like interest, a refund, cash or a reversal, not an invoice payment.", 0.9)

    all_open = open_invoices(invoices, on)

    # Stage 1a: explicit reference.
    if narr.refs:
        ref_invs = invoices_by_ref(narr.refs, all_open)
        if ref_invs and sum(i.balance for i in ref_invs) == amount:
            ids = ", ".join(i.invoice_id for i in ref_invs)
            return finish(AUTO, 1, [_suggestion("reference", _allocs(ref_invs), "", ref_invs[0].customer_id)],
                          f"The bank reference names {ids} and the amount is exact.", 0.99)

    # Stage 1b: exact amount, payer name similar, exactly one candidate.
    exact = [i for i in exact_amount_candidates(amount, all_open)
             if dict((c.customer_id, s) for s, c in ranked).get(i.customer_id, 0) >= config.STAGE1_NAME_SCORE]
    if len(exact) == 1:
        inv = exact[0]
        return finish(AUTO, 1, [_suggestion("exact_amount", _allocs([inv]), "", inv.customer_id)],
                      f"The only open {_fmt(amount)} invoice for {inv.customer_name}, and the payer name matches.",
                      min(0.95, top_score))
    if mode == "b0":
        return finish(UNMATCHED, None, [], "No unique exact match (rules-only baseline).", 0.0)
    if len(exact) > 1:
        sugg = [_suggestion("exact_amount", _allocs([i]), f"{i.invoice_id} dated {i.invoice_date}", i.customer_id)
                for i in exact]
        res["needs_llm"].append("tie_break")
        return finish(REVIEW, 1, sugg, f"{len(exact)} open invoices are for exactly this amount. Pick one.", 0.4)

    # Stage 1a fallthrough: a reference that does not add up goes straight to hypotheses on those invoices.
    if narr.refs:
        ref_invs = invoices_by_ref(narr.refs, all_open)
        if ref_invs:
            hyps = all_hypotheses(amount, ref_invs)
            if hyps:
                h = hyps[0]
                sugg = [_suggestion(x.kind, x.allocations, x.detail, ref_invs[0].customer_id) for x in hyps]
                return finish(REVIEW, 3, sugg, f"The bank reference names {', '.join(i.invoice_id for i in ref_invs)} "
                              f"but the amount is different. Most likely {h.detail}.", 0.6)

    # Stage 2: lump-sum solver over the most likely customers.
    candidates = [(s, c) for s, c in ranked if s >= config.PAYER_MIN_SCORE][: config.PAYER_MAX_CUSTOMERS]
    if confident:  # a weaker name match must not crowd the payer's own options out of the suggestions
        candidates = [(top_score, top_cust)]
    found = []  # (customer score, customer, solution, order)
    for s, c in candidates:
        pool = open_invoices(invoices, on, c.customer_id)
        order = {i.invoice_id: n for n, i in enumerate(pool)}
        for sol in subset_solutions(amount, pool):
            found.append((s, c, sol, order))
    if found:
        found.sort(key=lambda f: (-f[0], solution_rank_key(f[2], f[3])))
        sugg = [_suggestion("lump_sum" if len(sol) > 1 else "single", _allocs(sol),
                            f"{c.name}: {', '.join(i.invoice_id for i in sol)}", c.customer_id)
                for s, c, sol, _ in found]
        s, c, sol, _ = found[0]
        ids = ", ".join(i.invoice_id for i in sol)
        if len(found) == 1 and confident and c.customer_id == top_cust.customer_id:
            return finish(AUTO, 2, sugg, f"{c.name}'s open invoices {ids} add up to exactly {_fmt(amount)}, "
                          "and no other combination does.", min(0.9, s))
        if not confident:
            res["needs_llm"].append("payer_resolution")
            why = f"The payer name {narr.payer} could be more than one customer."
        else:
            res["needs_llm"].append("tie_break")
            why = f"{len(found)} different sets of invoices add up to {_fmt(amount)}."
        return finish(REVIEW, 2, sugg, f"{why} Most likely {c.name}, {ids}.", 0.5 / len(found))

    # Stage 3: hypotheses for the resolved customer(s).
    hyps = []
    for s, c in candidates:
        pool = open_invoices(invoices, on, c.customer_id)
        for h in all_hypotheses(amount, pool):
            hyps.append((s, c, h))
    if hyps:
        prio = {"deduction": 0, "bank_charges": 0, "overpayment": 1, "partial": 2, "advance": 3}
        hyps.sort(key=lambda x: (prio[x[2].kind], -x[0], x[2].closeness))
        adv = next((x for x in hyps if x[2].kind == "advance"), None)
        if adv and adv not in hyps[:MAX_SUGGESTIONS]:
            hyps.insert(MAX_SUGGESTIONS - 1, adv)  # always keep 'advance' visible to the reviewer
        sugg = [_suggestion(h.kind, h.allocations, f"{c.name}: {h.detail}", c.customer_id) for s, c, h in hyps]
        s, c, h = hyps[0]
        if not confident:
            res["needs_llm"].append("payer_resolution")
        return finish(REVIEW, 3, sugg, f"No invoice matches exactly. Most likely {c.name}, {h.detail}.", 0.3)

    # Unresolved payer: search every customer for an exact fit, route to review.
    if not candidates or not confident:
        found = []
        for c in customers:
            pool = open_invoices(invoices, on, c.customer_id)
            order = {i.invoice_id: n for n, i in enumerate(pool)}
            for sol in subset_solutions(amount, pool, max_size=3):
                found.append((c, sol, order))
        if found:
            found.sort(key=lambda f: (len(f[1]), solution_rank_key(f[1], f[2])))
            sugg = [_suggestion("unresolved_payer", _allocs(sol), f"{c.name}: {', '.join(i.invoice_id for i in sol)}",
                                c.customer_id) for c, sol, _ in found]
            res["needs_llm"].append("payer_resolution")
            return finish(REVIEW, 2, sugg, f"The payer name {narr.payer} matches no customer. "
                          + (f"One set of another customer's invoices adds up to {_fmt(amount)}." if len(found) == 1
                             else f"{len(found)} sets of other customers' invoices add up to {_fmt(amount)}."), 0.2)

    return finish(UNMATCHED, None, [], "No customer and invoice combination fits this amount.", 0.0)

