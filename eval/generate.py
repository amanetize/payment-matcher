"""Seeded synthetic ledger generator with ground truth.

Usage: python -m eval.generate                       (all tiers, train and val seeds)
       python -m eval.generate --tier 3 --seed 4
       python -m eval.generate --split test --final-test   (test seeds: the final run only, logged)

Narrations are synthetic templates modeled on common UPI, NEFT, IMPS and RTGS
formats. They are not copied from real bank statements. Three details were set from the train
accounts of a real statement set (docs/real-data-research.md, section 6): NEFT and RTGS references
are 16 characters, some banks cut the narration at 25 to 35 characters, and cash deposits and card
settlements appear as CASHDEP/... and ... POS ACQ SETTL ... lines. These use their own random
stream, so the rest of each dataset is the same as before they were added.
"""

from __future__ import annotations

import argparse
import csv
import json
import random
import re
from datetime import date, timedelta
from pathlib import Path

from engine import config
from eval.splits import SYNTH, guard, split_of_seed

DATA_DIR = Path(__file__).parent / "data"
START = date(2026, 6, 1)
INVOICE_SPAN_DAYS = 120

CUSTOMERS = [
    # (name, proprietor, sister concern)
    ("Sharma Traders", "Ramesh Sharma", "RK Sharma and Sons"),
    ("Gupta Stores", "Anil Gupta", "Gupta Wholesale"),
    ("Patel Enterprises", "Hitesh Patel", "Patel Brothers"),
    ("Sharma Electricals", "Sunita Sharma", "SS Electric Works"),
    ("Verma Hardware", "Deepak Verma", "Verma Tools"),
    ("Singh Auto Parts", "Gurpreet Singh", "GS Motors"),
    ("Mehta Textiles", "Kiran Mehta", "Mehta Fabrics"),
    ("Reddy Agro Foods", "Srinivas Reddy", "Reddy Farms"),
    ("Iyer Pharma", "Lakshmi Iyer", "Iyer Medicals"),
    ("Khan Garments", "Imran Khan", "Khan Fashions"),
    ("Joshi Packaging", "Mukesh Joshi", "Joshi Cartons"),
    ("Nair Spices", "Vijay Nair", "Kerala Spice House"),
    ("Agarwal Steel", "Sanjay Agarwal", "Agarwal Metals"),
    ("Das Printers", "Arup Das", "Das Offset"),
    ("Bose Electronics", "Subhash Bose", "Bose Digital"),
    ("Kapoor Furnishings", "Neha Kapoor", "Kapoor Interiors"),
    ("Rao Builders", "Venkat Rao", "Rao Constructions"),
    ("Malhotra Paints", "Rohit Malhotra", "Malhotra Colours"),
    ("Chopra Sweets", "Pooja Chopra", "Chopra Caterers"),
    ("Banerjee Books", "Sourav Banerjee", "Banerjee Publications"),
    ("Pillai Marine", "Suresh Pillai", "Pillai Exports"),
    ("Saxena Plastics", "Alok Saxena", "Saxena Polymers"),
    ("Kulkarni Dairy", "Madhav Kulkarni", "Kulkarni Milk Co"),
    ("Desai Chemicals", "Jignesh Desai", "Desai Industries"),
    ("Gupta Medicos", "Ritu Gupta", "Gupta Health"),
    ("Patel Traders", "Nilesh Patel", "Patel Agencies"),
    ("Menon Logistics", "Arjun Menon", "Menon Cargo"),
    ("Bhat Tiles", "Ganesh Bhat", "Bhat Ceramics"),
    ("Sinha Glassworks", "Priya Sinha", "Sinha Mirrors"),
    ("Yadav Transport", "Ravi Yadav", "Yadav Roadways"),
]

TIERS = {
    1: dict(invoices=150, customers=10, paid_share=0.85, mix={
        "ref_1to1": 0.70, "noref_1to1": 0.15, "lump": 0.10, "non_invoice": 0.05,
    }, name_styles={"exact": 0.6, "abbrev": 0.3, "suffix": 0.1}, truncate=0.0, bank_style_non_invoice=0.0),
    2: dict(invoices=300, customers=20, paid_share=0.85, mix={
        "ref_1to1": 0.30, "noref_1to1": 0.32, "lump": 0.30, "non_invoice": 0.05, "short_pay": 0.03,
    }, name_styles={"exact": 0.3, "abbrev": 0.25, "suffix": 0.15, "nospace": 0.1, "typo": 0.2},
        truncate=0.3, bank_style_non_invoice=0.5),
    3: dict(invoices=500, customers=30, paid_share=0.85, mix={
        "ref_1to1": 0.20, "noref_1to1": 0.20, "lump": 0.20, "short_pay": 0.10, "partial": 0.08,
        "advance": 0.03, "payer_differs": 0.08, "trap": 0.06, "non_invoice": 0.05,
    }, name_styles={"exact": 0.3, "abbrev": 0.25, "suffix": 0.15, "nospace": 0.1, "typo": 0.2},
        truncate=0.5, bank_style_non_invoice=0.5),
}

EXPECTED_STATUS = {
    "ref_1to1": "auto", "noref_1to1": "auto", "lump": "auto",
    "short_pay": "review", "partial": "review", "advance": "review", "payer_differs": "review",
    "trap": "review", "non_invoice": "unmatched",
}

BANKS = ["HDFC", "ICIC", "SBIN", "UTIB", "KKBK", "PUNB", "BARB", "YESB"]
REMARKS = ["PAYMENT", "GOODS", "MATERIAL", "SETTLEMENT", "BILLS", "SUPPLY", "ACCOUNT", "DUES"]


def _amount(rng: random.Random) -> int:
    """Invoice amount in paise. Mix of GST-style odd totals and round amounts."""
    base = int(rng.lognormvariate(10.0, 0.8))  # median about 22,000 rupees
    base = max(1_500, min(base, 250_000))
    if rng.random() < 0.6:
        return round(base / 100) * 100 * 118  # base rounded to 100, plus 18% GST, in paise
    return round(base / 1000) * 1000 * 100


def _typo(rng: random.Random, s: str) -> str:
    letters = [i for i, ch in enumerate(s) if ch.isalpha()]
    if len(letters) < 4:
        return s
    i = rng.choice(letters[1:-1])
    if rng.random() < 0.5 and i + 1 < len(s) and s[i + 1].isalpha():
        return s[:i] + s[i + 1] + s[i] + s[i + 2:]  # swap
    return s[:i] + s[i + 1:]  # drop


def payer_string(rng: random.Random, name: str, style: str) -> str:
    up = name.upper()
    toks = up.split()
    if style == "exact":
        return up
    if style == "abbrev":
        return " ".join(toks[:-1] + [toks[-1][0]]) if len(toks) > 1 else up[:8]
    if style == "suffix":
        return rng.choice([f"{up} PVT LTD", f"MS {up}", f"{up} LLP"])
    if style == "nospace":
        return up.replace(" ", "")
    if style == "typo":
        return _typo(rng, up)
    raise ValueError(style)


def narration(rng: random.Random, payer: str, refs: list[str] | None) -> str:
    channel = rng.choices(["UPI", "NEFT", "IMPS", "RTGS"], [0.45, 0.35, 0.15, 0.05])[0]
    payer = payer[:22]  # banks truncate names
    if refs:
        nums = [r.split("-")[1] for r in refs]
        style = rng.choice(["INV-{}", "INV {}", "INV{}", "BILL {}"])
        remark = style.format(nums[0]) + ("".join(" " + n for n in nums[1:]))
    else:
        remark = rng.choice(REMARKS)
    bank = rng.choice(BANKS)
    if channel == "UPI":
        vpa = payer.lower().replace(" ", "")[:10] + rng.choice(["@okhdfcbank", "@oksbi", "@ybl", "@paytm"])
        return f"UPI/{rng.randint(10**11, 10**12 - 1)}/{payer}/{vpa}/{remark}"
    if channel == "NEFT":
        return f"NEFT-{bank}N{rng.randint(10**13, 10**14 - 1)}-{payer}-{remark}-XXXXXX{rng.randint(1000, 9999)}"
    if channel == "IMPS":
        return f"IMPS/P2A/{rng.randint(10**11, 10**12 - 1)}/{payer}/{remark}"
    return f"RTGS/{bank}R{rng.randint(10**14, 10**15 - 1)}/{payer}/{remark}"


def non_invoice_credit(rng: random.Random) -> tuple[str, int]:
    kind = rng.choice(["interest", "refund", "cash", "reversal", "cashback"])
    if kind == "interest":
        return "INT CR FOR QTR ENDING 30-09-2026", rng.randint(5_000, 400_000)
    if kind == "refund":
        vendor = rng.choice(["AMAZON PAY", "FLIPKART", "INDIGO", "IRCTC", "BSNL"])
        return f"REFUND/{vendor}/{rng.randint(10**9, 10**10 - 1)}", rng.randint(20_000, 1_500_000)
    if kind == "cash":
        return f"CASH DEP BRANCH {rng.randint(100, 999)}", rng.randint(5, 200) * 50_000 + rng.randint(1, 99)
    if kind == "reversal":
        return f"REV/UPI/{rng.randint(10**11, 10**12 - 1)}/FAILED TXN", rng.randint(10_000, 800_000)
    return f"CASHBACK/{rng.choice(['PHONEPE', 'GPAY', 'CRED'])}/{rng.randint(10**8, 10**9 - 1)}", rng.randint(1_000, 50_000)


BRANCHES = ["NOIDA", "GURGAON", "ANDHERI", "KORAMANGALA", "SALT LAKE", "T NAGAR", "NAVRANGPURA"]


def bank_format(payments: list[dict], spec: dict, tier: int, seed: int) -> None:
    """Make narrations look like the real statements: 16-character references, bank-style cash and card
    credits, and narrations cut at the bank's field width. Ground truth is unchanged."""
    fmt = random.Random(seed * 7919 + tier * 31 + 5)
    for p in payments:
        n = re.sub(r"^(NEFT-[A-Z]{4}N)(\d{14})", lambda m: m.group(1) + m.group(2)[:11], p["narration"])
        n = re.sub(r"^(RTGS/[A-Z]{4}R)(\d{15})", lambda m: m.group(1) + m.group(2)[:11], n)
        if p["scenario"] == "non_invoice" and fmt.random() < spec["bank_style_non_invoice"]:
            d = p["date"].strftime("%d%m%y")
            n = fmt.choice([f"CASHDEP/{fmt.choice(BRANCHES)}/{fmt.choice(['SELF', 'BY CASH', 'COLLECT'])}",
                            f"VISA POS ACQ SETTL {d}", f"RUPAY POS ACQ SETTL {d}", f"MASTER POSDOM ACQ SETTL{d}"])
        if fmt.random() < spec["truncate"]:
            n = n[: fmt.randint(25, 35)].rstrip(" -/")
        p["narration"] = n


def generate(tier: int, seed: int, finish=None) -> dict:
    """finish(payments, spec, tier, seed) renders the final narrations; default bank_format (v1).
    Generator v2 passes its own (eval/gen2.py). Payments carry payer and refs for it."""
    spec = TIERS[tier]
    rng = random.Random(seed * 1000 + tier)
    customers = [
        {"customer_id": f"C{idx + 1:02d}", "name": n, "proprietor": p, "sister": s}
        for idx, (n, p, s) in enumerate(CUSTOMERS[: spec["customers"]])
    ]

    # Invoices
    raw = []
    for _ in range(spec["invoices"]):
        c = rng.choice(customers)
        d = START + timedelta(days=rng.randint(0, INVOICE_SPAN_DAYS))
        raw.append({"customer": c, "date": d, "amount": _amount(rng)})
    raw.sort(key=lambda r: r["date"])
    invoices = []
    for i, r in enumerate(raw):
        invoices.append({
            "invoice_id": f"INV-{1001 + i}", "customer_id": r["customer"]["customer_id"],
            "customer_name": r["customer"]["name"], "invoice_date": r["date"],
            "due_date": r["date"] + timedelta(days=30), "amount": r["amount"], "balance": r["amount"],
        })
    open_by_cust: dict[str, list[dict]] = {c["customer_id"]: [] for c in customers}
    for inv in invoices:
        open_by_cust[inv["customer_id"]].append(inv)
    cust_by_id = {c["customer_id"]: c for c in customers}

    def take(cid: str, k: int) -> list[dict]:
        pool = [i for i in open_by_cust[cid] if i["balance"] == i["amount"]]
        if len(pool) < k:
            return []
        if rng.random() < 0.75:
            chosen = pool[:k]
        else:
            chosen = rng.sample(pool[: max(k, 8)], k)
        return sorted(chosen, key=lambda i: i["invoice_date"])

    def close(inv: dict, amount: int) -> None:
        inv["balance"] -= amount
        if inv["balance"] <= 0:
            open_by_cust[inv["customer_id"]].remove(inv)

    payments = []
    target_paid = int(spec["paid_share"] * len(invoices))
    paid = 0
    scenarios = list(spec["mix"])
    weights = list(spec["mix"].values())
    guard = 0
    while paid < target_paid and guard < 20_000:
        guard += 1
        sc = rng.choices(scenarios, weights)[0]
        cid = rng.choice(customers)["customer_id"]
        cust = cust_by_id[cid]
        style = rng.choices(list(spec["name_styles"]), list(spec["name_styles"].values()))[0]
        payer = payer_string(rng, cust["name"], style)
        refs = None
        alloc: list[tuple[str, int]] = []
        date_invs: list[dict] = []
        note = ""

        if sc == "non_invoice":
            narr, amt = non_invoice_credit(rng)
            pay_date = START + timedelta(days=rng.randint(5, INVOICE_SPAN_DAYS + 30))
            payments.append(dict(date=pay_date, narration=narr, amount=amt, scenario=sc,
                                 customer_id=None, alloc=[], note="not an invoice payment"))
            continue

        if sc in ("ref_1to1", "noref_1to1"):
            invs = take(cid, 1)
            if not invs:
                continue
            amt = invs[0]["amount"]
            alloc = [(invs[0]["invoice_id"], amt)]
            if sc == "ref_1to1":
                refs = [invs[0]["invoice_id"]]
        elif sc == "lump":
            k = rng.randint(2, 5)
            invs = take(cid, k)
            if not invs:
                continue
            amt = sum(i["amount"] for i in invs)
            alloc = [(i["invoice_id"], i["amount"]) for i in invs]
            if tier == 1 and rng.random() < 0.5:
                refs = [i["invoice_id"] for i in invs]
        elif sc == "short_pay":
            invs = take(cid, rng.choice([1, 1, 1, 2]))
            if not invs:
                continue
            if rng.random() < 0.7:
                rate = rng.choice(config.DEDUCTION_RATES)
                alloc = [(i["invoice_id"], i["amount"] - round(i["amount"] * rate / 100) * 100) for i in invs]
                note = f"deduction {rate * 100:g}%"
            else:
                charge = rng.randint(300, 3000)  # 3 to 30 rupees bank charge
                alloc = [(i["invoice_id"], i["amount"]) for i in invs]
                last_id, last_amt = alloc[-1]
                alloc[-1] = (last_id, last_amt - charge)
                note = "bank charges"
            amt = sum(a for _, a in alloc)
        elif sc == "partial":
            invs = take(cid, 1)
            if not invs:
                continue
            inv = invs[0]
            frac = rng.uniform(0.3, 0.7)
            amt = max(50_000, round(inv["amount"] * frac / 50_000) * 50_000)  # rounded to 500 rupees
            if amt >= inv["amount"]:
                continue
            alloc = [(inv["invoice_id"], amt)]
            note = "part payment"
            if rng.random() < 0.5:  # a later instalment clears the rest
                rest = inv["amount"] - amt
                d2 = inv["invoice_date"] + timedelta(days=rng.randint(40, 70))
                payments.append(dict(date=d2, narration=narration(rng, payer, None), amount=rest,
                                     scenario="partial", customer_id=cid, alloc=[(inv["invoice_id"], rest)],
                                     note="final instalment", payer=payer, refs=None))
        elif sc == "advance":
            invs = []
            if rng.random() < 0.5:
                invs = take(cid, 1)
                if not invs:
                    continue
                extra = rng.randint(1, 10) * 100_000
                amt = invs[0]["amount"] + extra
                alloc = [(invs[0]["invoice_id"], invs[0]["amount"])]
                note = f"overpayment, {extra // 100} rupees unapplied"
            else:
                amt = rng.randint(1, 5) * 1_000_000
                note = "advance, no invoice yet"
        elif sc == "payer_differs":
            invs = take(cid, rng.choice([1, 1, 2]))
            if not invs:
                continue
            amt = sum(i["amount"] for i in invs)
            alloc = [(i["invoice_id"], i["amount"]) for i in invs]
            payer = rng.choice([cust["proprietor"], cust["sister"]]).upper()
            note = "payer is not the customer name"
        elif sc == "trap":
            pool = [i for i in open_by_cust[cid] if i["balance"] == i["amount"]]
            if len(pool) < 2:
                continue
            a, b = pool[0], rng.choice(pool[1:6])
            b["amount"] = b["balance"] = a["amount"]  # identical amounts, both open
            inv = rng.choice([a, b])
            invs = [inv]
            date_invs = [a, b]  # pay after both exist, so both are open on the payment date
            twin = b if inv is a else a
            open_by_cust[cid].remove(twin)  # the twin stays unpaid, so it is still open when the trap payment lands
            amt = inv["amount"]
            alloc = [(inv["invoice_id"], amt)]
            note = f"identical amount open on {a['invoice_id']} and {b['invoice_id']}"
        else:
            raise ValueError(sc)

        last = max((i["invoice_date"] for i in (date_invs or invs)), default=START + timedelta(days=rng.randint(20, INVOICE_SPAN_DAYS)))
        pay_date = last + timedelta(days=rng.randint(2, 35))
        for inv_id, a in alloc:
            inv = next(i for i in invoices if i["invoice_id"] == inv_id)
            if sc == "short_pay":
                close(inv, inv["balance"])  # settled; difference is the deduction or charge
            elif sc == "partial":
                inv["balance"] -= a
                if inv["balance"] <= 0:
                    open_by_cust[cid].remove(inv)
            else:
                close(inv, a)
            paid += 1
        if sc == "partial" and invs[0]["balance"] > 0:
            # the other half is either paid by the instalment above or stays open; either way stop offering it
            open_by_cust[cid].remove(invs[0])
        payments.append(dict(date=pay_date, narration=narration(rng, payer, refs), amount=amt, scenario=sc,
                             customer_id=cid, alloc=alloc, note=note, payer=payer, refs=refs))

    payments.sort(key=lambda p: (p["date"], p["narration"]))
    (finish or bank_format)(payments, spec, tier, seed)
    bank_rows, truth = [], {}
    for n, p in enumerate(payments):
        pid = f"P{n + 1:04d}"
        bank_rows.append({"payment_id": pid, "date": p["date"].isoformat(), "narration": p["narration"],
                          "amount": f"{p['amount'] / 100:.2f}"})
        truth[pid] = {
            "scenario": p["scenario"], "customer_id": p["customer_id"],
            "allocations": [[i, a] for i, a in p["alloc"]],
            "expected_status": EXPECTED_STATUS[p["scenario"]], "note": p["note"],
        }
    invoice_rows = [{
        "invoice_id": i["invoice_id"], "customer_id": i["customer_id"], "customer_name": i["customer_name"],
        "invoice_date": i["invoice_date"].isoformat(), "due_date": i["due_date"].isoformat(),
        "amount": f"{i['amount'] / 100:.2f}",
    } for i in invoices]
    return {"invoices": invoice_rows, "bank": bank_rows, "truth": truth,
            "meta": {"tier": tier, "seed": seed, "split": split_of_seed(seed),
                     "allocation_unit": "paise", "deduction_rates_confirmed": config.DEDUCTION_RATES_CONFIRMED}}


def write(ds: dict, out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    for name, rows in (("invoices.csv", ds["invoices"]), ("bank.csv", ds["bank"])):
        with open(out / name, "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(rows)
    with open(out / "truth.json", "w") as f:
        json.dump({"meta": ds["meta"], "payments": ds["truth"]}, f, indent=1)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tier", type=int, choices=[1, 2, 3])
    ap.add_argument("--seed", type=int)
    ap.add_argument("--split", choices=["train", "val", "test"])
    ap.add_argument("--final-test", action="store_true", help="unlock the test split (final run only)")
    a = ap.parse_args()
    tiers = [a.tier] if a.tier else [1, 2, 3]
    if a.seed:
        seeds = [a.seed]
    elif a.split:
        seeds = SYNTH[a.split]
    else:
        seeds = SYNTH["train"] + SYNTH["val"]
    guard({split_of_seed(s) for s in seeds}, a.final_test, f"generate seeds {list(seeds)}")
    for t in tiers:
        for s in seeds:
            ds = generate(t, s)
            write(ds, DATA_DIR / f"tier{t}_seed{s}")
            print(f"tier {t} seed {s}: {len(ds['invoices'])} invoices, {len(ds['bank'])} payments")


if __name__ == "__main__":
    main()
