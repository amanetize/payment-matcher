"""Phase 4 tests: reader v2, resolver, identity memory. Run: python -m unittest discover tests (no network)."""
import unittest

from engine.candidates import Customer
from engine2 import run, strip_trace
from engine2.harness import ModelRouter
from engine2.read.narration import read
from engine2.resolve.memory import MemoryStore
from engine2.resolve.retrieval import Resolver

CUSTOMERS = [Customer("C01", "Sharma Traders"), Customer("C02", "Sharma Electricals"), Customer("C03", "Patel Enterprises"),
             Customer("C04", "Patel Traders"), Customer("C05", "Khan Garments"), Customer("C06", "Singh Auto Parts"),
             Customer("C07", "Sinha Glassworks"), Customer("C08", "Mehta Textiles")]


class Reader(unittest.TestCase):
    def test_upi_id_even_when_cut(self):
        self.assertEqual(read("UPI/123456789012/PAT/pateltrade@").vpa, "pateltrade")
        self.assertEqual(read("UPI/123456789012/PAT/pateltrade").vpa, "pateltrade")
        self.assertEqual(read("UPI/123456789012/PAT/PATELTRADE").vpa, "")  # upper case: not an id

    def test_last4_and_ft_lines(self):
        self.assertEqual(read("NEFT-HDFCN52026113012-GUPTA STORES-DUES-XXXXXX1234").last4, "1234")
        r = read("FT ZL18050724549963 PRAVE")
        self.assertEqual((r.payer, r.source), ("PRAVE", "regex+ft"))

    def test_non_invoice_and_codes(self):
        self.assertTrue(read("DSB CASH PICKP IndiaforensicMET1").narr.non_invoice)
        self.assertTrue(read("Indiaforensic MSTR ACQ DOM14-160").narr.non_invoice)
        self.assertEqual(read("BEAT CSH PKP DEL UDYOG 64").payer, "")
        self.assertEqual(read("TRF FROM SINGH AUTO PARTS LLP SE").payer, "SINGH AUTO PARTS LLP SE")


class _Scripted:
    model = "fake/reader"
    available = True

    def __init__(self, payer):
        self.payer, self.calls = payer, 0

    def chat_json(self, system, user, max_tokens=400):
        self.calls += 1
        return {"payer": self.payer}


class ModelReader(unittest.TestCase):
    def test_model_payer_must_be_in_the_line(self):
        ok = _Scripted("OX")
        r = read("IMPS 830515743088 XFER OX", router=ModelRouter({"T1": ok}), cache={})
        self.assertEqual((r.payer, r.source), ("OX", "T1"))
        made_up = _Scripted("OXFORD TRADERS")
        r = read("IMPS 830515743088 XFER OX", router=ModelRouter({"T1": made_up}), cache={})
        self.assertEqual(r.payer, "")

    def test_cache_reads_same_pattern_without_a_call(self):
        m, cache = _Scripted("OX"), {}
        read("IMPS 830515743088 XFER OX", router=ModelRouter({"T1": m}), cache=cache)
        r = read("IMPS 811111111111 XFER KAY", router=ModelRouter({"T1": m}), cache=cache)
        self.assertEqual((r.payer, r.source, m.calls), ("KAY", "cache", 1))

    def test_no_model_call_when_code_reads_a_payer(self):
        m = _Scripted("X")
        read("NEFT/SBINN12345678901/KHANGA", router=ModelRouter({"T1": m}), cache={})
        self.assertEqual(m.calls, 0)


class ResolverRules(unittest.TestCase):
    def setUp(self):
        self.r = Resolver(CUSTOMERS)

    def res(self, line):
        return self.r.resolve(read(line))

    def test_unique_payer_prefix(self):
        x = self.res("IMPS 123456789012 FROM KHANGA")
        self.assertEqual((x.ranked[0][1].customer_id, x.confident, x.how), ("C05", True, "payer_prefix"))

    def test_shared_prefix_not_confident(self):
        x = self.res("NEFT/SBINN12345678901/SIN")
        self.assertFalse(x.confident)
        self.assertIn(x.ranked[0][1].customer_id, {"C06", "C07"})

    def test_upi_id_breaks_the_tie(self):
        x = self.res("UPI/123456789012/PAT/pateltrade@")
        self.assertEqual((x.ranked[0][1].customer_id, x.confident, x.how), ("C04", True, "upi_prefix"))

    def test_memory_hit_but_never_against_the_line(self):
        mem = MemoryStore(salt="t")
        mem.learn("RAMESH SHARMA", "rameshsharm", "", "C01", "review")
        r = Resolver(CUSTOMERS, mem)
        x = r.resolve(read("UPI/123456789012/RAMESH/rameshsharm@"))
        self.assertEqual((x.ranked[0][1].customer_id, x.confident, x.how), ("C01", True, "memory:vpa"))
        mem.learn("KHANGAR", "", "", "C01", "review")  # wrong memory against a line that points to Khan Garments
        y = r.resolve(read("IMPS 123456789012 FROM KHANGAR"))
        self.assertEqual(y.ranked[0][1].customer_id, "C05")

    def test_memory_keys_are_hashed_and_short_codes_skipped(self):
        mem = MemoryStore(salt="t")
        mem.learn("PAT", "", "", "C03", "auto")
        self.assertEqual(mem.entries, {})
        mem.learn("PATELTR", "pateltrade", "", "C04", "auto")
        self.assertTrue(all("pateltrade" not in k and "PATELTR" not in k for k in mem.entries))
        mem.learn("PATELTR", "", "", "C03", "auto")  # same payer text, another customer: conflict
        self.assertIsNone(mem.lookup("PATELTR", "", ""))


class Matching(unittest.TestCase):
    def test_resolve_v1_is_v1_and_v2_marks_how(self):
        from pathlib import Path
        import csv
        d = Path(__file__).resolve().parent.parent / "eval" / "data" / "v2" / "hard_seed101"
        with open(d / "invoices.csv") as f:
            inv = list(csv.DictReader(f))
        with open(d / "bank.csv") as f:
            bank = list(csv.DictReader(f))
        from engine import match
        self.assertEqual(strip_trace(run(inv, bank, resolve="v1")["results"]), match(inv, bank))
        v2 = run(inv, bank)["results"]
        self.assertTrue(all("payer_read" in r for r in v2))
        self.assertTrue(any(r["payer_read"]["resolved_by"] == "upi_prefix" for r in v2))


if __name__ == "__main__":
    unittest.main()
