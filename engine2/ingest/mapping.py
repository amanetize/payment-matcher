"""Column mapping: which column of an uploaded file plays which role.

Two proposers, the same output shape (one role per column):
  T0, code: header synonyms plus what the values look like (dates, amounts, Cr/Dr markers, text).
  T1 or T2, a model through the harness router, given the header and 5 masked sample rows.
Neither is trusted: every mapping is applied and checked in validate.py before anything uses it.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from engine.llm import mask

from ..harness.contracts import Contract
from .parse import drcr, is_date, parse_amount, parse_amount_suffix
from .table import Table, norm_label

STATEMENT_ROLES = ["date", "value_date", "narration", "credit", "debit", "signed_amount", "amount", "drcr_marker",
                   "amount_with_suffix", "balance", "balance_with_suffix", "ref", "account", "payment_id", "ignore"]
INVOICE_ROLES = ["invoice_id", "customer_id", "customer_name", "invoice_date", "due_date", "amount", "taxable", "gst",
                 "ignore"]

SYN = {
    "statement": {
        "value_date": ["value date", "value dt", "val date"],
        "date": ["date", "txn date", "transaction date", "tran date", "trans date", "posting date", "post date",
                 "booking date", "dt"],
        "narration": ["narration", "description", "particulars", "particular", "details", "transaction details",
                      "remarks", "remark", "transaction remarks", "transaction description", "narrative", "memo"],
        "credit": ["credit", "credits", "deposit", "deposits", "deposit amt", "deposit amount", "credit amount",
                   "credit amt", "cr", "cr amount", "paid in", "money in", "receipts", "inflow"],
        "debit": ["debit", "debits", "withdrawal", "withdrawals", "withdrawal amt", "withdrawal amount",
                  "debit amount", "debit amt", "dr", "dr amount", "paid out", "money out", "outflow"],
        "balance": ["balance", "closing balance", "running balance", "available balance", "bal", "balance amt",
                    "balance amount", "balance inr", "closing bal"],
        "ref": ["chq no", "cheque no", "chq ref no", "ref no", "reference", "ref", "utr", "chq", "cheque number",
                "instrument no", "chq ref", "reference no", "cheque ref no"],
        "drcr_marker": ["dr cr", "cr dr", "type", "txn type", "debit credit", "credit debit", "d c", "c d"],
        "amount": ["amount", "txn amount", "transaction amount", "amount inr", "amt", "amount rs"],
        "account": ["account no", "account number", "account", "a c no", "ac no"],
        "payment_id": ["payment id", "txn id", "transaction id"],
    },
    "invoices": {
        "invoice_id": ["invoice id", "invoice no", "invoice number", "inv no", "bill no", "bill number", "voucher no",
                       "document no", "invoice"],
        "customer_id": ["customer id", "customer code", "party code", "client id", "client code", "ledger code"],
        "customer_name": ["customer name", "customer", "party name", "party", "client", "client name", "buyer",
                          "ledger name", "name"],
        "invoice_date": ["invoice date", "bill date", "date", "inv date", "voucher date", "document date"],
        "due_date": ["due date", "due on", "payment due"],
        "amount": ["amount", "total", "invoice total", "grand total", "invoice amount", "bill amount", "total amount",
                   "net amount", "amount inr"],
        "taxable": ["taxable value", "taxable", "taxable amount", "base amount", "assessable value"],
        "gst": ["gst", "tax", "gst amount", "igst", "total tax", "tax amount"],
    },
}
NEEDS = {"date": "date", "value_date": "date", "invoice_date": "date", "due_date": "date",
         "credit": "amount", "debit": "amount", "signed_amount": "amount", "amount": "amount", "balance": "amount",
         "taxable": "amount", "gst": "amount", "amount_with_suffix": "suffix", "balance_with_suffix": "suffix",
         "drcr_marker": "marker", "narration": "text", "customer_name": "text"}


@dataclass
class Mapping:
    kind: str                     # "statement" or "invoices"
    roles: list[str]
    source: str                   # "canonical", "template", "T0", "T1", "T2", "person"
    date_order: str | None = None
    notes: list[str] = field(default_factory=list)

    def col(self, role: str) -> int | None:
        return self.roles.index(role) if role in self.roles else None

    def as_dict(self, header: list[str]) -> dict:
        return {"kind": self.kind, "source": self.source, "date_order": self.date_order,
                "columns": [{"header": h, "role": r} for h, r in zip(header, self.roles)], "notes": self.notes}


def column_kind(values: list[str]) -> dict:
    vals = [v for v in values if v.strip()]
    n = len(vals)
    if not n or n < 0.05 * max(1, len(values)):
        return {"kind": "empty", "fill": n / max(1, len(values))}
    share = lambda f: sum(1 for v in vals if f(v)) / n
    info = {"fill": n / len(values), "avg_len": sum(len(v) for v in vals) / n,
            "negatives": any((parse_amount(v) or 0) < 0 for v in vals)}
    if share(lambda v: drcr(v) is not None) >= 0.95:
        info["kind"] = "marker"
    elif share(lambda v: parse_amount_suffix(v) is not None) >= 0.9:
        info["kind"] = "suffix"
    elif share(is_date) >= 0.9 and not share(lambda v: v.replace(".", "").isdigit() and len(v) < 5) > 0.5:
        info["kind"] = "date"
    elif share(lambda v: parse_amount(v) is not None) >= 0.9:
        info["kind"] = "amount"
    else:
        info["kind"] = "text"
    return info


def _syn_score(label: str, role: str, kind: str) -> int:
    lab = norm_label(label)
    best = 0
    for s in SYN[kind].get(role, []):
        if lab == s:
            best = max(best, 3)
        elif f" {s} " in f" {lab} ":
            best = max(best, 2 if len(s) > 3 else 1)
    return best


def propose_t0(t: Table, kind: str) -> Mapping:
    sample = t.rows[:400]
    cols = [[r[j] for r in sample] for j in range(len(t.header))]
    kinds = [column_kind(c) for c in cols]
    roles = ["ignore"] * len(t.header)
    roles_list = STATEMENT_ROLES if kind == "statement" else INVOICE_ROLES
    # 1. header synonyms, checked against what the values look like
    cand = []
    for j, h in enumerate(t.header):
        for role in roles_list:
            if role == "ignore":
                continue
            sc = _syn_score(h, role, kind)
            need = NEEDS.get(role)
            if sc and (need is None or need == kinds[j]["kind"] or
                       (need == "text" and kinds[j]["kind"] == "text") or
                       (role in ("amount", "balance") and kinds[j]["kind"] == "suffix")):
                cand.append((sc, -j, j, role))
    used_roles, used_cols = set(), set()
    for sc, _, j, role in sorted(cand, reverse=True):
        if j in used_cols or role in used_roles:
            continue
        roles[j] = role
        used_cols.add(j)
        used_roles.add(role)
    notes = []
    if kind == "statement":
        # amount columns refined by what they hold
        for j, r in enumerate(roles):
            if r == "amount" and kinds[j]["kind"] == "suffix":
                roles[j] = "amount_with_suffix"
            elif r == "balance" and kinds[j]["kind"] == "suffix":
                roles[j] = "balance_with_suffix"
            elif r == "amount" and "drcr_marker" not in roles and kinds[j].get("negatives"):
                roles[j] = "signed_amount"
        # 2. fill gaps from values
        if "date" not in roles:
            ds = [j for j in range(len(roles)) if roles[j] == "ignore" and kinds[j]["kind"] == "date"]
            if ds:
                roles[ds[0]] = "date"
                notes.append("date column chosen by its values")
        if "narration" not in roles:
            ts = sorted([j for j in range(len(roles)) if roles[j] == "ignore" and kinds[j]["kind"] == "text"],
                        key=lambda j: -kinds[j]["avg_len"])
            if ts:
                roles[ts[0]] = "narration"
                notes.append("narration chosen as the longest text column")
        if "drcr_marker" not in roles:
            ms = [j for j in range(len(roles)) if roles[j] == "ignore" and kinds[j]["kind"] == "marker"]
            if ms:
                roles[ms[0]] = "drcr_marker"
        money = {"credit", "debit", "signed_amount", "amount", "amount_with_suffix"} & set(roles)
        if not money:
            nums = [j for j in range(len(roles)) if roles[j] == "ignore" and kinds[j]["kind"] == "amount"]
            if len(nums) == 1 and kinds[nums[0]].get("negatives"):
                roles[nums[0]] = "signed_amount"
                notes.append("signed amount chosen by its values")
            elif len(nums) >= 2:
                notes.append("unlabelled amount columns: credit and debit need checking")
        if "amount" in roles and "drcr_marker" not in roles:
            j = roles.index("amount")
            roles[j] = "signed_amount" if kinds[j].get("negatives") else "amount"
    else:
        if "invoice_date" not in roles:
            ds = [j for j in range(len(roles)) if roles[j] == "ignore" and kinds[j]["kind"] == "date"]
            if ds:
                roles[ds[0]] = "invoice_date"
    return Mapping(kind=kind, roles=roles, source="T0", notes=notes)


CANONICAL = {
    "statement": ["payment_id", "date", "narration", "amount"],
    "invoices": ["invoice_id", "customer_id", "customer_name", "invoice_date", "amount"],
}


def canonical(t: Table, kind: str) -> Mapping | None:
    """v1's own CSV format, read as before (credits only for statements)."""
    labels = [h.strip().lower() for h in t.header]
    if not set(CANONICAL[kind]) <= set(labels):
        return None
    roles = [lab if lab in CANONICAL[kind] or lab == "due_date" else "ignore" for lab in labels]
    if kind == "statement":
        roles = ["credit_only" if r == "amount" else r for r in roles]
    return Mapping(kind=kind, roles=roles, source="canonical", date_order="ymd")


# ---------- model proposer (T1, then T2) ----------

def mapping_contract(kind: str) -> Contract:
    roles = STATEMENT_ROLES if kind == "statement" else INVOICE_ROLES
    return Contract(name=f"map_{kind}_columns", version="v1", enforce=True,
                    schema={"type": "object", "required": ["roles"],
                            "properties": {"roles": {"type": "array", "items": {"enum": roles}},
                                           "date_order": {"enum": ["ymd", "dmy", "mdy", "unknown"]}}})


MAP_SYSTEM = ("You map the columns of an uploaded {what} to a fixed list of roles. You never compute or change "
              "amounts and you never invent columns. Use 'ignore' for any column that fits no role. Reply with one "
              "JSON object only.")


def mapping_prompt(t: Table, kind: str, problems: list[str] | None = None) -> tuple[str, str]:
    roles = STATEMENT_ROLES if kind == "statement" else INVOICE_ROLES
    what = "bank statement" if kind == "statement" else "invoice list"
    head = "\n".join(f"{j}: {mask(h)}" for j, h in enumerate(t.header))
    rows = "\n".join(" | ".join(mask(c) for c in r) for r in t.rows[:5])
    user = (f"Columns, by position:\n{head}\n\nFirst rows (account numbers and long references masked):\n{rows}\n\n"
            f"Allowed roles: {', '.join(roles)}.\n"
            + ("Roles for statements: credit and debit are separate money columns; signed_amount is one column with "
               "debits negative; amount goes with a drcr_marker column; amount_with_suffix is like '1,200.00 Cr'.\n"
               if kind == "statement" else "")
            + (f"A previous mapping failed these checks: {'; '.join(problems)}.\n" if problems else "")
            + f'Reply as {{"roles": [one role per column, {len(t.header)} in all], "date_order": "ymd" | "dmy" | "mdy" | "unknown"}}')
    return MAP_SYSTEM.format(what=what), user


def propose_model(t: Table, kind: str, router, tier: str, problems: list[str] | None = None) -> Mapping:
    system, user = mapping_prompt(t, kind, problems)
    ans = router.call(tier, mapping_contract(kind), system, user, max_tokens=400)
    roles = ans["roles"]
    if len(roles) != len(t.header):
        raise ValueError(f"model gave {len(roles)} roles for {len(t.header)} columns")
    order = ans.get("date_order")
    return Mapping(kind=kind, roles=list(roles), source=tier, date_order=None if order in (None, "unknown") else order)
