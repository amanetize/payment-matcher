"""Phase 3 tests: reading any statement or invoice layout. Run: python -m unittest discover tests (no network)."""
import base64
import csv
import importlib.util
import io
import json
import sys
import unittest
from datetime import date
from pathlib import Path

from engine2.harness import ModelRouter
from engine2.ingest import TemplateStore, bank_rows, find_table, ingest, invoice_rows, read_xlsx, write_xlsx
from engine2.ingest.mapping import Mapping
from engine2.ingest.parse import parse_amount, parse_amount_suffix, parse_date
from engine2.ingest.validate import check_statement
from eval.run_eval import read_csv

ROOT = Path(__file__).resolve().parent.parent
V2 = ROOT / "eval" / "data" / "v2"


def to_csv(rows):
    buf = io.StringIO()
    csv.writer(buf).writerows(rows)
    return buf.getvalue()


def statement(seed: int, profile: str = "hard"):
    d = V2 / f"{profile}_seed{seed}"
    with open(d / "layouts" / "layout.json") as f:
        lay = json.load(f)
    with open(d / "layouts" / "statement.csv", newline="") as f:
        rows = list(csv.reader(f))
    return d, lay, rows


class Parse(unittest.TestCase):
    def test_amounts(self):
        self.assertEqual(parse_amount("1,23,456.78"), 12345678)
        self.assertEqual(parse_amount("(100.00)"), -10000)
        self.assertEqual(parse_amount("\u20b9 2,000"), 200000)
        self.assertIsNone(parse_amount("NEFT/ABC"))
        self.assertEqual(parse_amount_suffix("12,345.00 Cr"), (1234500, "CR"))
        self.assertEqual(parse_amount_suffix("50.00 Dr"), (5000, "DR"))

    def test_dates(self):
        self.assertEqual(parse_date("05/06/2026", "dmy"), date(2026, 6, 5))
        self.assertEqual(parse_date("05/06/2026", "mdy"), date(2026, 5, 6))
        self.assertIsNone(parse_date("25/06/2026", "mdy"))
        self.assertEqual(parse_date("05-Jun-2026", "mdy"), date(2026, 6, 5))
        self.assertEqual(parse_date("42915", "dmy"), date(2017, 6, 29))
        self.assertEqual(parse_date("2026-06-05 10:22", "dmy"), date(2026, 6, 5))


class Xlsx(unittest.TestCase):
    def test_round_trip(self):
        rows = [["Date", "Narration", "Amount"], ["2026-06-05", "UPI/1/A & B <x>", "1500.50"], ["2026-06-06", "", "007"]]
        # numbers come back as Excel holds them (1500.50 is the number 1500.5); text stays text
        self.assertEqual(read_xlsx(write_xlsx(rows)), [rows[0], ["2026-06-05", "UPI/1/A & B <x>", "1500.5"],
                                                       ["2026-06-06", "", "007"]])


class Layouts(unittest.TestCase):
    def test_every_hard_layout_maps_with_no_person(self):
        seen = set()
        for seed in range(101, 121):
            d, lay, rows = statement(seed)
            if lay["statement"]["layout"] in seen:
                continue
            seen.add(lay["statement"]["layout"])
            ing = ingest("s.csv", to_csv(rows), "statement")
            with self.subTest(layout=lay["statement"]["layout"]):
                self.assertEqual(ing.status, "mapped")
                self.assertEqual(ing.checked.strength, "strong")
                self.assertEqual(ing.mapping.roles, list(lay["statement"]["columns"].values()))
                got = [(r["date"], r["narration"], r["amount"]) for r in bank_rows(ing)]
                want = [(r["date"], r["narration"], r["amount"]) for r in read_csv(d / "bank.csv")]
                self.assertEqual(got, want)
        self.assertEqual(len(seen), 8)

    def test_xlsx_statement(self):
        d, lay, rows = statement(105)
        ing = ingest("s.xlsx", write_xlsx(rows), "statement")
        self.assertEqual(ing.status, "mapped")

    def test_invoice_exports(self):
        for seed in (101, 102, 103):
            d = V2 / f"hard_seed{seed}"
            with open(d / "layouts" / "invoices.csv", "rb") as f:
                ing = ingest("i.csv", f.read(), "invoices")
            self.assertEqual(ing.status, "mapped")
            got = [(r["invoice_id"], r["amount"]) for r in invoice_rows(ing)]
            self.assertEqual(got, [(r["invoice_id"], r["amount"]) for r in read_csv(d / "invoices.csv")])


class WrongMappingsRefused(unittest.TestCase):
    def test_swapped_credit_debit_refused_even_with_totals_row(self):
        for seed in range(101, 121):
            d, lay, rows = statement(seed)
            if lay["statement"]["layout"] == "L4":
                break
        roles = list(lay["statement"]["columns"].values())
        swapped = ["debit" if r == "credit" else "credit" if r == "debit" else r for r in roles]
        t = find_table("s.csv", to_csv(rows))
        self.assertNotEqual(check_statement(t, Mapping("statement", swapped, "x")).strength, "strong")
        # With the balance column removed only a totals row is left. It sums each column, so it agrees with a
        # swapped mapping too: it can never prove direction, and both readings wait for a person.
        bal = roles.index("balance")
        rows2 = [r[:bal] + r[bal + 1:] for r in rows]
        t2 = find_table("s.csv", to_csv(rows2))
        sw2 = [r for i, r in enumerate(swapped) if i != bal]
        ok2 = [r for i, r in enumerate(roles) if i != bal]
        self.assertEqual(check_statement(t2, Mapping("statement", ok2, "x")).strength, "weak")
        self.assertEqual(check_statement(t2, Mapping("statement", sw2, "x")).strength, "weak")

    def test_no_check_possible_means_a_person_confirms(self):
        d, lay, rows = statement(101)
        roles = list(lay["statement"]["columns"].values())
        keep = [i for i, r in enumerate(roles) if r != "balance"]
        rows2 = [[r[i] for i in keep] for r in rows]
        ing = ingest("s.csv", to_csv(rows2), "statement")
        self.assertEqual(ing.status, "needs_person")
        self.assertTrue(any("person" in p for p in ing.checked.problems))
        store = TemplateStore()
        ok = ingest("s.csv", to_csv(rows2), "statement", templates=store,
                    person={"roles": [roles[i] for i in keep]})
        self.assertEqual((ok.status, ok.mapping.source), ("mapped", "person"))
        again = ingest("s.csv", to_csv(rows2), "statement", templates=TemplateStore(list(store.items.values())))
        self.assertEqual((again.status, again.mapping.source), ("mapped", "template"))


class _Scripted:
    model = "fake/mapper"
    available = True

    def __init__(self, answer):
        self.answer = answer
        self.calls = 0

    def chat_json(self, system, user, max_tokens=400):
        self.calls += 1
        return self.answer


class ModelMapping(unittest.TestCase):
    rows = [["When", "What", "In", "Out", "Left"]] + [
        [f"2026-06-{d:02d}", f"UPI/{d}/PAYER{d}", f"{d * 100}.00" if d % 2 else "", "" if d % 2 else f"{d * 10}.00", ""]
        for d in range(1, 21)]

    def setUp(self):
        bal = 100000
        for r in self.rows[1:]:
            bal += round(float(r[2] or 0) * 100) - round(float(r[3] or 0) * 100)
            r[4] = f"{bal / 100:.2f}"

    def test_model_mapping_used_only_after_code_checks(self):
        good = _Scripted({"roles": ["date", "narration", "credit", "debit", "balance"], "date_order": "ymd"})
        ing = ingest("s.csv", to_csv(self.rows), "statement", router=ModelRouter({"T1": good}), tiers=("T1",))
        self.assertEqual((ing.status, ing.mapping.source, ing.checked.strength), ("mapped", "T1", "strong"))
        bad = _Scripted({"roles": ["date", "narration", "debit", "credit", "balance"], "date_order": "ymd"})
        ing = ingest("s.csv", to_csv(self.rows), "statement", router=ModelRouter({"T1": bad}), tiers=("T1",))
        self.assertEqual(ing.status, "needs_person")

    def test_malformed_model_answer_fails_closed(self):
        short = _Scripted({"roles": ["date", "narration"]})
        ing = ingest("s.csv", to_csv(self.rows), "statement", router=ModelRouter({"T1": short}), tiers=("T1",))
        self.assertEqual(ing.status, "needs_person")
        nonsense = _Scripted({"roles": ["date", "narration", "money", "debit", "balance"]})
        ing = ingest("s.csv", to_csv(self.rows), "statement", router=ModelRouter({"T1": nonsense}), tiers=("T1",))
        self.assertEqual(ing.status, "needs_person")


class Api(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        sys.path.insert(0, str(ROOT))
        spec = importlib.util.spec_from_file_location("api_match", ROOT / "api" / "match.py")
        cls.m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.m)

    def test_canonical_upload_same_as_engine_direct(self):
        # reading the files through ingest changes nothing: same results as calling engine2 on the CSV rows
        from engine2 import run, strip_trace
        inv = (ROOT / "public/samples/tier2/invoices.csv").read_text()
        bank = (ROOT / "public/samples/tier2/bank.csv").read_text()
        v2 = self.m.run({"invoices_csv": inv, "bank_csv": bank, "engine": "v2"}, "t")
        direct = run(list(csv.DictReader(io.StringIO(inv))), list(csv.DictReader(io.StringIO(bank))), scorer=self.m.SCORER)
        self.assertEqual(strip_trace(v2["results"]), strip_trace(direct["results"]))

    def test_xlsx_upload_and_template(self):
        d, lay, rows = statement(106)
        body = {"bank_file": {"name": "s.xlsx", "b64": base64.b64encode(write_xlsx(rows)).decode()},
                "invoices_file": {"name": "i.csv", "text": (d / "layouts" / "invoices.csv").read_text()}}
        out = self.m.run(body, "t")
        self.assertIn("summary", out)
        self.assertEqual(out["ingest"]["statement"]["mapping"]["source"], "T0")
        out2 = self.m.run({**body, "templates": out["templates_learned"]}, "t")
        self.assertEqual(out2["ingest"]["statement"]["mapping"]["source"], "template")


if __name__ == "__main__":
    unittest.main()
