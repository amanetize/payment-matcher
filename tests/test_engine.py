"""Run: python -m unittest discover tests"""
import unittest

from engine import match
from engine.normalize import name_score, parse_narration, to_paise

INVOICES = [
    {"invoice_id": "INV-101", "customer_id": "C1", "customer_name": "Sharma Traders", "invoice_date": "2026-06-01", "amount": "40,000"},
    {"invoice_id": "INV-102", "customer_id": "C1", "customer_name": "Sharma Traders", "invoice_date": "2026-06-05", "amount": "25000"},
    {"invoice_id": "INV-103", "customer_id": "C1", "customer_name": "Sharma Traders", "invoice_date": "2026-06-09", "amount": "10000.00"},
    {"invoice_id": "INV-104", "customer_id": "C2", "customer_name": "Gupta Stores", "invoice_date": "2026-06-10", "amount": "18000"},
]


class PlanExample(unittest.TestCase):
    def setUp(self):
        bank = [
            {"payment_id": "P1", "date": "2026-07-01", "narration": "UPI/412345678901/SHARMA T/sharmat@ybl/PAYMENT", "amount": "75000"},
            {"payment_id": "P2", "date": "2026-07-02", "narration": "NEFT-HDFCN5202611301234-GUPTA STORES-DUES-XXXXXX1234", "amount": "17000"},
            {"payment_id": "P3", "date": "2026-07-03", "narration": "INT CR FOR QTR ENDING 30-09-2026", "amount": "123.45"},
        ]
        self.res = {r["payment_id"]: r for r in match(INVOICES, bank)}

    def test_lump_sum_auto(self):
        r = self.res["P1"]
        self.assertEqual(r["status"], "auto")
        self.assertEqual({a["invoice_id"] for a in r["allocations"]}, {"INV-101", "INV-102", "INV-103"})

    def test_short_pay_goes_to_review(self):
        self.assertEqual(self.res["P2"]["status"], "review")
        self.assertEqual(self.res["P2"]["suggestions"][0]["allocations"][0]["invoice_id"], "INV-104")

    def test_interest_unmatched(self):
        self.assertEqual(self.res["P3"]["status"], "unmatched")

    def test_b0_has_no_lump_sums(self):
        r = match(INVOICES, [{"payment_id": "P1", "date": "2026-07-01", "narration": "UPI/1/SHARMA T/x@ybl/PAYMENT", "amount": "75000"}], mode="b0")
        self.assertEqual(r[0]["status"], "unmatched")


class Normalize(unittest.TestCase):
    def test_paise(self):
        self.assertEqual(to_paise("1,234.5"), 123450)

    def test_refs(self):
        self.assertEqual(parse_narration("NEFT-X-GUPTA STORES-INV 104 105-XXXX1").refs, ["104", "105"])

    def test_payer(self):
        self.assertEqual(parse_narration("IMPS/P2A/123456789012/DESAI C/PAYMENT").payer, "DESAI C")

    def test_abbreviation_needs_matching_initial(self):
        self.assertGreater(name_score("SHARMA E", "Sharma Electricals"), 0.85)
        self.assertLess(name_score("SHARMA E", "Sharma Traders"), 0.7)


if __name__ == "__main__":
    unittest.main()
