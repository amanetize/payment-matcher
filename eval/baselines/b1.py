"""B1 baseline: one LLM prompt per payment, with the compact open-invoice list. No code guardrail.

The model sees the same open invoices the rules engine had at that moment (its auto matches applied),
so B1 gets no information from ground truth.
"""

from __future__ import annotations

from engine.candidates import open_invoices
from engine.llm import Client, LLMUnavailable, mask
from engine.normalize import to_date, to_paise
from engine.pipeline import load_invoices, match_payment

SYSTEM = (
    "You match bank credits to customer invoices for an Indian small business. "
    "Reply with one JSON object only."
)


def b1_answer(pay: dict, open_invs, customers, client: Client) -> dict:
    amount = to_paise(pay["amount"])
    lines = "\n".join(f"{i.invoice_id} | {i.customer_name} | {i.invoice_date} | {i.balance / 100:.2f}" for i in open_invs)
    user = (
        f"Bank credit on {pay['date']}: {mask(pay['narration'])}, amount {amount / 100:.2f}\n\n"
        f"Open invoices (id | customer | date | balance):\n{lines}\n\n"
        "Which invoice(s) does this payment settle, and how much goes to each? It may cover several invoices, "
        "be short because of tax deducted or bank charges, be a part payment, an advance, or not an invoice "
        "payment at all (interest, refund, cash deposit).\n"
        '{"allocations": [{"invoice_id": "INV-1001", "amount": 1234.00}], '
        '"confidence": "high" | "medium" | "low", "reason": "one short sentence"}'
    )
    ans = client.chat_json(SYSTEM, user, max_tokens=500)
    allocs = []
    for a in ans.get("allocations") or []:
        try:
            allocs.append({"invoice_id": str(a["invoice_id"]).strip(), "amount": to_paise(a["amount"])})
        except (KeyError, TypeError, ValueError, ArithmeticError):
            continue
    conf = str(ans.get("confidence", "low")).lower()
    status = "unmatched" if not allocs else ("auto" if conf == "high" else "review")
    known = {i.invoice_id for i in open_invs}
    return {
        "payment_id": pay["payment_id"], "status": status, "allocations": allocs if status == "auto" else [],
        "suggestions": [{"kind": "b1", "allocations": allocs}] if allocs else [],
        "reason": str(ans.get("reason", ""))[:300], "confidence_label": conf,
        "sum_matches": sum(a["amount"] for a in allocs) == amount,
        "unknown_invoice": any(a["invoice_id"] not in known for a in allocs),
        "narration": pay["narration"], "amount": amount, "needs_llm": ["b1"],
    }


def run_b1(invoice_rows: list[dict], bank_rows: list[dict], sample_ids: set[str], client: Client) -> list[dict]:
    invoices, customers = load_invoices(invoice_rows)
    by_id = {i.invoice_id: i for i in invoices}
    out = []
    for pay in sorted(bank_rows, key=lambda r: (to_date(r["date"]), r["payment_id"])):
        if pay["payment_id"] in sample_ids:
            open_invs = open_invoices(invoices, to_date(pay["date"]))
            try:
                out.append(b1_answer(pay, open_invs, customers, client))
            except LLMUnavailable as e:
                out.append({"payment_id": pay["payment_id"], "status": "unmatched", "allocations": [],
                            "suggestions": [], "reason": f"LLM error: {e}"[:200], "error": True,
                            "narration": pay["narration"], "amount": to_paise(pay["amount"]), "needs_llm": ["b1"]})
        # keep the shared open-invoice state moving with the rules engine's auto matches
        r = match_payment(pay, invoices, customers, "final")
        if r["status"] == "auto":
            for a in r["allocations"]:
                by_id[a["invoice_id"]].balance -= a["amount"]
    return out
