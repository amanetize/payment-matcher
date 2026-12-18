"""Generator v2: easy, medium and hard ledgers, with bank text shaped by real statistics.

Usage: python -m eval.gen2                          (all profiles, train and val seeds)
       python -m eval.gen2 --profile hard --seed 201
       python -m eval.gen2 --split test --final-test   (test ledgers: the final run only, logged)

The ledger itself (invoices, which payment pays what, scenarios, ground truth) comes from the v1
generator (eval/generate.py, tier 1, 2 or 3 for easy, medium, hard). Generator v2 re-renders the bank
side:
  - Narrations follow layouts seen in real statements, with lengths, field width, payer length and
    reference length taken from eval/real/stats_train.json (train families only).
  - Every customer, proprietor and sister concern has stable account numbers and UPI IDs, shown the way
    real lines show them (last 4 digits, sometimes a full UPI ID). One pair of related customers shares
    an account in the hard profile.
  - Each ledger is also written as a full statement (credits, debits, running balance) in one of several
    file layouts, and its invoices in one of several export layouts, with the true column roles in
    layouts/layout.json for the ingest eval.
The canonical invoices.csv and bank.csv are always written too, so v1 can run on every ledger.

What is assumed, not measured: the channel mix (the only real family so far is pre-UPI), the debit
lines, and the file layouts. See docs/v2-log.md.
"""

from __future__ import annotations

import argparse
import csv
import json
import random
import re
from datetime import date, timedelta
from pathlib import Path

from eval import generate as g1
from eval.splits import SYNTH_V2, guard, split_of_seed

DATA_DIR = Path(__file__).parent / "data" / "v2"
STATS = Path(__file__).parent / "real" / "stats_train.json"
VERSION = "gen2.0"

PROFILES = {
    "easy": dict(tier=1, text="clean", layouts=["L1"], invoice_layouts=["canonical"]),
    "medium": dict(tier=2, text="real_width", layouts=["L1", "L2", "L4"], invoice_layouts=["canonical", "no_customer_id"]),
    "hard": dict(tier=3, text="real", layouts=["L1", "L2", "L3", "L4", "L5", "L6", "L7", "L8"],
                 invoice_layouts=["canonical", "no_customer_id", "gst"]),
}
# Assumed until recent, UPI-heavy real families are added: the only real family is from 2015 to 2019.
CHANNELS = {"UPI": 0.45, "NEFT": 0.30, "IMPS": 0.12, "RTGS": 0.05, "TRF": 0.08}
HANDLES = ["@okhdfcbank", "@oksbi", "@ybl", "@paytm", "@okicici", "@axl"]


def load_stats() -> dict:
    s = json.load(open(STATS))
    fam = s["per_family"]
    # Each family counts equally; with one family this is that family.
    first = fam[sorted(fam)[0]]
    return {"field_width": first["field_width"], "wire_payer_len": first["wire_payer_length"],
            "utr_len": first["utr_length"], "families": sorted(fam), "warning": s.get("warning")}


def from_quantiles(q: dict, rng: random.Random) -> int:
    knots = [(0.0, q["p10"]), (0.1, q["p10"]), (0.25, q["p25"]), (0.5, q["p50"]), (0.75, q["p75"]),
             (0.9, q["p90"]), (1.0, q["max"])]
    u = rng.random()
    for (u0, v0), (u1, v1) in zip(knots, knots[1:]):
        if u <= u1:
            return round(v0 + (v1 - v0) * ((u - u0) / (u1 - u0) if u1 > u0 else 0))
    return q["max"]


def _slug(name: str) -> str:
    return re.sub(r"[^a-z]", "", name.lower())


def make_tokens(seed: int, customers: list[dict], profile: str) -> dict:
    """Stable accounts and UPI IDs per party. Keys: customer name, proprietor name, sister name (upper)."""
    rng = random.Random(f"tokens-{seed}-{profile}")
    toks = {}
    for c in customers:
        for role in ("name", "proprietor", "sister"):
            party = c[role].upper()
            n_acc = 2 if role == "name" and rng.random() < 0.2 else 1
            toks[party] = {"customer_id": c["customer_id"], "role": role,
                           "accounts": [str(rng.randint(10**13, 10**14 - 1)) for _ in range(n_acc)],
                           "vpa": _slug(c[role])[:10] + rng.choice(HANDLES)}
    if profile == "hard" and len(customers) >= 4:
        a, b = customers[2]["name"].upper(), customers[3]["name"].upper()
        toks[b]["accounts"][0] = toks[a]["accounts"][0]  # related businesses paying from one account
        toks[b]["shared_with"] = toks[a]["customer_id"]
    return toks


def _party(p: dict, cust: dict | None) -> str | None:
    if cust is None:
        return None
    payer = (p.get("payer") or "").upper()
    for role in ("proprietor", "sister"):
        if payer == cust[role].upper():
            return cust[role].upper()
    return cust["name"].upper()


def _utr(rng: random.Random, n: int) -> str:
    return rng.choice(g1.BANKS) + rng.choice("NHFR") + "".join(rng.choice("0123456789") for _ in range(n - 5))


def _short_payer(payer: str, rng: random.Random, q: dict) -> str:
    target = max(2, from_quantiles(q, rng))
    return payer.replace(" ", "")[:target]


def render(profile: str, p: dict, tok: dict | None, rng: random.Random, st: dict) -> tuple[str, dict]:
    """Bank narration for one credit, and the facts it shows (for the truth file)."""
    mode = PROFILES[profile]["text"]
    width = st["field_width"]
    if p["scenario"] == "non_invoice":
        if mode == "clean":
            return p["narration"], {}
        d = p["date"].strftime("%d%m%y")
        n = rng.choice([f"CASHDEP/{rng.choice(g1.BRANCHES)}/{rng.choice(['SELF', 'BY CASH', 'COLLECT'])}",
                        f"{rng.choice(['VISA', 'RUPAY', 'MASTER'])} POS ACQ SETTL {d}",
                        f"INT CR QTR {d}", p["narration"]])
        return n[:width].rstrip(" -/"), {}
    channel = rng.choices(list(CHANNELS), list(CHANNELS.values()))[0]
    payer = (p.get("payer") or "").upper()
    acct = rng.choice(tok["accounts"]) if tok else str(rng.randint(10**13, 10**14 - 1))
    vpa = tok["vpa"] if tok else _slug(payer)[:10] + "@ybl"
    rrn = str(rng.randint(10**11, 10**12 - 1))
    utr = _utr(rng, from_quantiles(st["utr_len"], rng))
    remark = ""
    if p.get("refs"):
        nums = [r.split("-")[1] for r in p["refs"]]
        remark = rng.choice(["INV-{}", "INV {}", "INV{}", "BILL {}"]).format(nums[0]) + "".join(" " + x for x in nums[1:])
    elif mode != "real" or (channel == "UPI" and rng.random() < 0.3):
        remark = rng.choice(g1.REMARKS)  # real NEFT, RTGS and IMPS lines carry no free-text remark
    if mode == "real":
        shown = _short_payer(payer, rng, st["wire_payer_len"])
        n = {"UPI": f"UPI/{rrn}/{shown}/{vpa}" + (f"/{remark}" if remark else ""),
             "NEFT": rng.choice([f"NEFT/{utr}/{shown}", f"NEFT-{utr}-{shown}"]) + (f"/{remark}" if remark else ""),
             "IMPS": f"IMPS {rrn} FROM {shown}" + (f" {remark}" if remark else ""),
             "RTGS": f"RTGS/{utr}/{shown}" + (f"/{remark}" if remark else ""),
             "TRF": f"TRF FROM {shown}" + (f" {remark}" if remark else "")}[channel]
    else:
        shown = payer[:22]
        n = {"UPI": f"UPI/{rrn}/{shown}/{vpa}/{remark}",
             "NEFT": f"NEFT-{utr}-{shown}-{remark}-XXXXXX{acct[-4:]}",
             "IMPS": f"IMPS/P2A/{rrn}/{shown}/{remark}",
             "RTGS": f"RTGS/{utr}/{shown}/{remark}",
             "TRF": f"TRF FROM {shown} {remark}"}[channel].rstrip(" /-")
    if mode in ("real", "real_width"):
        n = n[:width].rstrip(" -/")
    facts = {"channel": channel, "payer_shown": shown, "account_last4": acct[-4:], "vpa": vpa,
             "vpa_shown": channel == "UPI" and vpa in n, "refs_shown": bool(remark and p.get("refs") and remark[:6] in n)}
    return n, facts


# ---------- statement and invoice file layouts ----------

def inr_commas(paise: int) -> str:
    r, ps = divmod(abs(paise), 100)
    s = str(r)
    if len(s) > 3:
        head, tail = s[:-3], s[-3:]
        head = ",".join(re.findall(r"\d{1,2}(?=(?:\d{2})*$)", head))
        s = head + "," + tail
    return ("-" if paise < 0 else "") + f"{s}.{ps:02d}"


def plain(paise: int) -> str:
    return f"{paise / 100:.2f}"


DEBIT_KINDS = [("NEFT/{utr}/{v}", "supplier"), ("SALARY {m}", "salary"), ("RENT {m}", "rent"),
               ("GST PMT CIN{n}", "tax"), ("CHRG SMS {m}", "charges"), ("ATM WDL {b}", "cash")]
VENDORS = ["ACME METALS", "SHREE POLY", "OM LOGISTICS", "JAI PACK", "NEW ERA PRINT", "SAI TRADERS"]


def statement_rows(credits: list[dict], seed: int) -> tuple[list[dict], int]:
    """Credits plus synthetic debits, by date, with a running balance. Returns (rows, opening balance)."""
    rng = random.Random(f"debits-{seed}")
    days = sorted({c["date"] for c in credits})
    start, end = days[0], days[-1]
    debits = []
    d = start
    while d <= end:
        for _ in range(rng.randint(1, 4)):
            tmpl, kind = rng.choice(DEBIT_KINDS)
            amt = {"supplier": rng.randint(5_000, 300_000), "salary": rng.randint(20_000, 90_000),
                   "rent": rng.randint(15_000, 60_000), "tax": rng.randint(5_000, 80_000),
                   "charges": rng.randint(10, 60), "cash": rng.randint(1, 20) * 500}[kind] * 100
            debits.append({"date": d + timedelta(days=rng.randint(0, 6)),
                           "narration": tmpl.format(utr=_utr(rng, 16), v=rng.choice(VENDORS), m=d.strftime("%b%y").upper(),
                                                    n=rng.randint(10**8, 10**9 - 1), b=rng.choice(g1.BRANCHES))[:32],
                           "credit": 0, "debit": amt, "payment_id": None})
        d += timedelta(days=7)
    opening = sum(x["debit"] for x in debits) // 2 + rng.randint(5, 50) * 100_000_00
    rows = sorted([{**c, "debit": 0} for c in credits] + debits,
                  key=lambda r: (r["date"], r["payment_id"] is None, r["payment_id"] or ""))
    bal = opening
    for r in rows:
        bal += r["credit"] - r["debit"]
        r["balance"] = bal
    return rows, opening


def _d(d: date, fmt: str) -> str:
    return {"iso": d.isoformat(), "dmy": d.strftime("%d/%m/%Y"), "dmonY": d.strftime("%d-%b-%Y"),
            "mdy": d.strftime("%m/%d/%Y")}[fmt]


def write_statement(layout: str, rows: list[dict], opening: int, out: Path, rng: random.Random) -> dict:
    """Write layouts/statement.csv in one layout. Returns the layout truth."""
    title, totals = [], []
    if layout == "L1":
        header = ["Date", "Description", "Credit", "Debit", "Balance"]
        body = [[_d(r["date"], "iso"), r["narration"], plain(r["credit"]) if r["credit"] else "",
                 plain(r["debit"]) if r["debit"] else "", plain(r["balance"])] for r in rows]
        roles = ["date", "narration", "credit", "debit", "balance"]
        meta = dict(date_format="iso", sign_convention="separate_debit_credit")
    elif layout == "L2":
        header = ["Txn Date", "Narration", "Amount", "Balance"]
        body = [[_d(r["date"], "dmy"), r["narration"], plain(r["credit"] - r["debit"]), plain(r["balance"])] for r in rows]
        roles = ["date", "narration", "signed_amount", "balance"]
        meta = dict(date_format="dmy", sign_convention="signed_debits_negative")
    elif layout == "L3":
        header = ["Date", "Particulars", "Amount", "Dr/Cr", "Balance"]
        body = [[_d(r["date"], "dmonY"), r["narration"], plain(r["credit"] or r["debit"]),
                 "CR" if r["credit"] else "DR", plain(r["balance"])] for r in rows]
        roles = ["date", "narration", "amount", "drcr_marker", "balance"]
        meta = dict(date_format="dmonY", sign_convention="drcr_marker_column")
    elif layout == "L4":
        title = [["STATEMENT OF ACCOUNT"], [f"Account No: XXXXXXXX{rng.randint(1000, 9999)}"],
                 [f"Period: {_d(rows[0]['date'], 'dmy')} to {_d(rows[-1]['date'], 'dmy')}"], []]
        header = ["Date", "Narration", "Chq./Ref.No.", "Withdrawal Amt.", "Deposit Amt.", "Closing Balance"]
        body = [[_d(r["date"], "dmy"), r["narration"], str(rng.randint(10**5, 10**6 - 1)) if r["debit"] and rng.random() < 0.2 else "",
                 plain(r["debit"]) if r["debit"] else "", plain(r["credit"]) if r["credit"] else "", plain(r["balance"])] for r in rows]
        totals = [["", "TOTAL", "", plain(sum(r["debit"] for r in rows)), plain(sum(r["credit"] for r in rows)), ""]]
        roles = ["date", "narration", "ref", "debit", "credit", "balance"]
        meta = dict(date_format="dmy", sign_convention="separate_debit_credit")
    elif layout == "L5":
        header = ["Value Date", "Txn Date", "Description", "Withdrawals", "Deposits", "Balance"]
        body = [[_d(r["date"] + timedelta(days=rng.choice([0, 0, 1])), "dmy"), _d(r["date"], "dmy"), r["narration"],
                 inr_commas(r["debit"]) if r["debit"] else "", inr_commas(r["credit"]) if r["credit"] else "",
                 inr_commas(r["balance"])] for r in rows]
        roles = ["value_date", "date", "narration", "debit", "credit", "balance"]
        meta = dict(date_format="dmy", sign_convention="separate_debit_credit", number_format="indian_commas")
    elif layout == "L6":
        header = ["Posting Date", "Details", "Debit", "Credit", "Balance"]
        body = [[_d(r["date"], "mdy"), r["narration"], plain(r["debit"]) if r["debit"] else "",
                 plain(r["credit"]) if r["credit"] else "", plain(r["balance"])] for r in rows]
        roles = ["date", "narration", "debit", "credit", "balance"]
        meta = dict(date_format="mdy", sign_convention="separate_debit_credit")
    elif layout == "L7":
        header = ["Date", "Remarks", "Amount", "Balance"]
        body = [[_d(r["date"], "dmy"), r["narration"], inr_commas(r["credit"] or r["debit"]) + (" Cr" if r["credit"] else " Dr"),
                 inr_commas(r["balance"]) + " Cr"] for r in rows]
        roles = ["date", "narration", "amount_with_suffix", "balance_with_suffix"]
        meta = dict(date_format="dmy", sign_convention="cr_dr_suffix", number_format="indian_commas")
    elif layout == "L8":
        closing = rows[-1]["balance"]
        title = [["Account statement"], [f"Opening balance: {plain(opening)}"], [f"Closing balance: {plain(closing)}"], []]
        header = ["Date", "Transaction Details", "Deposit", "Withdrawal"]
        body = [[_d(r["date"], "dmonY"), r["narration"], plain(r["credit"]) if r["credit"] else "",
                 plain(r["debit"]) if r["debit"] else ""] for r in rows]
        roles = ["date", "narration", "credit", "debit"]
        meta = dict(date_format="dmonY", sign_convention="separate_debit_credit")
    else:
        raise ValueError(layout)
    out.mkdir(parents=True, exist_ok=True)
    with open(out / "statement.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerows(title + [header] + body + totals)
    return {"layout": layout, "title_rows": len(title), "header_row": len(title), "totals_rows": len(totals),
            "columns": dict(zip(header, roles)), **meta, "has_balance": "balance" in " ".join(roles),
            "opening_balance": opening, "closing_balance": rows[-1]["balance"],
            "credit_rows": {str(i): r["payment_id"] for i, r in enumerate(rows) if r["payment_id"]}}


def write_invoices(layout: str, invoices: list[dict], out: Path) -> dict:
    if layout == "canonical":
        header = list(invoices[0])
        body = [list(i.values()) for i in invoices]
        roles = dict(zip(header, header))
    elif layout == "no_customer_id":
        header = ["Invoice No", "Customer", "Invoice Date", "Due Date", "Amount"]
        body = [[i["invoice_id"], i["customer_name"], date.fromisoformat(i["invoice_date"]).strftime("%d/%m/%Y"),
                 date.fromisoformat(i["due_date"]).strftime("%d/%m/%Y"), i["amount"]] for i in invoices]
        roles = dict(zip(header, ["invoice_id", "customer_name", "invoice_date", "due_date", "amount"]))
    elif layout == "gst":
        header = ["Bill No", "Party Name", "Party Code", "Bill Date", "Taxable Value", "GST", "Total"]
        body = []
        for i in invoices:
            total = round(float(i["amount"]) * 100)
            taxable = round(total / 1.18)
            body.append([i["invoice_id"], i["customer_name"], i["customer_id"],
                         date.fromisoformat(i["invoice_date"]).strftime("%d-%b-%Y"), plain(taxable), plain(total - taxable),
                         plain(total)])
        roles = dict(zip(header, ["invoice_id", "customer_name", "customer_id", "invoice_date", "taxable", "gst", "amount"]))
    else:
        raise ValueError(layout)
    with open(out / "invoices.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerows([header] + body)
    return {"layout": layout, "columns": roles}


# ---------- one ledger ----------

def generate(profile: str, seed: int, overrides: dict | None = None) -> dict:
    """overrides (stress curves only): field_width, and mix weights for the v1 scenario mix."""
    spec = PROFILES[profile]
    st = load_stats()
    ov = overrides or {}
    if "field_width" in ov:
        st["field_width"] = ov["field_width"]
    captured = {}

    def finish(payments, _spec, _tier, _seed):
        captured["payments"] = payments

    saved = g1.TIERS[spec["tier"]]
    if "mix" in ov:
        g1.TIERS[spec["tier"]] = {**saved, "mix": {**saved["mix"], **ov["mix"]}}
    try:
        ds = g1.generate(spec["tier"], seed, finish=finish)
    finally:
        g1.TIERS[spec["tier"]] = saved
    payments = captured["payments"]
    customers = []
    for idx, (n, p, s) in enumerate(g1.CUSTOMERS[: g1.TIERS[spec["tier"]]["customers"]]):
        customers.append({"customer_id": f"C{idx + 1:02d}", "name": n, "proprietor": p, "sister": s})
    by_id = {c["customer_id"]: c for c in customers}
    toks = make_tokens(seed, customers, profile)
    rng = random.Random(f"text-{seed}-{profile}")

    # g1 sorts payments then writes P0001... in that order; keep the order and ids.
    bank = [dict(r) for r in ds["bank"]]
    truth = ds["truth"]
    for row, p in zip(bank, payments):
        cust = by_id.get(p.get("customer_id"))
        party = _party(p, cust)
        n, facts = render(profile, p, toks.get(party) if party else None, rng, st)
        row["narration"] = n
        truth[row["payment_id"]].update({"party": toks[party]["role"] if party else None, **facts})

    meta = {**ds["meta"], "generator": VERSION, "profile": profile, "split": split_of_seed(seed),
            "real_families": st["families"], "stats_warning": st["warning"],
            "assumed": ["channel mix", "debit lines", "file layouts"]}
    # Layouts: one per ledger, cycling through the profile's list by seed.
    lay = spec["layouts"][seed % len(spec["layouts"])]
    inv_lay = spec["invoice_layouts"][seed % len(spec["invoice_layouts"])]
    credits = [{"date": date.fromisoformat(b["date"]), "narration": b["narration"],
                "credit": round(float(b["amount"]) * 100), "payment_id": b["payment_id"]} for b in bank]
    return {"invoices": ds["invoices"], "bank": bank, "truth": truth, "meta": meta, "tokens": toks,
            "layout": lay, "invoice_layout": inv_lay, "credits": credits}


def write(ds: dict, out: Path, seed: int) -> None:
    g1.write({"invoices": ds["invoices"], "bank": ds["bank"], "truth": ds["truth"], "meta": ds["meta"]}, out)
    rows, opening = statement_rows(ds["credits"], seed)
    lay_dir = out / "layouts"
    st_truth = write_statement(ds["layout"], rows, opening, lay_dir, random.Random(f"layout-{seed}"))
    inv_truth = write_invoices(ds["invoice_layout"], ds["invoices"], lay_dir)
    tokens = {k: {kk: vv for kk, vv in v.items()} for k, v in ds["tokens"].items()}
    with open(lay_dir / "layout.json", "w") as f:
        json.dump({"statement": st_truth, "invoices": inv_truth, "tokens": tokens}, f, indent=1)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--profile", choices=list(PROFILES))
    ap.add_argument("--seed", type=int)
    ap.add_argument("--split", choices=["train", "val", "test"])
    ap.add_argument("--final-test", action="store_true", help="unlock the test split (final run only)")
    a = ap.parse_args()
    profiles = [a.profile] if a.profile else list(PROFILES)
    seeds = [a.seed] if a.seed else (SYNTH_V2[a.split] if a.split else SYNTH_V2["train"] + SYNTH_V2["val"])
    guard({split_of_seed(s) for s in seeds}, a.final_test, f"gen2 seeds {list(seeds)}")
    for prof in profiles:
        for s in seeds:
            ds = generate(prof, s)
            write(ds, DATA_DIR / f"{prof}_seed{s}", s)
        print(f"{prof}: {len(seeds)} ledgers")


if __name__ == "__main__":
    main()
