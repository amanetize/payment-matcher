"""engine2 Phase 1 tests. Run: python -m unittest discover tests  (no network, no key)."""
import copy
import csv
import tempfile
import unittest
from pathlib import Path

from engine import match
from engine2 import run, strip_trace
from engine2.fake import FakeModel
from engine2.harness import (Budget, Cassette, Contract, EventLog, Limits, ModelRouter, ToolDenied, v1_tools,
                             validate)
from engine.pipeline import load_invoices

DATA = Path(__file__).resolve().parent.parent / "eval" / "data"


def load(name: str):
    d = DATA / name
    with open(d / "invoices.csv") as f:
        inv = list(csv.DictReader(f))
    with open(d / "bank.csv") as f:
        bank = list(csv.DictReader(f))
    return inv, bank


class CodeParity(unittest.TestCase):
    def test_same_results_as_v1_code_only(self):
        for name in ("tier1_seed1", "tier2_seed2", "tier3_seed3"):
            inv, bank = load(name)
            for mode in ("final", "b0"):
                with self.subTest(ledger=name, mode=mode):
                    self.assertEqual(strip_trace(run(inv, bank, mode=mode, resolve="v1")["results"]), match(inv, bank, mode=mode))


class ModelParity(unittest.TestCase):
    def test_same_results_as_v1_with_same_model_answers(self):
        inv, bank = load("tier3_seed1")
        v1 = match(copy.deepcopy(inv), copy.deepcopy(bank), llm=FakeModel())
        router = ModelRouter({"T1": FakeModel()})
        v2 = run(inv, bank, router=router, resolve="v1")
        self.assertEqual(strip_trace(v2["results"]), v1)
        self.assertGreater(v2["models"]["T1"]["calls"], 0)

    def test_schema_problems_recorded_not_enforced_in_phase1(self):
        inv, bank = load("tier3_seed1")
        out = run(inv, bank, router=ModelRouter({"T1": FakeModel()}), resolve="v1")
        calls = out["log"].events(kind="model_call")
        self.assertTrue(any(c.get("schema_ok") is False for c in calls))
        self.assertTrue(all(c["ok"] for c in calls))


class Replay(unittest.TestCase):
    def test_replay_gives_same_results_offline(self):
        inv, bank = load("tier3_seed2")
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "c.jsonl"
            rec = run(inv, bank, router=ModelRouter({"T1": FakeModel()}, cassette=Cassette(path), mode="record"), resolve="v1")
            rep_router = ModelRouter({}, cassette=Cassette(path), mode="replay", models={"T1": "fake/model"})
            rep = run(inv, bank, router=rep_router, resolve="v1")
        self.assertEqual(strip_trace(rep["results"]), strip_trace(rec["results"]))
        self.assertEqual(rep["models"]["T1"]["live"], 0)
        self.assertEqual(rep["models"]["T1"]["replayed"], rec["models"]["T1"]["calls"])

    def test_replay_miss_fails_closed_to_code_result(self):
        inv, bank = load("tier3_seed2")
        code = {r["payment_id"]: r for r in run(inv, bank, resolve="v1")["results"]}
        out = run(inv, bank, router=ModelRouter({}, mode="replay"), resolve="v1")
        for r in out["results"]:
            self.assertEqual(r["status"], code[r["payment_id"]]["status"])
            self.assertEqual(r["allocations"], code[r["payment_id"]]["allocations"])
            if r.get("llm"):
                self.assertFalse(r["llm"]["ok"])


    def test_auto_mode_replays_without_a_key_and_uses_no_budget(self):
        inv, bank = load("tier3_seed2")
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "c.jsonl"
            rec = run(inv, bank, router=ModelRouter({"T1": FakeModel()}, cassette=Cassette(path), mode="record"), resolve="v1")
            router = ModelRouter({}, cassette=Cassette(path), mode="auto", models={"T1": "fake/model"},
                                 budget=Budget({"T1": Limits(max_calls=1)}))
            out = run(inv, bank, router=router, resolve="v1")
        self.assertEqual(strip_trace(out["results"]), strip_trace(rec["results"]))
        self.assertEqual(out["models"]["T1"]["live"], 0)
        self.assertEqual(router.budget.calls.get("T1", 0), 0)


class BudgetAndKillSwitch(unittest.TestCase):
    def test_call_cap(self):
        inv, bank = load("tier3_seed1")
        out = run(inv, bank, router=ModelRouter({"T1": FakeModel()}, budget=Budget({"run": Limits(max_calls=2)})), resolve="v1")
        self.assertEqual(out["models"]["T1"]["calls"], 2)
        capped = [r for r in out["results"] if (r.get("llm") or {}).get("error") == "LLM call cap reached"]
        self.assertTrue(capped)
        self.assertTrue(all(r["status"] != "auto" or r["stage"] != 4 for r in capped))

    def test_kill_switch_means_code_only(self):
        inv, bank = load("tier3_seed1")
        code = run(inv, bank, resolve="v1")["results"]
        out = run(inv, bank, router=ModelRouter({"T1": FakeModel()}, models_off=True), resolve="v1")
        self.assertEqual([r["status"] for r in out["results"]], [r["status"] for r in code])
        self.assertFalse(any(c["ok"] for c in out["log"].events(kind="model_call")))


class EventLogChain(unittest.TestCase):
    def test_chain_verifies_and_detects_tampering(self):
        inv, bank = load("tier1_seed1")
        log = run(inv, bank, resolve="v1")["log"]
        ok, n = EventLog.verify(log.rows)
        self.assertTrue(ok)
        self.assertEqual(n, len(log.rows))
        rows = copy.deepcopy(log.rows)
        rows[5]["rec"]["status"] = "auto"
        self.assertFalse(EventLog.verify(rows)[0])

    def test_file_sink_matches_memory(self):
        inv, bank = load("tier1_seed1")
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "run.jsonl"
            log = run(inv, bank, log=EventLog(path), resolve="v1")["log"]
            self.assertEqual(EventLog.verify_file(path), (True, len(log.rows)))

    def test_every_payment_has_a_trace(self):
        inv, bank = load("tier2_seed1")
        for r in run(inv, bank, resolve="v1")["results"]:
            self.assertIn("trace", r)
            self.assertEqual(r["trace"]["applied"], r["status"] == "auto")


class ContractsAndTools(unittest.TestCase):
    def test_validator(self):
        schema = {"type": "object", "required": ["a"], "properties": {"a": {"enum": ["x", "y"]},
                                                                      "b": {"type": "array", "items": {"type": "integer"}}}}
        self.assertEqual(validate({"a": "x", "b": [1, 2]}, schema), [])
        self.assertTrue(validate({"b": [1, "2"]}, schema))
        self.assertTrue(validate({"a": "z"}, schema))
        self.assertTrue(validate({"a": "x", "b": [True]}, schema))

    def test_enforced_contract_fails_closed(self):
        router = ModelRouter({"T1": FakeModel()})
        strict = Contract("strict", "t", {"type": "object", "required": ["never_there"]}, enforce=True)
        with self.assertRaises(Exception):
            router.call("T1", strict, "s", "u")
        self.assertEqual(router.summary()["T1"]["failures"], 1)

    def test_tool_allowlist(self):
        inv, _ = load("tier1_seed1")
        invoices, customers = load_invoices(inv)
        reg = v1_tools(invoices, customers, tiers={"T2"})
        got = reg.call("search_customers", "T2", text=customers[0].name, k=1)
        self.assertEqual(got["result"][0]["customer_id"], customers[0].customer_id)
        self.assertTrue(got["id"].startswith("search_customers#"))
        with self.assertRaises(ToolDenied):
            reg.call("search_customers", "T1", text="x")


if __name__ == "__main__":
    unittest.main()
