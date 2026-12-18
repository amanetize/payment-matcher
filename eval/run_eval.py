"""Run systems over the generated datasets and save metrics.

Usage: python -m eval.run_eval --split train          (seeds 1 to 3: look at anything, tune)
       python -m eval.run_eval --split val            (seeds 4 to 8: check a change, aggregates only)
       python -m eval.run_eval --split test --final-test   (seeds 9 to 13: the final run only, logged)

Splits live in eval/splits.py. Writes eval/results/metrics_<split>.json, failures_<split>.json
and report_<split>.md.
"""

from __future__ import annotations

import argparse
import csv
import json
import subprocess
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

from engine import match
from eval.splits import SYNTH, guard, split_of_seed

DATA_DIR = Path(__file__).parent / "data"
RESULTS_DIR = Path(__file__).parent / "results"
SYSTEMS = {"B0": "b0", "Final (stages 0 to 3)": "final"}


def read_csv(p: Path) -> list[dict]:
    with open(p, newline="") as f:
        return list(csv.DictReader(f))


def alloc_set(allocs) -> frozenset:
    if allocs and isinstance(allocs[0], dict):
        return frozenset((a["invoice_id"], a["amount"]) for a in allocs)
    return frozenset((i, a) for i, a in allocs)


def predicted(r: dict) -> frozenset:
    if r["status"] == "auto":
        return alloc_set(r["allocations"])
    if r["status"] == "review" and r["suggestions"]:
        return alloc_set(r["suggestions"][0]["allocations"])
    return frozenset()


def evaluate(results: list[dict], truth: dict) -> tuple[dict, list[dict]]:
    n = len(results)
    auto = auto_ok = review = unmatched = 0
    exact = 0
    tp = fp = fn = 0
    traps = traps_review = 0
    rev_with_truth = rev_hit3 = 0
    non_inv = non_inv_unmatched = 0
    status_ok = 0
    llm = 0
    failures = []
    for r in results:
        t = truth[r["payment_id"]]
        T = alloc_set(t["allocations"])
        P = predicted(r)
        ok = P == T
        exact += ok
        tp += len(P & T)
        fp += len(P - T)
        fn += len(T - P)
        status_ok += r["status"] == t["expected_status"]
        llm += bool(r.get("needs_llm"))
        if r["status"] == "auto":
            auto += 1
            auto_ok += ok
        elif r["status"] == "review":
            review += 1
            rev_with_truth += 1
            if any(alloc_set(s["allocations"]) == T for s in r["suggestions"][:3]):
                rev_hit3 += 1
        else:
            unmatched += 1
        if t["scenario"] == "trap":
            traps += 1
            traps_review += r["status"] == "review"
        if t["scenario"] == "non_invoice":
            non_inv += 1
            non_inv_unmatched += r["status"] == "unmatched"

        category = None
        if r["status"] == "auto" and not ok:
            category = f"wrong auto: {t['scenario']}"
        elif t["expected_status"] == "auto" and r["status"] != "auto":
            category = f"missed auto ({r['status']}): {t['scenario']}"
        elif r["status"] == "review" and not any(alloc_set(s["allocations"]) == T for s in r["suggestions"][:3]):
            category = f"review without right answer in top 3: {t['scenario']}"
        elif t["expected_status"] == "review" and r["status"] == "unmatched":
            category = f"unmatched, should be review: {t['scenario']}"
        elif t["expected_status"] == "unmatched" and r["status"] != "unmatched":
            category = f"non-invoice credit matched: {t['scenario']}"
        if category:
            failures.append({"category": category, "payment_id": r["payment_id"], "narration": r["narration"],
                             "amount": r["amount"], "status": r["status"], "reason": r["reason"],
                             "predicted": sorted(P), "truth": sorted(T), "truth_note": t["note"]})

    prec = tp / (tp + fp) if tp + fp else 0.0
    rec = tp / (tp + fn) if tp + fn else 0.0
    m = {
        "payments": n,
        "auto_precision": auto_ok / auto if auto else None,
        "wrong_confident_rate": (auto - auto_ok) / n,
        "auto_coverage": auto / n,
        "review_share": review / n,
        "unmatched_share": unmatched / n,
        "payment_exact_match": exact / n,
        "allocation_f1": 2 * prec * rec / (prec + rec) if prec + rec else 0.0,
        "trap_handling": traps_review / traps if traps else None,
        "review_recall_top3": rev_hit3 / rev_with_truth if rev_with_truth else None,
        "non_invoice_unmatched": non_inv_unmatched / non_inv if non_inv else None,
        "status_accuracy": status_ok / n,
        "llm_call_rate_projected": llm / n,
        "counts": {"auto": auto, "auto_correct": auto_ok, "review": review, "unmatched": unmatched, "traps": traps},
    }
    return m, failures


def run(seeds: list[int]) -> dict:
    out = {"runs": [], "failures": []}
    for tier in (1, 2, 3):
        for seed in seeds:
            d = DATA_DIR / f"tier{tier}_seed{seed}"
            inv, bank = read_csv(d / "invoices.csv"), read_csv(d / "bank.csv")
            truth = json.load(open(d / "truth.json"))["payments"]
            for name, mode in SYSTEMS.items():
                results = match(inv, bank, mode=mode)
                m, fails = evaluate(results, truth)
                split = split_of_seed(seed)
                out["runs"].append({"system": name, "tier": tier, "seed": seed, "split": split, "metrics": m})
                for f in fails:
                    f.update(system=name, tier=tier, seed=seed, split=split)
                out["failures"].extend(fails)
    return out


def git_rev() -> str | None:
    try:
        return subprocess.check_output(["git", "rev-parse", "--short", "HEAD"], stderr=subprocess.DEVNULL,
                                       cwd=Path(__file__).parent).decode().strip()
    except Exception:
        return None


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", choices=["train", "val", "test"], required=True)
    ap.add_argument("--final-test", action="store_true", help="unlock the test split (final run only)")
    a = ap.parse_args()
    guard({a.split}, a.final_test, f"run_eval --split {a.split}")
    seeds = SYNTH[a.split]
    out = run(seeds)
    out["meta"] = {"created": datetime.now(timezone.utc).isoformat(timespec="seconds"), "split": a.split,
                   "git": git_rev(), "systems": list(SYSTEMS)}
    RESULTS_DIR.mkdir(exist_ok=True)
    suffix = f"_{a.split}"
    json.dump({"meta": out["meta"], "runs": out["runs"]}, open(RESULTS_DIR / f"metrics{suffix}.json", "w"), indent=1)
    json.dump(out["failures"], open(RESULTS_DIR / f"failures{suffix}.json", "w"), indent=1)
    from eval.report import render
    md = render(out)
    (RESULTS_DIR / f"report{suffix}.md").write_text(md)
    print(md)


if __name__ == "__main__":
    main()
