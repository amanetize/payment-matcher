"""Learning-loop evaluation: does remembering confirmed payer names help, and is it safe?

For each seed of the chosen split (val by default): run the matcher; in the FIRST half of the statement (by date), a simulated
reviewer accepts the correct suggestion on every review item whose payer was unclear and whose right
customer was among the suggestions; each such accept teaches an alias. Then re-run with the aliases and
score only the SECOND half, which the aliases were not learned from.
Usage: python eval/run_learning_eval.py <engine_parent_dir> <eval_data_dir> [train|val|test] [--final-test]
"""
import csv, json, sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from engine import match, alias_key
from eval.splits import SYNTH, guard

SPLIT = sys.argv[3] if len(sys.argv) > 3 and not sys.argv[3].startswith("--") else "val"
guard({SPLIT}, "--final-test" in sys.argv, f"run_learning_eval {SPLIT}")

DATA = Path(sys.argv[2])

def rows(p):
    with open(p, newline="") as f:
        return list(csv.DictReader(f))

def aset(a):
    return frozenset((x["invoice_id"], x["amount"]) if isinstance(x, dict) else (x[0], x[1]) for x in a)

def score(results, truth, ids):
    rs = [r for r in results if r["payment_id"] in ids]
    auto = [r for r in rs if r["status"] == "auto"]
    ok = [r for r in auto if aset(r["allocations"]) == aset(truth[r["payment_id"]]["allocations"])]
    return {"n": len(rs), "auto": len(auto), "auto_ok": len(ok)}

out = {}
for tier in (1, 2, 3):
    agg = {"base": {"n": 0, "auto": 0, "auto_ok": 0}, "learned": {"n": 0, "auto": 0, "auto_ok": 0}, "aliases": 0, "alias_used": 0}
    for seed in SYNTH[SPLIT]:
        d = DATA / f"tier{tier}_seed{seed}"
        inv, bank = rows(d / "invoices.csv"), rows(d / "bank.csv")
        truth = json.load(open(d / "truth.json"))["payments"]
        order = sorted(bank, key=lambda r: (r["date"], r["payment_id"]))
        half = len(order) // 2
        first = {r["payment_id"] for r in order[:half]}
        second = {r["payment_id"] for r in order[half:]}
        base = match(inv, bank, mode="final")
        aliases = {}
        for r in base:
            if r["payment_id"] not in first or r["status"] != "review" or r.get("payer_confident"):
                continue
            cid = truth[r["payment_id"]].get("customer_id")
            if cid and r["payer"] and any(s.get("customer_id") == cid for s in r["suggestions"]):
                aliases[alias_key(r["payer"])] = cid
        again = match(inv, bank, mode="final", aliases=aliases)
        for k, v in score(base, truth, second).items(): agg["base"][k] += v
        for k, v in score(again, truth, second).items(): agg["learned"][k] += v
        agg["aliases"] += len(aliases)
        agg["alias_used"] += sum(1 for r in again if r.get("alias") and r["payment_id"] in second)
    out[f"tier{tier}"] = agg
print(json.dumps(out, indent=1))
