"""Evaluate systems on generator v2 ledgers, per profile, with ledger-level intervals and ablations.

  python -m eval.v2.run_v2_eval --split val
  python -m eval.v2.run_v2_eval --split train --systems v1-code
  python -m eval.v2.run_v2_eval --split test --final-test        (final run only, logged)

Writes eval/results/v2_<split>.json and eval/results/v2_<split>.md. No model calls.
"""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone

from eval.gen2 import DATA_DIR, PROFILES
from eval.run_eval import RESULTS_DIR, read_csv
from eval.splits import SYNTH_V2, guard
from eval.v2.bootstrap import METRICS, interval, ledger_counts, paired_difference
from eval.v2.systems import ABLATIONS, SYSTEMS


def ledger_dirs(profile: str, split: str):
    for s in SYNTH_V2[split]:
        d = DATA_DIR / f"{profile}_seed{s}"
        if not d.exists():
            raise SystemExit(f"missing {d}; run: python -m eval.gen2 --split {split}")
        yield s, d


def evaluate_split(split: str, systems: list[str]) -> dict:
    out = {"created": datetime.now(timezone.utc).isoformat(timespec="seconds"), "split": split,
           "unit": "ledger", "profiles": {}}
    for prof in PROFILES:
        rows = {name: [] for name in systems}
        for seed, d in ledger_dirs(prof, split):
            inv, bank = read_csv(d / "invoices.csv"), read_csv(d / "bank.csv")
            truth = json.load(open(d / "truth.json"))["payments"]
            for name in systems:
                rows[name].append({"seed": seed, **ledger_counts(SYSTEMS[name](inv, bank), truth)})
        p = {"ledgers": len(next(iter(rows.values()))), "payments": sum(r["payments"] for r in next(iter(rows.values()))),
             "systems": {name: {m: interval(rows[name], m) for m in METRICS} for name in systems},
             "ablations": [], "per_ledger": rows}
        for variant, base, what in ABLATIONS:
            if variant in rows and base in rows:
                p["ablations"].append({"variant": variant, "baseline": base, "baseline_adds": what,
                                       **{m: paired_difference(rows[variant], rows[base], m)
                                          for m in ("auto_precision", "auto_coverage", "payment_exact_match")}})
        out["profiles"][prof] = p
    return out


def pct(x):
    return "n/a" if x is None else f"{100 * x:.1f}%"


def report(res: dict) -> str:
    lines = [f"# v2 evaluation, {res['split']} ledgers", "",
             f"Run {res['created']}. Synthetic ledgers from generator v2. Intervals: 95%, bootstrap over ledgers, "
             "not payments. Counts beside each value.", ""]
    for prof, p in res["profiles"].items():
        systems = list(p["systems"])
        lines += [f"## {prof}: {p['ledgers']} ledgers, {p['payments']} payments", "",
                  "| Metric | " + " | ".join(systems) + " |", "|---|" + "---|" * len(systems)]
        for m in METRICS:
            cells = []
            for s in systems:
                v = p["systems"][s][m]
                cells.append("n/a" if v["value"] is None else
                             f"{pct(v['value'])} ({pct(v['lo'])} to {pct(v['hi'])}), {v['num']}/{v['den']}")
            lines.append(f"| {m} | " + " | ".join(cells) + " |")
        for a in p["ablations"]:
            lines += ["", f"Ablation: {a['baseline']} over {a['variant']} ({a['baseline_adds']}):"]
            for m in ("auto_precision", "auto_coverage", "payment_exact_match"):
                d = a[m]
                if d["diff"] is not None:
                    lines.append(f"- {m}: {100 * d['diff']:+.1f} points ({100 * d['lo']:+.1f} to {100 * d['hi']:+.1f})")
        lines.append("")
    return "\n".join(lines)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", choices=["train", "val", "test"], default="val")
    ap.add_argument("--systems", nargs="+", default=list(SYSTEMS))
    ap.add_argument("--final-test", action="store_true")
    a = ap.parse_args()
    guard({a.split}, a.final_test, f"run_v2_eval split {a.split}")
    res = evaluate_split(a.split, a.systems)
    RESULTS_DIR.mkdir(exist_ok=True)
    (RESULTS_DIR / f"v2_{a.split}.json").write_text(json.dumps(res, indent=1))
    (RESULTS_DIR / f"v2_{a.split}.md").write_text(report(res))
    for prof, p in res["profiles"].items():
        v = p["systems"][a.systems[-1]]
        print(f"{prof}: {a.systems[-1]} auto precision {pct(v['auto_precision']['value'])} "
              f"({pct(v['auto_precision']['lo'])} to {pct(v['auto_precision']['hi'])}), "
              f"coverage {pct(v['auto_coverage']['value'])}")


if __name__ == "__main__":
    main()
