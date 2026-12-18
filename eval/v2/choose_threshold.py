"""Choose the auto threshold from the risk-coverage curve on validation ledgers, by a rule fixed here
before the curve was computed.

  python -m eval.v2.choose_threshold            (writes the threshold into engine2/score/model.json)

RULE (written before running): over the grid below, run the full pipeline (engine2, resolve v2, scorer)
on every val ledger at each threshold, with the real effect of earlier auto matches on later payments.
Take the smallest threshold such that, on hard ledgers:
  - pooled auto precision >= 0.990
  - lower end of its 95% ledger-bootstrap interval >= 0.980
  - wrong auto matches <= 0.005 of all payments
and on easy and on medium ledgers pooled auto precision >= 0.995.
If no grid value passes, no threshold is set and the scorer is not used.
The smallest passing value is taken because it gives the most automatic matches among those that pass.
Writes eval/results/v2_threshold_curve.json (the curve for the eval page) and the threshold into
model.json with this rule and the val numbers at the chosen point.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone

from engine2 import run, strip_trace
from engine2.score.model import MODEL_PATH, Scorer
from eval.gen2 import DATA_DIR, PROFILES
from eval.run_eval import RESULTS_DIR, read_csv
from eval.splits import SYNTH_V2, guard
from eval.v2.bootstrap import interval, ledger_counts

GRID = [0.50, 0.60, 0.70, 0.80, 0.85, 0.90, 0.92, 0.94, 0.95, 0.96, 0.97, 0.975, 0.98, 0.985, 0.99, 0.9925,
        0.995, 0.9975, 0.999]
RULE = ("smallest grid threshold with hard val precision >= 0.990, its 95% ledger-bootstrap lower bound >= 0.980, "
        "hard wrong autos <= 0.005 of payments, and easy and medium val precision >= 0.995")


def load_val():
    out = {}
    for prof in PROFILES:
        out[prof] = []
        for s in SYNTH_V2["val"]:
            d = DATA_DIR / f"{prof}_seed{s}"
            out[prof].append((read_csv(d / "invoices.csv"), read_csv(d / "bank.csv"),
                              json.load(open(d / "truth.json"))["payments"]))
    return out


def point(data, scorer, t) -> dict:
    res = {}
    for prof, ledgers in data.items():
        rows = [ledger_counts(strip_trace(run(inv, bank, scorer=scorer, threshold=t)["results"]), truth)
                for inv, bank, truth in ledgers]
        res[prof] = {m: interval(rows, m, b=1000) for m in ("auto_precision", "auto_coverage", "wrong_confident_rate",
                                                             "trap_handling", "payment_exact_match")}
    return res


def passes(pt) -> bool:
    h = pt["hard"]
    ok = (h["auto_precision"]["value"] or 0) >= 0.990 and (h["auto_precision"]["lo"] or 0) >= 0.980 \
        and h["wrong_confident_rate"]["value"] <= 0.005
    return ok and all((pt[p]["auto_precision"]["value"] or 1) >= 0.995 for p in ("easy", "medium"))


def main() -> None:
    guard({"val"}, False, "choose_threshold")
    data = load_val()
    spec = json.load(open(MODEL_PATH))
    scorer = Scorer(spec)
    curve = []
    for t in GRID:
        pt = point(data, scorer, t)
        curve.append({"threshold": t, "passes": passes(pt), **pt})
        h = pt["hard"]
        print(f"t={t:<7} hard prec {100 * (h['auto_precision']['value'] or 0):.2f}% (lo {100 * (h['auto_precision']['lo'] or 0):.2f}) "
              f"cov {100 * h['auto_coverage']['value']:.1f}% wrong {100 * h['wrong_confident_rate']['value']:.2f}% "
              f"| easy {100 * (pt['easy']['auto_precision']['value'] or 0):.2f}% medium {100 * (pt['medium']['auto_precision']['value'] or 0):.2f}%"
              f"{'  PASS' if passes(pt) else ''}")
    chosen = next((c for c in curve if c["passes"]), None)
    RESULTS_DIR.mkdir(exist_ok=True)
    (RESULTS_DIR / "v2_threshold_curve.json").write_text(json.dumps(
        {"created": datetime.now(timezone.utc).isoformat(timespec="seconds"), "rule": RULE, "model": spec["version"],
         "chosen": chosen["threshold"] if chosen else None, "curve": curve}, indent=1))
    spec["threshold"] = chosen["threshold"] if chosen else None
    spec["threshold_rule"] = RULE
    spec["threshold_set_on"] = "synthetic val ledgers 201 to 210 (easy, medium, hard); a pilot must set its own"
    MODEL_PATH.write_text(json.dumps(spec, indent=1))
    print(f"\nchosen threshold: {spec['threshold']}")


if __name__ == "__main__":
    main()
