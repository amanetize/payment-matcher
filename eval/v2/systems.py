"""Systems compared in v2 evals: name -> function(invoice_rows, bank_rows) -> results.

Each phase adds its systems here; the ablation runner compares any two on the same ledgers.
Phase 2: v1's systems only (no model calls).
"""

from __future__ import annotations

from engine import match
from engine2 import run, strip_trace

SYSTEMS = {
    "v1-rules": lambda inv, bank: match(inv, bank, mode="b0"),
    "v1-code": lambda inv, bank: match(inv, bank, mode="final"),
    "v2-code": lambda inv, bank: strip_trace(run(inv, bank, resolve="v1")["results"]),
    # Phase 4: reader v2 and the resolver (UPI ID and payer prefixes, identity memory), no model
    "v2-read": lambda inv, bank: strip_trace(run(inv, bank, resolve="v2")["results"]),
    "v2-read-automem": lambda inv, bank: strip_trace(run(inv, bank, resolve="v2", learn_from_auto=True)["results"]),
    # Phase 5: learned, calibrated scorer and the threshold chosen on val (engine2/score/model.json)
    "v2-scored": lambda inv, bank: strip_trace(run(inv, bank, scorer=_scorer())["results"]),
}

_SCORER = None


def _scorer():
    global _SCORER
    if _SCORER is None:
        from engine2.score.model import Scorer
        _SCORER = Scorer.load()
    return _SCORER

# Ablations: (variant, baseline, what the baseline adds over the variant)
ABLATIONS = [
    ("v1-rules", "v1-code", "stages 2 and 3: lump-sum search and short-pay hypotheses"),
    ("v1-code", "v2-read", "reader v2 and payer resolver (prefixes, UPI ID)"),
    ("v2-read", "v2-read-automem", "identity memory learned from auto matches in the same run"),
    ("v2-read", "v2-scored", "learned scorer with calibrated probability and threshold, replacing v1's routing rules"),
]
