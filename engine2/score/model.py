"""The learned scorer and the router that uses it. Plain Python: a logistic model and an isotonic
calibration map, read from model.json (trained offline by eval/v2/train_ranker.py on train ledgers).

Routing a payment:
  1. every suggestion gets a calibrated probability of being the right invoice set; suggestions are
     re-ordered by it
  2. code check: only a set that adds up exactly to the payment can be applied automatically
  3. auto if the top suggestion passes the code check and its probability is at least the threshold;
     otherwise review, with the suggestions in probability order. Unmatched payments are left alone.
The threshold comes from the risk-coverage curve on validation ledgers (eval/v2/choose_threshold.py).
"""

from __future__ import annotations

import bisect
import json
import math
from pathlib import Path

from .features import eligible, proposal_features

MODEL_PATH = Path(__file__).parent / "model.json"


class Scorer:
    def __init__(self, spec: dict):
        self.version = spec["version"]
        self.names = spec["features"]
        self.w = dict(zip(spec["features"], spec["weights"]))
        cal = spec.get("calibration") or {}
        self.cx, self.cy = cal.get("x", []), cal.get("y", [])
        self.threshold = spec.get("threshold")
        self.threshold_rule = spec.get("threshold_rule")

    @classmethod
    def load(cls, path: str | Path = MODEL_PATH) -> "Scorer":
        with open(path) as f:
            return cls(json.load(f))

    def raw(self, feats: dict[str, float]) -> float:
        z = sum(self.w.get(k, 0.0) * v for k, v in feats.items())
        return 1 / (1 + math.exp(-max(-30.0, min(30.0, z))))

    def calibrate(self, p: float) -> float:
        if not self.cx:
            return p
        i = bisect.bisect_left(self.cx, p)
        if i <= 0:
            return self.cy[0]
        if i >= len(self.cx):
            return self.cy[-1]
        x0, x1, y0, y1 = self.cx[i - 1], self.cx[i], self.cy[i - 1], self.cy[i]
        return y0 + (y1 - y0) * ((p - x0) / (x1 - x0) if x1 > x0 else 0)

    def prob(self, feats: dict[str, float]) -> float:
        return self.calibrate(self.raw(feats))


def route(r: dict, scorer: Scorer, threshold: float, invoices: dict, names: dict, prefix_hits) -> dict:
    """A copy of the result with probabilities, re-ordered suggestions and the status decided by threshold."""
    out = dict(r)
    out["code_status"], out["code_confidence"] = r["status"], r["confidence"]
    if r["status"] == "unmatched" or not r["suggestions"]:
        out["score"] = None
        return out
    probe = dict(out)
    probs = [scorer.prob(proposal_features(probe, i, invoices, names, prefix_hits)) for i in range(len(r["suggestions"]))]
    order = sorted(range(len(probs)), key=lambda i: (-probs[i], i))
    top = order[0]
    ok = eligible(r, top)
    p = probs[top]
    out["suggestions"] = [r["suggestions"][i] for i in order]
    out["score"] = {"p": round(p, 4), "threshold": threshold, "model": scorer.version, "eligible": ok,
                    "probs": [round(probs[i], 4) for i in order]}
    out["confidence"] = round(p, 3)
    pct = f"{100 * p:.1f}%"
    if ok and p >= threshold:
        out["status"] = "auto"
        out["allocations"] = out["suggestions"][0]["allocations"]
        if r["status"] != "auto":
            out["reason"] = (f"{r['reason']} The invoices add up exactly and the estimated chance this is right is {pct}, "
                             f"above the {100 * threshold:.1f}% bar, so it was applied.")
    else:
        out["status"] = "review"
        out["allocations"] = []
        if r["status"] == "auto":
            out["reason"] = (f"{r['reason']} The estimated chance this is right is {pct}, below the "
                             f"{100 * threshold:.1f}% bar for applying it without a person, so it waits for your check.")
    return out
