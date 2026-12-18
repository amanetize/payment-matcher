"""Phase 4 gate: reading payers on real bank lines, and resolving them to customers on synthetic ledgers.

  python -m eval.v2.read_eval --split train --real-kaggle /path/to/bank.csv
  python -m eval.v2.read_eval --split val --real-kaggle /path/to/bank.csv     (gate run)

Real lines (Kaggle family, accounts split as in eval/splits.py): v1 parser vs reader v2 (code only), on
deposit rows, using the fixed family rules in eval/real_narrations.py:
  clean payer   a payer was read and it looks like a name (letters, not a rail word or a title)
  wrong payer   something was read that is not a clean payer (the harmful case)
Synthetic hard ledgers of the same split: payer to customer, v1 ranking vs the resolver: top-1, top-3,
confident share, and confident but wrong. Aggregates only for val and test. No model calls.
"""

from __future__ import annotations

import argparse
import json
from collections import defaultdict
from datetime import datetime, timezone

from engine.candidates import payer_confident, rank_customers
from engine.normalize import parse_narration
from engine.pipeline import load_invoices
from engine2.read.narration import read
from engine2.resolve.retrieval import Resolver
from eval.gen2 import DATA_DIR
from eval.real_narrations import NON_INVOICE, WIRE, clean_payer, family, load
from eval.run_eval import RESULTS_DIR, read_csv
from eval.splits import SYNTH_V2, guard

PAYER_FAMILIES = WIRE + ("transfer", "cheque", "other")


def real(path: str, split: str) -> dict:
    narrs = load(path, split)
    out = {"rows": len(narrs), "families": {}}
    tot = defaultdict(int)
    for n in narrs:
        f = family(n)
        if f not in PAYER_FAMILIES:
            continue
        v1 = parse_narration(n).payer   # v1's parser, untouched
        v2 = read(n).payer
        d = out["families"].setdefault(f, defaultdict(int))
        d["rows"] += 1
        for name, p in (("v1", v1), ("v2", v2)):
            d[f"{name}_clean"] += clean_payer(p)
            d[f"{name}_wrong"] += bool(p) and not clean_payer(p)
            tot[f"{name}_clean"] += clean_payer(p)
            tot[f"{name}_wrong"] += bool(p) and not clean_payer(p)
        tot["rows"] += 1
    out["families"] = {k: dict(v) for k, v in out["families"].items()}
    out["total"] = dict(tot)
    return out


def synthetic(split: str) -> dict:
    c = defaultdict(int)
    for s in SYNTH_V2[split]:
        d = DATA_DIR / f"hard_seed{s}"
        _, customers = load_invoices(read_csv(d / "invoices.csv"))
        res = Resolver(customers)
        truth = json.load(open(d / "truth.json"))["payments"]
        for b in read_csv(d / "bank.csv"):
            t = truth[b["payment_id"]]
            if not t["customer_id"]:
                continue
            rd = read(b["narration"])
            v1 = rank_customers(parse_narration(b["narration"]).payer, customers)
            v1c = payer_confident(v1)
            v2 = res.resolve(rd)
            c["payments"] += 1
            for name, ranked, conf in (("v1", v1, v1c), ("v2", v2.ranked, v2.confident)):
                ids = [x[1].customer_id for x in ranked[:3]]
                c[f"{name}_top1"] += ids[0] == t["customer_id"]
                c[f"{name}_top3"] += t["customer_id"] in ids
                c[f"{name}_confident"] += conf
                c[f"{name}_confident_wrong"] += conf and ids[0] != t["customer_id"]
    return dict(c)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", choices=["train", "val", "test"], default="train")
    ap.add_argument("--real-kaggle")
    ap.add_argument("--final-test", action="store_true")
    a = ap.parse_args()
    guard({a.split}, a.final_test, f"read_eval split {a.split}")
    res = {"created": datetime.now(timezone.utc).isoformat(timespec="seconds"), "split": a.split,
           "synthetic_hard": synthetic(a.split)}
    if a.real_kaggle:
        res["real"] = real(a.real_kaggle, a.split)
    RESULTS_DIR.mkdir(exist_ok=True)
    (RESULTS_DIR / f"v2_read_{a.split}.json").write_text(json.dumps(res, indent=1))
    s = res["synthetic_hard"]
    n = s["payments"]
    for k in ("top1", "top3", "confident", "confident_wrong"):
        print(f"synthetic hard {k}: v1 {s['v1_' + k] / n:.1%}  v2 {s['v2_' + k] / n:.1%}  ({n} payments)")
    if "real" in res:
        t = res["real"]["total"]
        print(f"real {a.split}, payer-bearing rows {t['rows']}: clean v1 {t['v1_clean'] / t['rows']:.1%} v2 {t['v2_clean'] / t['rows']:.1%}; "
              f"wrong v1 {t['v1_wrong'] / t['rows']:.2%} v2 {t['v2_wrong'] / t['rows']:.2%}")
        for f, d in res["real"]["families"].items():
            print(f"  {f}: {d['rows']} rows, clean v1 {d['v1_clean'] / d['rows']:.1%} v2 {d['v2_clean'] / d['rows']:.1%}, "
                  f"wrong v1 {d['v1_wrong'] / d['rows']:.1%} v2 {d['v2_wrong'] / d['rows']:.1%}")


if __name__ == "__main__":
    main()
