"""Aggregate statistics of real statement text, from train families only, for setting generator v2.

  python -m eval.real.stats --kaggle /path/to/bank.csv

Reads raw files from outside the repo and writes only aggregates to eval/real/stats_train.json:
narration length, how often a narration fills the bank's field, payer text length, layout family mix,
non-invoice mix and reference lengths, over deposit rows. Each family counts equally, whatever its
row count. The Kaggle family uses its train accounts only (eval/splits.py).
"""

from __future__ import annotations

import argparse
import csv
import json
import re
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from engine.normalize import parse_narration
from eval.real_narrations import NON_INVOICE, WIRE, account_key, expected_payer, family
from eval.splits import REAL_ACCOUNTS

HERE = Path(__file__).parent
OUT = HERE / "stats_train.json"
QS = (0.1, 0.25, 0.5, 0.75, 0.9)


def quantiles(vals: list[int]) -> dict:
    v = sorted(vals)
    if not v:
        return {}
    return {f"p{int(q * 100)}": v[min(len(v) - 1, int(q * len(v)))] for q in QS} | {"max": v[-1], "n": len(v)}


def kaggle_train_deposits(path: str) -> list[str]:
    keys = set(REAL_ACCOUNTS["train"])
    out = []
    with open(path, newline="") as f:
        for r in csv.DictReader(f):
            dep = (r.get("DEPOSIT AMT") or "").strip()
            if dep in ("", "0") or account_key(r["Account No"]) not in keys:
                continue
            out.append((r["TRANSACTION DETAILS"] or "").strip())
    return out


def family_stats(narrs: list[str]) -> dict:
    lens = [len(n) for n in narrs if n]
    fams = Counter(family(n) for n in narrs)
    total = sum(fams.values())
    payers = [p for p in (expected_payer(n) for n in narrs) if p]
    # NEFT and RTGS lines put the payer after the reference; read it with the v1 parser (an approximation,
    # recorded as such). Distinct strings only, so one payer repeated thousands of times counts once.
    wire_rows = [parse_narration(n).payer for n in narrs if family(n) in ("NEFT", "RTGS")]
    wire_rows = [p for p in wire_rows if p and sum(c.isalpha() for c in p) >= 2]
    wire_payers = sorted(set(wire_rows))
    refs = []
    for n in narrs:
        if family(n) in ("NEFT", "RTGS"):
            refs += [len(t) for t in re.findall(r"\b[A-Z]{4}[A-Z0-9]{6,}\b", n.upper())]
    cap = max(lens) if lens else 0
    return {
        "rows": total,
        "narration_length": quantiles(lens),
        "wire_narration_length": quantiles([len(n) for n in narrs if family(n) in WIRE]),
        "field_width": cap,
        "share_at_field_width": sum(1 for x in lens if x >= cap - 1) / len(lens) if lens else 0,
        "share_30_or_less": sum(1 for x in lens if x <= 30) / len(lens) if lens else 0,
        "family_mix": {k: round(v / total, 4) for k, v in fams.most_common()},
        "wire_share": round(sum(fams[k] for k in WIRE) / total, 4),
        "non_invoice_share": round(sum(fams[k] for k in NON_INVOICE) / total, 4),
        "payer_length": quantiles([len(p) for p in payers]),
        "payer_length_distinct": quantiles([len(p) for p in set(payers)]),
        "wire_payer_length_distinct": quantiles([len(p) for p in wire_payers]),
        "wire_payer_length": quantiles([len(p) for p in wire_rows]),
        "payer_words": quantiles([len(p.split()) for p in payers]),
        "utr_length": quantiles(refs),
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--kaggle", required=True, help="path to the Kaggle bank.csv (outside the repo)")
    a = ap.parse_args()
    fams = json.load(open(HERE / "families.json"))["families"]
    per_family = {}
    for name, meta in fams.items():
        if meta["split"] != "train":
            continue
        if name == "kaggle_indfor_2015_19":
            per_family[name] = family_stats(kaggle_train_deposits(a.kaggle))
    recent = [n for n, m in fams.items() if m["split"] == "train" and m.get("recent") and m.get("upi_heavy")]
    out = {
        "created": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "train_families": sorted(per_family),
        "recent_upi_heavy_train_families": recent,
        "weighting": "each family counts equally",
        "per_family": per_family,
        "warning": None if len(recent) * 2 >= max(1, len(per_family)) else
        "Fewer than half the train families are recent and UPI-heavy. Use these numbers for text shape "
        "(lengths, truncation, payer length, references) only, not for the channel mix.",
    }
    OUT.write_text(json.dumps(out, indent=1))
    k = per_family.get("kaggle_indfor_2015_19", {})
    print(f"wrote {OUT.name}: {k.get('rows')} train deposit rows; narration p50 "
          f"{k.get('narration_length', {}).get('p50')}, 30 chars or less {k.get('share_30_or_less', 0):.1%}; "
          f"payer length p50 {k.get('payer_length', {}).get('p50')}")


if __name__ == "__main__":
    main()
