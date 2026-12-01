"""Stage 4: the LLM, only for language judgment.

Jobs:
  payer_resolution  the payer string does not clearly match one customer
  tie_break         several code-verified candidate sets fit; use the narration to rank them
  reason            one plain-English line for the reviewer

Guardrails (in code, whatever the model says):
  - The model can only pick from candidates the code produced, or name a customer.
  - Any set it picks must sum to the payment amount (exact kinds) or match the code's hypothesis.
  - A tie-break never auto-confirms. Only payer resolution with high confidence AND a unique exact
    invoice set for that customer can move a payment to auto.
"""

from __future__ import annotations

from datetime import date

from .candidates import Customer, Invoice, open_invoices, subset_solutions
from .llm import Client, LLMUnavailable, mask

SYSTEM = (
    "You help an Indian small business match bank credits to customer invoices. "
    "You never compute or invent amounts. You only choose between options the user lists, "
    "using the bank narration text and business names. Reply with one JSON object only."
)


def _cands_text(sugg: list[dict], inv_by_id: dict[str, Invoice], cust_by_id: dict[str, Customer]) -> str:
    lines = []
    for n, s in enumerate(sugg):
        cust = cust_by_id.get(s.get("customer_id") or "", None)
        parts = []
        for a in s["allocations"]:
            inv = inv_by_id.get(a["invoice_id"])
            d = inv.invoice_date.isoformat() if inv else "?"
            parts.append(f"{a['invoice_id']} dated {d} for {a['amount'] / 100:,.2f}")
        lines.append(f"{n}. customer: {cust.name if cust else 'unknown'}; kind: {s['kind']}; "
                     f"invoices: {', '.join(parts) or 'none (advance)'}")
    return "\n".join(lines)


def refine(res: dict, invoices: list[Invoice], customers: list[Customer], client: Client) -> dict:
    """Return an updated copy of a review result. On any LLM failure, return it unchanged."""
    if res["status"] != "review" or not res.get("needs_llm") or not client.available:
        return res
    inv_by_id = {i.invoice_id: i for i in invoices}
    cust_by_id = {c.customer_id: c for c in customers}
    amount = res["amount"]
    on = date.fromisoformat(res["date"])
    narration = mask(res["narration"])
    out = dict(res)
    # What the reviewer sees: the code's own options in the code's order, and what the model made of them.
    out["llm"] = {"jobs": list(res["needs_llm"]), "ok": False, "code_suggestions": res["suggestions"],
                  "code_reason": res["reason"]}

    try:
        if "payer_resolution" in res["needs_llm"]:
            names = "\n".join(f"{c.customer_id}: {c.name}" for c in customers)
            cands = _cands_text(res["suggestions"], inv_by_id, cust_by_id)
            user = (
                f"Bank narration: {narration}\nAmount: {amount / 100:,.2f}\n\n"
                f"Customer list:\n{names}\n\n"
                f"Invoice sets that add up to this payment, found by code:\n{cands or 'none'}\n\n"
                "Which customer most likely sent this payment? The payer may be the owner's personal name, "
                "a sister concern, an abbreviation or a misspelling. If you cannot tell, use null.\n"
                'Reply as {"customer_id": "C07" or null, "confidence": "high" | "medium" | "low", '
                '"reason": "one short sentence for a bookkeeper"}'
            )
            ans = client.chat_json(SYSTEM, user)
            cid = ans.get("customer_id")
            conf = str(ans.get("confidence", "low")).lower()
            reason = str(ans.get("reason", ""))[:300]
            out["llm"].update(ok=True, job="payer_resolution", customer_id=cid if cid in cust_by_id else None,
                              customer_name=cust_by_id[cid].name if cid in cust_by_id else None,
                              confidence=conf, reason=reason, verdict="unsure")
            if cid in cust_by_id:
                pool = open_invoices(invoices, on, cid)
                sols = subset_solutions(amount, pool)
                ranked = [s for s in res["suggestions"] if s.get("customer_id") == cid]
                ranked += [s for s in res["suggestions"] if s.get("customer_id") != cid]
                out["suggestions"] = ranked[:3]
                out["customer_id"] = cid
                out["llm"]["verdict"] = "picked"
                if conf == "high" and len(sols) == 1:
                    sol = sols[0]
                    assert sum(i.balance for i in sol) == amount  # guardrail, checked in code
                    allocs = [{"invoice_id": i.invoice_id, "amount": i.balance} for i in sol]
                    out["llm"]["verdict"] = "auto"
                    out.update(status="auto", stage=4, allocations=allocs, confidence=0.8,
                               suggestions=[{"kind": "llm_payer", "customer_id": cid, "allocations": allocs,
                                             "reason": reason}] + out["suggestions"][:2],
                               reason=f"Payer resolved to {cust_by_id[cid].name} by the model ({reason}). "
                                      f"Code found exactly one invoice set for that customer adding up to the payment.")
                    return out
                if reason:
                    out["reason"] = f"{res['reason']} Model: {reason}"
            return out

        if "tie_break" in res["needs_llm"] and len(res["suggestions"]) > 1:
            cands = _cands_text(res["suggestions"], inv_by_id, cust_by_id)
            user = (
                f"Bank narration: {narration}\nAmount: {amount / 100:,.2f}\nPayment date: {res['date']}\n\n"
                f"Each option below adds up to the payment exactly (checked by code):\n{cands}\n\n"
                "Rank the options from most to least likely. Customers usually pay older invoices first. "
                "If nothing in the narration separates them, say so.\n"
                '{"ranking": [indexes], "distinguishable": true | false, "reason": "one short sentence"}'
            )
            ans = client.chat_json(SYSTEM, user)
            order = [i for i in ans.get("ranking", []) if isinstance(i, int) and 0 <= i < len(res["suggestions"])]
            order = list(dict.fromkeys(order)) + [i for i in range(len(res["suggestions"])) if i not in order]
            out["suggestions"] = [res["suggestions"][i] for i in order][:3]
            reason = str(ans.get("reason", ""))[:300]
            dist = bool(ans.get("distinguishable"))
            out["llm"].update(ok=True, job="tie_break", ranking=order, distinguishable=dist, reason=reason,
                              verdict="reranked" if dist and order[0] != 0 else "kept" if dist else "unsure")
            if reason:
                out["reason"] = f"{res['reason']} Model: {reason}"
            return out  # tie-breaks never auto-confirm
    except LLMUnavailable as e:
        out["llm"].update(ok=False, error=str(e)[:200])
        return out
    return out
