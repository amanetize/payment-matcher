"""Apply a column mapping and check it in code. A mapping is used only if it passes.

Statements, in order of strength:
  running balance   previous balance + credit - debit = balance on at least 98% of rows (per account)
  opening/closing   opening + all credits - all debits = closing, from the title or footer rows
A TOTAL row is also checked (each total against its own column), but it can only catch a misread: it sums
each column, so a swapped credit and debit still agree with it. It never makes a mapping strong.
Without a balance check the mapping is "weak": the parse checks passed, but nothing proves that credit and
debit are not swapped, so a person confirms the layout once.
Invoices: ids unique, amounts positive, dates parse, due date not before invoice date, and where taxable
and GST columns exist, taxable + GST = total.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date

from .mapping import Mapping
from .parse import DATE_ORDERS, drcr, parse_amount, parse_amount_suffix, parse_date
from .table import Table

BAL_TOL = 1  # paise


@dataclass
class Checked:
    ok: bool                      # usable
    strength: str                 # "strong", "weak" or "fail"
    checks: dict = field(default_factory=dict)
    problems: list[str] = field(default_factory=list)
    records: list[dict] = field(default_factory=list)
    date_order: str | None = None


def _money(m: Mapping, r: list[str]) -> tuple[int, int] | None:
    """(credit, debit) in paise for one row, or None if the row has no money."""
    c = lambda role: r[m.col(role)] if m.col(role) is not None else ""
    if m.col("credit_only") is not None:
        v = parse_amount(c("credit_only"))
        return None if v is None else (abs(v), 0)
    if m.col("credit") is not None or m.col("debit") is not None:
        cr, dr = parse_amount(c("credit")), parse_amount(c("debit"))
        if (cr or 0) and (dr or 0):
            return (-1, -1)  # both filled: a mapping error signal
        if not cr and not dr:
            return None
        return (abs(cr or 0), abs(dr or 0))
    if m.col("signed_amount") is not None:
        v = parse_amount(c("signed_amount"))
        if not v:
            return None
        return (v, 0) if v > 0 else (0, -v)
    if m.col("amount") is not None and m.col("drcr_marker") is not None:
        v, side = parse_amount(c("amount")), drcr(c("drcr_marker"))
        if not v or side is None:
            return None
        return (abs(v), 0) if side == "CR" else (0, abs(v))
    if m.col("amount_with_suffix") is not None:
        p = parse_amount_suffix(c("amount_with_suffix"))
        if not p:
            return None
        return (abs(p[0]), 0) if p[1] == "CR" else (0, abs(p[0]))
    return None


def _balance(m: Mapping, r: list[str]) -> int | None:
    if m.col("balance") is not None:
        return parse_amount(r[m.col("balance")])
    if m.col("balance_with_suffix") is not None:
        p = parse_amount_suffix(r[m.col("balance_with_suffix")])
        if p:
            return p[0] if p[1] == "CR" else -p[0]
        return parse_amount(r[m.col("balance_with_suffix")])
    return None


def _choose_order(values: list[str], forced: str | None) -> tuple[str | None, list[str]]:
    """Date order under which the dates parse and run in order. Returns (order, all orders that work)."""
    vals = [v for v in values if v.strip()]
    ok = []
    for o in DATE_ORDERS:
        ds = [parse_date(v, o) for v in vals]
        if not vals or sum(d is not None for d in ds) < 0.98 * len(vals):
            continue
        ds = [d for d in ds if d]
        up = sum(a <= b for a, b in zip(ds, ds[1:])) / max(1, len(ds) - 1)
        down = sum(a >= b for a, b in zip(ds, ds[1:])) / max(1, len(ds) - 1)
        if max(up, down) >= 0.95:
            ok.append(o)
    if forced in ok:
        return forced, ok
    if len(ok) > 1 and _same_dates(vals, ok):
        return ok[0], ok[:1]  # year-first, month names or serials: every order reads the same dates
    return (ok[0] if len(ok) == 1 else None), ok


def _same_dates(vals: list[str], orders: list[str]) -> bool:
    return all(len({parse_date(v, o) for o in orders}) == 1 for v in vals)


def _title_balances(t: Table, tail: list[list[str]]) -> tuple[int | None, int | None]:
    text = " ".join(" ".join(r) for r in t.title + tail).lower()
    op = re.search(r"opening\s+bal\w*\W*([-()\d,.]+)", text)
    cl = re.search(r"closing\s+bal\w*\W*([-()\d,.]+)", text)
    return (parse_amount(op.group(1)) if op else None, parse_amount(cl.group(1)) if cl else None)


def check_statement(t: Table, m: Mapping) -> Checked:
    probs: list[str] = []
    di = m.col("date")
    if di is None:
        return Checked(False, "fail", problems=["no date column"])
    if m.col("narration") is None:
        probs.append("no narration column")
    money_cols = {"credit", "debit", "signed_amount", "amount", "amount_with_suffix", "credit_only"} & set(m.roles)
    if not money_cols:
        return Checked(False, "fail", problems=["no amount column"])
    if "amount" in money_cols and m.col("drcr_marker") is None:
        return Checked(False, "fail", problems=["amount column without a Dr/Cr marker"])

    # data rows end where dates stop parsing; trailing rows are footer (totals, closing balance)
    order, orders = _choose_order([r[di] for r in t.rows if any(parse_date(r[di], o) for o in DATE_ORDERS)],
                                  m.date_order)
    if order is None:
        return Checked(False, "fail" if not orders else "weak",
                       problems=["dates do not parse in one order" if not orders else
                                 f"date order is ambiguous ({' or '.join(orders)})"], date_order=None)
    records, footer, bad_dates, both, cont = [], [], 0, 0, 0
    for i, r in enumerate(t.rows):
        d = parse_date(r[di], order)
        if d is None:
            if not r[di].strip() and m.col("narration") is not None and records and \
                    _money(m, r) is None and r[m.col("narration")]:
                records[-1]["narration"] += " " + r[m.col("narration")]  # wrapped narration line
                cont += 1
                continue
            if all(parse_date(x[di], order) is None for x in t.rows[i:]):
                footer = t.rows[i:]
                break
            bad_dates += 1
            continue
        mo = _money(m, r)
        if mo == (-1, -1):
            both += 1
            continue
        if mo is None:
            continue
        records.append({"date": d, "credit": mo[0], "debit": mo[1], "balance": _balance(m, r),
                        "narration": r[m.col("narration")] if m.col("narration") is not None else "",
                        "account": r[m.col("account")] if m.col("account") is not None else "",
                        "row": i})
    n = len(records)
    checks = {"rows": n, "bad_dates": bad_dates, "both_sides": both, "wrapped_lines": cont, "date_order": order}
    if n == 0:
        return Checked(False, "fail", checks, ["no transactions read"], date_order=order)
    if bad_dates > 0.02 * n:
        probs.append(f"{bad_dates} rows with unreadable dates")
    if both > 0.01 * n:
        probs.append(f"{both} rows with both credit and debit")
    if not all(date(1990, 1, 1) <= r["date"] <= date(2100, 1, 1) for r in records):
        probs.append("dates outside 1990 to 2100")

    strength = "weak"
    has_bal = any(r["balance"] is not None for r in records)
    if has_bal:
        groups: dict[str, list[dict]] = {}
        for r in records:
            groups.setdefault(r["account"], []).append(r)
        good = total = 0
        for g in groups.values():
            desc = len(g) > 1 and g[0]["date"] > g[-1]["date"]
            seq = list(reversed(g)) if desc else g
            for a, b in zip(seq, seq[1:]):
                if a["balance"] is None or b["balance"] is None:
                    continue
                total += 1
                good += abs(a["balance"] + b["credit"] - b["debit"] - b["balance"]) <= BAL_TOL
        share = good / total if total else 0.0
        checks["running_balance"] = round(share, 4)
        if total and share >= 0.98:
            strength = "strong"
        else:
            # A balance column that does not add up means the mapping is wrong. Nothing else can rescue it.
            probs.append(f"running balance holds on {share:.0%} of rows")
            checks["strength"] = "fail"
            return Checked(False, "fail", checks, probs, records, order)
    if strength != "strong":
        op, cl = _title_balances(t, footer)
        cr, dr = sum(r["credit"] for r in records), sum(r["debit"] for r in records)
        if op is not None and cl is not None:
            ok = abs(op + cr - dr - cl) <= BAL_TOL
            checks["opening_closing"] = ok
            if ok:
                strength = "strong"
            else:
                probs.append("opening + credits - debits does not equal closing balance")
        tot = [x for x in footer if any("total" in c.lower() for c in x)]
        if tot and m.col("credit") is not None and m.col("debit") is not None:
            # each total must sit in its own column: a swapped mapping puts the sums in the wrong columns
            row = tot[0]
            ok = parse_amount(row[m.col("credit")]) == cr and parse_amount(row[m.col("debit")]) == dr
            checks["totals_row"] = ok  # consistency only: it cannot tell credit from debit
            if not ok:
                probs.append("totals row does not match the sums of credits and debits")
    if strength == "weak":
        probs.append("nothing in the file to check the amounts against (no balance column, no opening and closing "
                     "balance, no totals row), so credit and debit need a person's confirmation")
    hard = [p for p in probs if not p.startswith("running balance") or strength != "strong"]
    if any(p.startswith(("opening", "totals", "running")) for p in hard) or bad_dates > 0.02 * n or both > 0.01 * n:
        strength = "fail"
    checks["strength"] = strength
    return Checked(strength != "fail", strength, checks, probs, records, order)


def check_invoices(t: Table, m: Mapping) -> Checked:
    need = ["invoice_id", "customer_name", "invoice_date", "amount"]
    missing = [x for x in need if m.col(x) is None]
    if missing:
        return Checked(False, "fail", problems=[f"no {', '.join(missing)} column"])
    di = m.col("invoice_date")
    order, orders = _choose_order([r[di] for r in t.rows if r[di].strip()], m.date_order)
    if order is None:
        # invoices are not always in date order; accept the single order under which all dates parse
        vals = [r[di] for r in t.rows if r[di].strip()]
        ok = [o for o in DATE_ORDERS if vals and all(parse_date(v, o) for v in vals)]
        if len(ok) == 1 or (ok and _same_dates(vals, ok)):
            order = ok[0]
        else:
            return Checked(False, "fail" if not ok else "weak",
                           problems=["invoice dates do not parse" if not ok else f"date order is ambiguous ({' or '.join(ok)})"])
    recs, probs = [], []
    ids = set()
    dup = bad = 0
    for i, r in enumerate(t.rows):
        if not any(r):
            continue
        inv = r[m.col("invoice_id")].strip()
        amt = parse_amount(r[m.col("amount")])
        d = parse_date(r[di], order)
        if not inv and amt is None:
            continue  # footer or blank
        if any("total" in c.lower() for c in r) and not inv:
            continue
        if inv in ids:
            dup += 1
        ids.add(inv)
        if amt is None or amt <= 0 or d is None or not r[m.col("customer_name")].strip():
            bad += 1
            continue
        rec = {"invoice_id": inv, "customer_name": r[m.col("customer_name")].strip(), "invoice_date": d, "amount": amt,
               "customer_id": r[m.col("customer_id")].strip() if m.col("customer_id") is not None else "",
               "due_date": parse_date(r[m.col("due_date")], order) if m.col("due_date") is not None else None}
        if m.col("taxable") is not None:
            rec["taxable"] = parse_amount(r[m.col("taxable")])
        if m.col("gst") is not None:
            rec["gst"] = parse_amount(r[m.col("gst")])
        recs.append(rec)
    n = len(recs)
    checks = {"rows": n, "duplicates": dup, "bad_rows": bad, "date_order": order}
    if not n:
        return Checked(False, "fail", checks, ["no invoices read"])
    if dup:
        probs.append(f"{dup} duplicate invoice ids")
    if bad > 0.01 * n:
        probs.append(f"{bad} rows without a valid amount, date or customer")
    if m.col("due_date") is not None:
        late = sum(1 for r in recs if r["due_date"] and r["due_date"] < r["invoice_date"])
        checks["due_before_invoice"] = late
        if late > 0.05 * n:
            probs.append("due dates before invoice dates: invoice and due date may be swapped")
    if m.col("customer_id") is not None:
        names = {r["customer_name"] for r in recs}
        codes = {r["customer_id"] for r in recs}
        if sum(any(ch.isdigit() for ch in x) for x in names) > 0.5 * len(names) and \
                sum(" " in x for x in codes) > 0.5 * len(codes):
            probs.append("customer name and id look swapped")
    if m.col("taxable") is not None and m.col("gst") is not None:
        okn = sum(1 for r in recs if r.get("taxable") is not None and r.get("gst") is not None and
                  abs(r["taxable"] + r["gst"] - r["amount"]) <= 100)
        checks["taxable_plus_gst"] = round(okn / n, 4)
        if okn < 0.98 * n:
            probs.append("taxable + GST does not equal the total")
    strength = "fail" if probs else "strong"
    checks["strength"] = strength
    return Checked(not probs, strength, checks, probs, recs, order)
