"""Phase 2 tests: generator v2, splits, ledger bootstrap, targets. Run: python -m unittest discover tests"""
import csv
import json
import tempfile
import unittest
from pathlib import Path

from eval import generate as g1
from eval.gen2 import PROFILES, generate, statement_rows, write
from eval.splits import SYNTH_V2, split_of_seed
from eval.v2.bootstrap import interval, paired_difference, pooled

DATA = Path(__file__).resolve().parent.parent / "eval" / "data"


class V1GeneratorUnchanged(unittest.TestCase):
    def test_v1_ledgers_still_byte_identical(self):
        for tier, seed in ((1, 1), (2, 4), (3, 8)):
            ds = g1.generate(tier, seed)
            d = DATA / f"tier{tier}_seed{seed}"
            with open(d / "bank.csv") as f:
                self.assertEqual(list(csv.DictReader(f)), ds["bank"])
            with open(d / "truth.json") as f:
                self.assertEqual(json.load(f)["payments"], json.loads(json.dumps(ds["truth"])))


class Splits(unittest.TestCase):
    def test_v2_seed_ranges(self):
        self.assertEqual(split_of_seed(101), "train")
        self.assertEqual(split_of_seed(210), "val")
        self.assertEqual(split_of_seed(305), "test")
        self.assertFalse(set(SYNTH_V2["train"]) & set(SYNTH_V2["val"]) or set(SYNTH_V2["val"]) & set(SYNTH_V2["test"]))


class Generator2(unittest.TestCase):
    def test_deterministic(self):
        a, b = generate("hard", 102), generate("hard", 102)
        self.assertEqual(a["bank"], b["bank"])
        self.assertEqual(a["truth"], b["truth"])

    def test_ledger_unchanged_only_bank_text_differs(self):
        v2, v1 = generate("hard", 103), g1.generate(3, 103)
        self.assertEqual(v2["invoices"], v1["invoices"])
        self.assertEqual([(b["payment_id"], b["amount"]) for b in v2["bank"]],
                         [(b["payment_id"], b["amount"]) for b in v1["bank"]])
        self.assertNotEqual([b["narration"] for b in v2["bank"]], [b["narration"] for b in v1["bank"]])

    def test_hard_text_fits_real_field_width(self):
        ds = generate("hard", 104)
        self.assertLessEqual(max(len(b["narration"]) for b in ds["bank"]), 32)

    def test_stable_tokens_per_party(self):
        ds = generate("hard", 105)
        seen = {}
        for pid, t in ds["truth"].items():
            if t.get("vpa") and t.get("party") == "name":
                seen.setdefault(t["customer_id"], set()).add(t["vpa"])
        self.assertTrue(seen)
        self.assertTrue(all(len(v) == 1 for v in seen.values()))

    def test_statement_running_balance_and_truth(self):
        for prof, seed in (("hard", 101), ("hard", 108), ("medium", 102), ("easy", 101)):
            ds = generate(prof, seed)
            with tempfile.TemporaryDirectory() as tmp:
                out = Path(tmp) / "x"
                write(ds, out, seed)
                with open(out / "layouts" / "layout.json") as f:
                    lay = json.load(f)
                with open(out / "layouts" / "statement.csv") as f:
                    rows = list(csv.reader(f))
            st = lay["statement"]
            self.assertIn(st["layout"], PROFILES[prof]["layouts"])
            self.assertEqual(len(st["credit_rows"]), len(ds["bank"]))
            body = rows[st["header_row"] + 1: len(rows) - st["totals_rows"]]
            self.assertEqual(len(body), len(statement_rows(ds["credits"], seed)[0]))

    def test_layout_cycle_covers_all_hard_layouts(self):
        used = {PROFILES["hard"]["layouts"][s % 8] for s in SYNTH_V2["train"]}
        self.assertEqual(used, set(PROFILES["hard"]["layouts"]))


class Bootstrap(unittest.TestCase):
    rows = [{"auto": 10, "auto_correct": 9, "payments": 20}, {"auto": 30, "auto_correct": 30, "payments": 40}]

    def test_pooled_is_sum_over_sum(self):
        self.assertAlmostEqual(pooled(self.rows, "auto_precision"), 39 / 40)

    def test_interval_contains_point(self):
        iv = interval(self.rows, "auto_precision", b=300)
        self.assertLessEqual(iv["lo"], iv["value"])
        self.assertGreaterEqual(iv["hi"], iv["value"])
        self.assertEqual((iv["num"], iv["den"]), (39, 40))

    def test_paired_difference_zero_for_same_rows(self):
        d = paired_difference(self.rows, self.rows, "auto_coverage", b=200)
        self.assertEqual((d["diff"], d["lo"], d["hi"]), (0, 0, 0))


class Targets(unittest.TestCase):
    def test_criteria_file_well_formed(self):
        with open(Path(__file__).resolve().parent.parent / "eval" / "v2" / "criteria.json") as f:
            c = json.load(f)
        self.assertIn(c["status"], ("draft", "frozen"))
        ids = [t["id"] for t in c["targets"]]
        self.assertEqual(len(ids), len(set(ids)))
        if c["status"] == "frozen":
            from eval.v2.criteria import targets_hash
            self.assertEqual(c["sha256"], targets_hash(c))


if __name__ == "__main__":
    unittest.main()
