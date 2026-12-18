"""Log of the model's (stage 4) mistakes, checked against the answer key.

Every decision the model made in a saved run of eval.run_llm_eval is compared with truth.json and
put in one category. Train runs get one entry per mistake (problem, what the model did, how it
was caught, the fix to try). Val runs get counts only, so nobody tunes on single val cases.
Test runs are refused without --final-test.

Usage: python -m eval.model_error_log eval/results/llm_groq_gptoss20b_train_tier3.json
       python -m eval.model_error_log eval/results/llm_groq_gptoss20b_final_tier3_seed4.json ... --out x.md
"""

from __future__ import annotations

import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path

from eval.run_eval import DATA_DIR
from eval.splits import guard, split_of_seed

# Category -> (harm, how it is caught, fix to try). Harm: "wrong auto" costs most (a confident wrong
# match), "misleads reviewer" puts a wrong answer first, "missed" costs coverage only.
CATEGORIES = {
    "payer: wrong customer, auto-confirmed": (
        "wrong auto", "answer key; in production only a reviewer or the customer would notice",
        "Require the payer string to share a token or prefix with the chosen customer's name, proprietor "
        "or a learned alias before a model pick can auto-confirm."),
    "payer: right customer, wrong invoices, auto-confirmed": (
        "wrong auto", "answer key",
        "Code's fault more than the model's: a unique exact set was a part payment or advance. Do not "
        "auto-confirm a model-resolved payer when the amount is round or the customer has other open "
        "review items."),
    "payer: wrong customer suggested first": (
        "misleads reviewer", "answer key; reviewer rejects the first suggestion",
        "Show the model's pick beside the code's order instead of replacing it, until its accuracy on "
        "medium-confidence picks is measured."),
    "payer: said unsure, the customer was findable": (
        "missed", "answer key", "Add proprietor and sister-concern names to the customer list sent to the model."),
    "payer: right customer, left for review": ("none", "", ""),
    "payer: right customer, auto-confirmed": ("none", "", ""),
    "payer: rightly unsure (no customer)": ("none", "", ""),
    "tie-break: moved a wrong option to the top": (
        "misleads reviewer", "answer key",
        "Only let the model reorder when it says the options are distinguishable, and keep the code's "
        "oldest-first order otherwise."),
    "tie-break: kept a wrong option on top, right one was listed": (
        "missed", "answer key", "Check the prompt states invoice dates and the oldest-first habit clearly."),
    "tie-break: moved the right option to the top": ("none", "", ""),
    "tie-break: kept the right option on top": ("none", "", ""),
    "tie-break: right answer not among the options": (
        "not the model", "answer key", "Code stage: the candidate search missed the true set."),
    "tie-break: not checkable (older run file)": ("unknown", "", ""),
    "call failed or unparseable": (
        "missed", "llm.ok is false", "Retry once, then leave the code's result (already the behaviour)."),
}


def aset(allocs) -> frozenset:
    if not allocs:
        return frozenset()
    if isinstance(allocs[0], dict):
        return frozenset((a["invoice_id"], a["amount"]) for a in allocs)
    return frozenset((a[0], a[1]) for a in allocs)


def classify(o: dict, t: dict) -> str:
    l = o["llm"]
    if not l.get("ok"):
        return "call failed or unparseable"
    if "job" not in l:  # older run files: no job, verdict, options or allocations saved
        if "customer_id" not in l:
            return "tie-break: not checkable (older run file)"
        cid, auto = l.get("customer_id"), o.get("status") == "auto"
        if cid is None:
            return "payer: said unsure, the customer was findable" if t.get("customer_id") else "payer: rightly unsure (no customer)"
        if cid != t.get("customer_id"):
            return "payer: wrong customer, auto-confirmed" if auto else "payer: wrong customer suggested first"
        return "payer: right customer, auto-confirmed" if auto else "payer: right customer, left for review"
    truth_set, truth_cid = aset(t["allocations"]), t.get("customer_id")
    if l.get("job") == "payer_resolution":
        cid = l.get("customer_id")
        if l.get("verdict") == "auto":
            if aset(o.get("allocations")) == truth_set:
                return "payer: right customer, auto-confirmed"
            return ("payer: right customer, wrong invoices, auto-confirmed" if cid == truth_cid
                    else "payer: wrong customer, auto-confirmed")
        if cid is None:
            return "payer: said unsure, the customer was findable" if truth_cid else "payer: rightly unsure (no customer)"
        return "payer: right customer, left for review" if cid == truth_cid else "payer: wrong customer suggested first"
    if l.get("job") == "tie_break":
        opts = l.get("code_suggestions") or []
        sets = [aset(s["allocations"]) for s in opts]
        if truth_set not in sets:
            return "tie-break: right answer not among the options"
        top = sets[l["ranking"][0]] if l.get("ranking") else sets[0]
        code_right = sets[0] == truth_set
        if top == truth_set:
            return "tie-break: kept the right option on top" if code_right else "tie-break: moved the right option to the top"
        return "tie-break: moved a wrong option to the top" if code_right else "tie-break: kept a wrong option on top, right one was listed"
    return "call failed or unparseable"


def load_truth(tier: int, seed: int) -> dict:
    return json.load(open(DATA_DIR / f"tier{tier}_seed{seed}" / "truth.json"))["payments"]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("runs", nargs="+", help="eval/results/llm_*.json files")
    ap.add_argument("--out", default=None)
    ap.add_argument("--final-test", action="store_true")
    a = ap.parse_args()

    rows = []  # (split, seed, run, payment output, truth, category)
    model = None
    for f in a.runs:
        d = json.load(open(f))
        model = d["meta"].get("model")
        tier = d["meta"]["tier"]
        for r in d["final_llm"]:
            split = split_of_seed(r["seed"])
            guard({split}, a.final_test, f"model_error_log seed {r['seed']}")
            truth = load_truth(tier, r["seed"])
            for o in r["llm_outputs"]:
                rows.append((split, r["seed"], r["run"], o, truth[o["payment_id"]], classify(o, truth[o["payment_id"]])))

    L = [f"# Model mistake log ({model})", "",
         "Each decision the model made, checked against the answer key. Generated by `eval/model_error_log.py`.",
         "Train runs list every mistake; val runs show counts only.", ""]
    for split in ("train", "val", "test"):
        sr = [x for x in rows if x[0] == split]
        if not sr:
            continue
        seeds = sorted({x[1] for x in sr})
        c = Counter(x[5] for x in sr)
        L += [f"## {split.capitalize()} seeds {seeds}: {len(sr)} model decisions", "",
              "| Outcome | Count | Harm |", "|---|---|---|"]
        for cat in CATEGORIES:
            if c[cat]:
                L.append(f"| {cat} | {c[cat]} | {CATEGORIES[cat][0]} |")
        conf = defaultdict(Counter)
        for x in sr:
            l = x[3]["llm"]
            if l.get("customer_id") and l.get("job", "payer_resolution") == "payer_resolution":
                conf[l.get("confidence")][x[3]["llm"]["customer_id"] == x[4].get("customer_id")] += 1
        if conf:
            L += ["", "Payer picks by stated confidence (right / wrong): " + ", ".join(
                f"{k} {v[True]} / {v[False]}" for k, v in sorted(conf.items()))]
        L.append("")
        if split == "val":
            continue
        mistakes = [x for x in sr if CATEGORIES[x[5]][0] not in ("none", "unknown")]
        by_cat = defaultdict(list)
        for x in mistakes:
            by_cat[x[5]].append(x)
        for cat, xs in sorted(by_cat.items(), key=lambda kv: -len(kv[1])):
            harm, caught, fix = CATEGORIES[cat]
            L += [f"### {cat} ({len(xs)}, {harm})", "", f"- **How it was caught:** {caught}.", f"- **Fix to try:** {fix}", ""]
            for _, seed, run, o, t, _ in xs:
                l = o["llm"]
                did = (f"picked {l.get('customer_name') or l.get('customer_id')} ({l.get('confidence')})"
                       if l.get("job") == "payer_resolution" else f"ranking {l.get('ranking')}, distinguishable {l.get('distinguishable')}")
                L.append(f"- seed {seed} {o['payment_id']}: `{o.get('narration')}` {(o.get('amount') or 0) / 100:,.2f}. "
                         f"Truth: {t['scenario']}, customer {t.get('customer_id')}, {t.get('note') or ''}. "
                         f"Model {did}: \"{l.get('reason', '')}\"")
            L.append("")
    md = "\n".join(L)
    if a.out:
        Path(a.out).write_text(md)
    print(md)


if __name__ == "__main__":
    main()
