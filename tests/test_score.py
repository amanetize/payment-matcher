"""Phase 5 tests: features, calibrated scorer, routing by threshold. Run: python -m unittest discover tests"""
import csv
import json
import unittest
from pathlib import Path

from engine2 import run
from engine2.score.features import eligible
from engine2.score.model import MODEL_PATH, Scorer, route

V2 = Path(__file__).resolve().parent.parent / "eval" / "data" / "v2"


def ledger(name):
    with open(V2 / name / "invoices.csv") as f:
        inv = list(csv.DictReader(f))
    with open(V2 / name / "bank.csv") as f:
        bank = list(csv.DictReader(f))
    return inv, bank


def result(status="review", kind="lump_sum", amount=1000, allocs=((("INV-1", 600), ("INV-2", 400))), n=1):
    s = {"kind": kind, "customer_id": "C01", "allocations": [{"invoice_id": i, "amount": a} for i, a in allocs], "reason": ""}
    return {"payment_id": "P1", "date": "2026-07-01", "amount": amount, "status": status, "stage": 2, "confidence": 0.5,
            "suggestions": [dict(s) for _ in range(n)], "allocations": s["allocations"] if status == "auto" else [],
            "reason": "code reason", "payer": "", "channel": "UPI", "refs": []}


class _Const(Scorer):
    def __init__(self, p):
        super().__init__({"version": "const", "features": [], "weights": []})
        self.p = p

    def prob(self, feats):
        return self.p


class Eligibility(unittest.TestCase):
    def test_only_exact_sets_can_be_auto(self):
        self.assertTrue(eligible(result(), 0))
        self.assertFalse(eligible(result(amount=1100), 0))
        self.assertFalse(eligible(result(kind="deduction"), 0))
        self.assertFalse(eligible(result(kind="partial", allocs=(("INV-1", 1000),)), 0))


class Routing(unittest.TestCase):
    def test_threshold_decides(self):
        hi = route(result(), _Const(0.99), 0.96, {}, {}, lambda t, n: set())
        self.assertEqual((hi["status"], hi["code_status"]), ("auto", "review"))
        self.assertEqual(hi["allocations"], hi["suggestions"][0]["allocations"])
        lo = route(result(status="auto"), _Const(0.90), 0.96, {}, {}, lambda t, n: set())
        self.assertEqual((lo["status"], lo["allocations"]), ("review", []))
        self.assertIn("below", lo["reason"])

    def test_probability_never_overrides_the_code_check(self):
        out = route(result(kind="deduction", allocs=(("INV-1", 990),)), _Const(1.0), 0.5, {}, {}, lambda t, n: set())
        self.assertEqual(out["status"], "review")
        self.assertFalse(out["score"]["eligible"])

    def test_unmatched_left_alone(self):
        r = result(status="unmatched")
        r["suggestions"] = []
        out = route(r, _Const(1.0), 0.5, {}, {}, lambda t, n: set())
        self.assertEqual((out["status"], out["score"]), ("unmatched", None))


class TrainedModel(unittest.TestCase):
    def test_model_file(self):
        spec = json.load(open(MODEL_PATH))
        self.assertEqual(len(spec["features"]), len(spec["weights"]))
        self.assertIsNotNone(spec["threshold"])
        self.assertTrue(all(s >= 115 for s in spec["calibration_ledgers"]) and all(s <= 114 for s in spec["fit_ledgers"]))
        sc = Scorer(spec)
        ys = [sc.calibrate(x / 100) for x in range(101)]
        self.assertEqual(ys, sorted(ys))
        self.assertTrue(0 <= ys[0] <= ys[-1] <= 1)

    def test_every_auto_passes_code_check_and_bar(self):
        sc = Scorer.load()
        inv, bank = ledger("hard_seed103")
        for r in run(inv, bank, scorer=sc)["results"]:
            if r["status"] == "auto":
                self.assertGreaterEqual(r["score"]["p"], sc.threshold)
                self.assertEqual(sum(a["amount"] for a in r["allocations"]), r["amount"])
            if r.get("score"):
                self.assertEqual(r["score"]["probs"], sorted(r["score"]["probs"], reverse=True))

    def test_no_scorer_is_phase4(self):
        inv, bank = ledger("medium_seed104")
        a = [r["status"] for r in run(inv, bank)["results"]]
        self.assertTrue(all("score" not in r for r in run(inv, bank)["results"]))
        self.assertEqual(len(a), len(bank))


if __name__ == "__main__":
    unittest.main()
