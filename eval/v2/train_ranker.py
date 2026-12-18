"""Train the proposal scorer on train ledgers only, calibrate it, and export engine2/score/model.json.

  python -m eval.v2.train_ranker

Data: generator v2 train ledgers (seeds 101 to 120, easy, medium and hard). Seeds 101 to 114 fit the
logistic model; 115 to 120 fit the isotonic calibration and report calibration error. Val and test are
not read. Each row is one suggestion of one payment, labelled right if its invoice set and amounts equal
the truth. Proposals come from engine2 (resolve v2) with scoring off.

Plain Python: L2-regularised logistic regression by mini-batch Adam, fixed seed.
"""

from __future__ import annotations

import json
import math
import random
from datetime import datetime, timezone

from engine.pipeline import load_invoices
from engine2 import run
from engine2.resolve.retrieval import Resolver
from engine2.score.features import eligible, proposal_features
from engine2.score.model import MODEL_PATH
from eval.gen2 import DATA_DIR, PROFILES
from eval.run_eval import alloc_set, read_csv
from eval.splits import SYNTH_V2

FIT = [s for s in SYNTH_V2["train"] if s <= 114]
CAL = [s for s in SYNTH_V2["train"] if s >= 115]
VERSION = "ranker-v1"


def rows_for(seeds: list[int]) -> list[tuple[dict, int, bool, str]]:
    """(features, label, eligible, ledger) per suggestion."""
    out = []
    for prof in PROFILES:
        for s in seeds:
            d = DATA_DIR / f"{prof}_seed{s}"
            inv, bank = read_csv(d / "invoices.csv"), read_csv(d / "bank.csv")
            truth = json.load(open(d / "truth.json"))["payments"]
            invoices, customers = load_invoices(inv)
            by_id = {i.invoice_id: i for i in invoices}
            names = {c.customer_id: c.name for c in customers}
            res = Resolver(customers)
            for r in run(inv, bank)["results"]:
                r = {**r, "code_status": r["status"], "code_confidence": r["confidence"]}
                T = alloc_set(truth[r["payment_id"]]["allocations"])
                for i, sg in enumerate(r["suggestions"]):
                    out.append((proposal_features(r, i, by_id, names, res.prefix_hits),
                                int(alloc_set(sg["allocations"]) == T), eligible(r, i), f"{prof}_{s}"))
    return out


def train(rows, names: list[str], epochs: int = 40, lr: float = 0.05, l2: float = 1e-4, batch: int = 64, seed: int = 7):
    idx = {n: j for j, n in enumerate(names)}
    data = [([(idx[k], v) for k, v in f.items() if k in idx and v], y) for f, y, _, _ in rows]
    w = [0.0] * len(names)
    m, v = [0.0] * len(names), [0.0] * len(names)
    b1, b2, eps, t = 0.9, 0.999, 1e-8, 0
    rng = random.Random(seed)
    for ep in range(epochs):
        rng.shuffle(data)
        for start in range(0, len(data), batch):
            g: dict[int, float] = {}
            chunk = data[start:start + batch]
            for x, y in chunk:
                z = sum(w[j] * val for j, val in x)
                p = 1 / (1 + math.exp(-max(-30.0, min(30.0, z))))
                err = p - y
                for j, val in x:
                    g[j] = g.get(j, 0.0) + err * val
            t += 1
            for j, gj in g.items():
                gj = gj / len(chunk) + l2 * w[j]
                m[j] = b1 * m[j] + (1 - b1) * gj
                v[j] = b2 * v[j] + (1 - b2) * gj * gj
                mh, vh = m[j] / (1 - b1 ** t), v[j] / (1 - b2 ** t)
                w[j] -= lr * mh / (math.sqrt(vh) + eps)
    return w


def predict(w, names, f):
    z = sum(w[j] * f.get(n, 0.0) for j, n in enumerate(names))
    return 1 / (1 + math.exp(-max(-30.0, min(30.0, z))))


def isotonic(xs: list[float], ys: list[int]) -> tuple[list[float], list[float]]:
    """Pool adjacent violators; returns breakpoints (block mean x, block mean y), increasing."""
    pts = sorted(zip(xs, ys))
    blocks = []  # [sum_x, sum_y, n]
    for x, y in pts:
        blocks.append([x, float(y), 1])
        while len(blocks) > 1 and blocks[-2][1] / blocks[-2][2] >= blocks[-1][1] / blocks[-1][2]:
            a = blocks.pop()
            blocks[-1] = [blocks[-1][0] + a[0], blocks[-1][1] + a[1], blocks[-1][2] + a[2]]
    return [b[0] / b[2] for b in blocks], [b[1] / b[2] for b in blocks]


def ece(ps: list[float], ys: list[int], bins: int = 10) -> float:
    tot = len(ps)
    e = 0.0
    for b in range(bins):
        sel = [(p, y) for p, y in zip(ps, ys) if b / bins <= p < (b + 1) / bins or (b == bins - 1 and p == 1.0)]
        if sel:
            e += len(sel) / tot * abs(sum(p for p, _ in sel) / len(sel) - sum(y for _, y in sel) / len(sel))
    return e


def logloss(ps, ys):
    return -sum(math.log(min(1 - 1e-9, max(1e-9, p if y else 1 - p))) for p, y in zip(ps, ys)) / len(ps)


def main() -> None:
    fit_rows, cal_rows = rows_for(FIT), rows_for(CAL)
    names = sorted({k for f, _, _, _ in fit_rows for k in f})
    w = train(fit_rows, names)
    raw_cal = [predict(w, names, f) for f, _, _, _ in cal_rows]
    y_cal = [y for _, y, _, _ in cal_rows]
    cx, cy = isotonic(raw_cal, y_cal)
    spec = {"version": VERSION, "trained": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "fit_ledgers": FIT, "calibration_ledgers": CAL, "profiles": list(PROFILES),
            "features": names, "weights": [round(x, 6) for x in w],
            "calibration": {"x": [round(x, 6) for x in cx], "y": [round(y, 6) for y in cy]},
            "threshold": None, "threshold_rule": None}
    from engine2.score.model import Scorer
    sc = Scorer(spec)
    cal_p = [sc.calibrate(p) for p in raw_cal]
    elig = [(p, y) for p, (_, y, e, _) in zip(cal_p, cal_rows) if e]
    spec["metrics"] = {
        "fit_rows": len(fit_rows), "calibration_rows": len(cal_rows),
        "fit_positive_share": sum(y for _, y, _, _ in fit_rows) / len(fit_rows),
        "calibration_logloss_raw": logloss(raw_cal, y_cal), "calibration_logloss": logloss(cal_p, y_cal),
        "ece_raw": ece(raw_cal, y_cal), "ece_calibrated_in_sample": ece(cal_p, y_cal),
        "eligible_rows_calibration": len(elig),
    }
    MODEL_PATH.write_text(json.dumps(spec, indent=1))
    print(json.dumps(spec["metrics"], indent=1))
    top = sorted(zip(names, w), key=lambda x: -abs(x[1]))[:12]
    print("largest weights:", ", ".join(f"{n} {x:+.2f}" for n, x in top))


if __name__ == "__main__":
    main()
