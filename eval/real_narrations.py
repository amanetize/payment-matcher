"""Stage 0 on real bank narrations (no invoices, so parsing only, not matching).

Data: Data/bank.xlsx from github.com/apoorvpatne10/bank-statement-analysis (also on Kaggle as
"Bank Transaction Data", CC0), converted to CSV. It holds account numbers, so it stays outside
the repo; pass its path. Splits are by account (eval/splits.py).

Usage: python -m eval.real_narrations <bank.csv> --split train [--samples 30]
       python -m eval.real_narrations <bank.csv> --split val
       python -m eval.real_narrations <bank.csv> --split test --final-test

Samples are printed only for train. Val and test print aggregates only.

Families come from fixed rules on the narration prefix, written separately from the parser.
Checks per family:
- wire (NEFT, RTGS, IMPS, UPI): channel recognised; payer clean (letters, not a rail word or a title
  alone); payer junk (something returned that is not a clean payer, the harmful case). An empty payer is
  neither: it sends the payment to review. IMPS 'FROM X' rows: payer is X.
- transfer (TRF FROM X) and cheque (CHQ DEP/no/clearing/bank[/X]): payer is X, or empty when X is
  missing or only digits.
- non-invoice (cash deposits, card and AEPS settlements, micro ATM, BBPS, interest): flagged non-invoice.
- Any wire or transfer row flagged non-invoice counts as a false flag.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import random
import re
from collections import Counter, defaultdict

from engine.normalize import parse_narration
from eval.splits import REAL_ACCOUNTS, guard

WIRE = ("NEFT", "RTGS", "IMPS", "UPI")
NON_INVOICE = {
    "cash deposit": r"CASHDEP|CASH DEP",
    "card settlement": r"(RUPAY|VISA|MASTER|MAESTRO)\b.*\b(ACQ|SETTL)|INTERCHANGE",
    "aeps": r"AEPS\b",
    "micro atm": r"MICRO ATM",
    "bbps": r"BBPS\b",
    "interest": r"INT[:\s.]|INTEREST",
}
RAIL_WORDS = {"FROM", "FRM", "TRF", "TO", "CASHDEP", "IMPS", "NEFT", "RTGS", "UPI", "IW", "I/W", "CHQ"}
TITLES = {"MR", "MRS", "MS", "M S", "SMT", "SHRI", "DR"}


def account_key(acct: str) -> str:
    return hashlib.sha256(acct.strip().strip("'").encode()).hexdigest()[:10]


def family(n: str) -> str:
    u = n.upper().strip()
    if not u:
        return "empty"
    if re.fullmatch(r"\d{8,20}", u):
        return "digits only"
    for k in WIRE:
        if u.startswith(k):
            return k
    if re.match(r"TRF\s+(FROM|FRM)\b", u):
        return "transfer"
    if u.startswith("CHQ DEP/"):
        return "cheque"
    for name, pat in NON_INVOICE.items():
        if re.match(pat, u) or (name in ("card settlement", "interest") and re.search(pat, u)):
            return name
    return "other"


def expected_payer(n: str) -> str | None:
    """Payer text for rows whose layout fixes it; None where the layout does not say."""
    u = n.upper().strip()
    m = (re.match(r"(?:TRF|IMPS\b.*?)\s+(?:FROM|FRM)\b[\s,]*(.*)$", u)
         or re.match(r"CHQ DEP/[^/]*/[^/]*/[^/]*/?(.*)$", u))
    if not m:
        return None
    words = [w for w in re.split(r"[\s/,]+", m.group(1)) if w and not any(c.isdigit() for c in w)]
    cand = " ".join(words)
    return cand if sum(c.isalpha() for c in cand) >= 2 and cand not in TITLES else ""


def clean_payer(p: str) -> bool:
    toks = p.upper().split()
    return bool(toks) and not any(ch.isdigit() for ch in p) and sum(c.isalpha() for c in p) >= 2 \
        and toks[0] not in RAIL_WORDS and p.upper().strip() not in TITLES


def load(path: str, split: str) -> list[str]:
    keys = set(REAL_ACCOUNTS[split])
    out = []
    with open(path, newline="") as f:
        for r in csv.DictReader(f):
            dep = (r.get("DEPOSIT AMT") or "").strip()
            if dep in ("", "0"):
                continue
            if account_key(r["Account No"]) in keys:
                out.append((r["TRANSACTION DETAILS"] or "").strip())
    return out


def evaluate(narrs: list[str]) -> tuple[dict, dict]:
    fam_rows = defaultdict(list)
    for n in narrs:
        fam_rows[family(n)].append((n, parse_narration(n)))
    m = {"rows": len(narrs), "distinct": len(set(narrs)), "families": {}}
    for fam, rows in sorted(fam_rows.items(), key=lambda kv: -len(kv[1])):
        k = len(rows)
        d = {"rows": k}
        if fam in WIRE:
            d["channel_ok"] = sum(p.channel == fam for _, p in rows) / k
            d["payer_clean"] = sum(clean_payer(p.payer) for _, p in rows) / k
            d["payer_junk"] = sum(bool(p.payer) and not clean_payer(p.payer) for _, p in rows) / k
            d["false_non_invoice"] = sum(p.non_invoice for _, p in rows) / k
            fixed = [(n, p) for n, p in rows if expected_payer(n) is not None]
            if fixed:
                d["payer_ok_where_layout_fixed"] = sum(p.payer == expected_payer(n) for n, p in fixed) / len(fixed)
        elif fam in ("transfer", "cheque"):
            d["payer_ok"] = sum(p.payer == expected_payer(n) for n, p in rows) / k
            d["false_non_invoice"] = sum(p.non_invoice for _, p in rows) / k
        elif fam in NON_INVOICE:
            d["flagged_non_invoice"] = sum(p.non_invoice for _, p in rows) / k
        m["families"][fam] = d
    wire = [(n, p) for f in WIRE for n, p in fam_rows.get(f, [])]
    noninv = [(n, p) for f in NON_INVOICE for n, p in fam_rows.get(f, [])]
    m["summary"] = {
        "wire_rows": len(wire),
        "wire_payer_clean": sum(clean_payer(p.payer) for _, p in wire) / max(1, len(wire)),
        "wire_payer_junk": sum(bool(p.payer) and not clean_payer(p.payer) for _, p in wire) / max(1, len(wire)),
        "non_invoice_rows": len(noninv),
        "non_invoice_flagged": sum(p.non_invoice for _, p in noninv) / max(1, len(noninv)),
        "false_non_invoice_on_wire_or_transfer": sum(
            p.non_invoice for f in WIRE + ("transfer", "cheque") for _, p in fam_rows.get(f, [])),
    }
    return m, fam_rows


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("csv")
    ap.add_argument("--split", choices=["train", "val", "test"], required=True)
    ap.add_argument("--final-test", action="store_true")
    ap.add_argument("--samples", type=int, default=0, help="train only: sample failures per family")
    a = ap.parse_args()
    guard({a.split}, a.final_test, f"real_narrations --split {a.split}")
    m, fam_rows = evaluate(load(a.csv, a.split))
    print(json.dumps(m, indent=1))
    if a.samples and a.split == "train":
        rng = random.Random(0)
        for fam, rows in fam_rows.items():
            bad = [(n, p) for n, p in rows if
                   (fam in WIRE and bool(p.payer) and not clean_payer(p.payer)) or
                   (expected_payer(n) is not None and p.payer != expected_payer(n)) or
                   (fam in NON_INVOICE and not p.non_invoice) or
                   (fam == "other")]
            uniq = list({n: (n, p) for n, p in bad}.values())
            for n, p in rng.sample(uniq, min(a.samples, len(uniq))):
                print(f"[{fam}] {n!r} -> {p.channel} | {p.payer!r} | non_invoice={p.non_invoice}")


if __name__ == "__main__":
    main()
