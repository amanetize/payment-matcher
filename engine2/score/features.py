"""Features of one proposal (a payment and one suggested invoice set), for the learned scorer.

Everything here is computed in code from the payment, the suggestion and the open invoices. Nothing
here decides; the scorer turns these into a probability and the router compares it with a threshold.
"""

from __future__ import annotations

import math
import re

from engine.normalize import name_score

KINDS = ["reference", "exact_amount", "single", "lump_sum", "unresolved_payer", "llm_payer", "deduction",
         "bank_charges", "partial", "overpayment", "advance"]
EXACT_KINDS = {"reference", "exact_amount", "single", "lump_sum", "unresolved_payer", "llm_payer"}
RESOLVED = ["upi_prefix", "payer_prefix", "memory", "v1", "ambiguous_prefix", "alias", "none"]
CHANNELS = ["UPI", "NEFT", "IMPS", "RTGS", "OTHER"]


def _sum(s: dict) -> int:
    return sum(a["amount"] for a in s["allocations"])


def proposal_features(r: dict, idx: int, invoices: dict, names: dict, prefix_hits) -> dict[str, float]:
    """r: a result from the matcher (status, stage, suggestions, payer_read...). idx: which suggestion.
    invoices: invoice_id -> Invoice. names: customer_id -> name. prefix_hits(text, min_len) -> set of ids."""
    s = r["suggestions"][idx]
    amt = r["amount"]
    f: dict[str, float] = {"bias": 1.0}
    f[f"kind_{s['kind']}" if s["kind"] in KINDS else "kind_other"] = 1.0
    f[f"stage_{r['stage']}" if r["stage"] is not None else "stage_none"] = 1.0
    f[f"pos_{min(idx, 2)}"] = 1.0
    n = len(r["suggestions"])
    f[f"n_sugg_{min(n, 3)}"] = 1.0
    exact = [x for x in r["suggestions"] if _sum(x) == amt]
    f[f"n_exact_{min(len(exact), 3)}"] = 1.0
    is_exact = _sum(s) == amt
    f["is_exact"] = float(is_exact)
    f["residual_rel"] = max(-1.0, min(1.0, (amt - _sum(s)) / amt)) if amt else 0.0
    k = len(s["allocations"])
    f["set_size"] = min(k, 6) / 6
    f["single_invoice"] = float(k == 1)
    # who paid
    f["payer_confident"] = float(bool(r.get("payer_confident")))
    rb = (r.get("payer_read") or {}).get("resolved_by") or ("v1" if r.get("payer_confident") else "none")
    rb = "memory" if rb.startswith("memory") else rb
    f[f"resolved_{rb if rb in RESOLVED else 'none'}"] = 1.0
    cid = s.get("customer_id")
    f["cand_is_payer_customer"] = float(bool(cid) and cid == r.get("customer_id"))
    payer = (r.get("payer_read") or {}).get("text") or r.get("payer") or ""
    f["cand_name_score"] = name_score(payer, names.get(cid, "")) if payer and cid else 0.0
    hits = prefix_hits(payer, 3) if payer else set()
    f["cand_prefix_hit"] = float(cid in hits)
    f["prefix_ambiguous"] = float(len(hits) > 1)
    # the invoices
    invs = [invoices[a["invoice_id"]] for a in s["allocations"] if a["invoice_id"] in invoices]
    if invs:
        from datetime import date
        pd = date.fromisoformat(r["date"])
        ages = [(pd - i.invoice_date).days for i in invs]
        f["age_oldest"] = max(-1.0, min(2.0, max(ages) / 90))
        f["age_newest"] = max(-1.0, min(2.0, min(ages) / 90))
        f["paid_before_invoice"] = float(min(ages) < 0)
        owners = {i.customer_id for i in invs}
        f["one_customer"] = float(len(owners) == 1)
    # the payment
    f["round_1000"] = float(amt % 100_000 == 0)
    f["round_500"] = float(amt % 50_000 == 0)
    f["log_amount"] = math.log10(max(amt, 100)) / 8
    ch = r.get("channel") or "OTHER"
    f[f"channel_{ch if ch in CHANNELS else 'OTHER'}"] = 1.0
    refs = r.get("refs") or []
    f["has_refs"] = float(bool(refs))
    if refs and invs:
        nums = {re.sub(r"\D", "", i.invoice_id).lstrip("0") for i in invs}
        f["ref_in_set"] = float(any(x.lstrip("0") in nums for x in refs))
    # what the code stages concluded (stacking: the model may learn where v1's rules are right)
    f["code_auto"] = float(r.get("code_status") == "auto")
    f["code_confidence"] = float(r.get("code_confidence") or 0.0)
    # interactions that carry the known failure modes
    f["round_x_single_exact"] = f["round_1000"] * f["single_invoice"] * f["is_exact"]
    f["ambiguous_x_exact"] = f["prefix_ambiguous"] * f["is_exact"]
    f["unconfident_x_lump"] = (1 - f["payer_confident"]) * f.get("kind_lump_sum", 0.0)
    return f


def eligible(r: dict, idx: int) -> bool:
    """Code check before any probability: only a set that adds up exactly to the payment can be auto."""
    s = r["suggestions"][idx]
    return s["kind"] in EXACT_KINDS and _sum(s) == r["amount"] and bool(s["allocations"])
