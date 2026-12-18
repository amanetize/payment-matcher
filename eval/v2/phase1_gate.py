"""Phase 1 gate: engine2 must give exactly v1's results, offline, on every train and val ledger.

  python -m eval.v2.phase1_gate

Checks per ledger (all tiers, train and val seeds from eval/splits.py; test is never touched):
  1. code parity      engine2 vs engine.match, modes "final" and "b0", no model
  2. model parity     engine2 vs engine.match given the same model answers (deterministic fake model)
  3. replay           record the fake run, replay it with no client: same results, zero live calls
  4. kill switch      MODELS_OFF gives the code-only statuses
  5. run log          the hash chain verifies
Writes eval/results/v2_phase1_gate.json. No network, no key.
"""

from __future__ import annotations

import copy
import json
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from engine import match
from engine2 import ENGINE_VERSION, run, strip_trace
from engine2.fake import FakeModel
from engine2.harness import Cassette, EventLog, ModelRouter
from eval.run_eval import DATA_DIR, RESULTS_DIR, read_csv
from eval.splits import SYNTH, guard

OUT = RESULTS_DIR / "v2_phase1_gate.json"


def ledgers():
    seeds = SYNTH["train"] + SYNTH["val"]
    guard({"train", "val"}, False, "phase1_gate")
    for tier in (1, 2, 3):
        for seed in seeds:
            d = DATA_DIR / f"tier{tier}_seed{seed}"
            if d.exists():
                yield tier, seed, d


def check(d: Path) -> dict:
    inv, bank = read_csv(d / "invoices.csv"), read_csv(d / "bank.csv")
    res = {}
    res["code_final"] = strip_trace(run(inv, bank, resolve="v1")["results"]) == match(inv, bank)
    res["code_b0"] = strip_trace(run(inv, bank, mode="b0", resolve="v1")["results"]) == match(inv, bank, mode="b0")
    v1 = match(copy.deepcopy(inv), copy.deepcopy(bank), llm=FakeModel())
    router = ModelRouter({"T1": FakeModel()}, models_off=False)
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "c.jsonl"
        router.cassette = Cassette(path)
        router.mode = "record"
        v2 = run(inv, bank, router=router, resolve="v1")
        res["model_parity"] = strip_trace(v2["results"]) == v1
        rep = ModelRouter({}, cassette=Cassette(path), mode="replay", models={"T1": "fake/model"}, models_off=False)
        r2 = run(inv, bank, router=rep, resolve="v1")
    res["replay_same"] = strip_trace(r2["results"]) == strip_trace(v2["results"])
    t1 = v2["models"].get("T1", {})
    res["model_calls"] = t1.get("calls", 0)
    res["replay_live_calls"] = r2["models"].get("T1", {}).get("live", 0)
    off = run(inv, bank, router=ModelRouter({"T1": FakeModel()}, models_off=True), resolve="v1")
    res["kill_switch"] = [r["status"] for r in off["results"]] == [r["status"] for r in match(inv, bank)]
    res["log_verified"] = EventLog.verify(v2["log"].rows)[0] and EventLog.verify(off["log"].rows)[0]
    res["schema_flags"] = sum(1 for e in v2["log"].events(kind="model_call") if e.get("schema_ok") is False)
    res["payments"] = len(bank)
    return res


def main() -> None:
    os.environ.pop("MODELS_OFF", None)
    rows = []
    for tier, seed, d in ledgers():
        r = check(d)
        rows.append({"tier": tier, "seed": seed, **r})
        flags = [k for k in ("code_final", "code_b0", "model_parity", "replay_same", "kill_switch", "log_verified")
                 if not r[k]]
        print(f"tier{tier} seed{seed}: {r['payments']} payments, {r['model_calls']} model calls, "
              f"{'PASS' if not flags and r['replay_live_calls'] == 0 else 'FAIL ' + ', '.join(flags)}")
    keys = ("code_final", "code_b0", "model_parity", "replay_same", "kill_switch", "log_verified")
    passed = all(all(r[k] for k in keys) and r["replay_live_calls"] == 0 for r in rows)
    out = {"created": datetime.now(timezone.utc).isoformat(timespec="seconds"), "engine": ENGINE_VERSION,
           "ledgers": len(rows), "payments": sum(r["payments"] for r in rows),
           "model_calls_compared": sum(r["model_calls"] for r in rows),
           "schema_flags_recorded": sum(r["schema_flags"] for r in rows),
           "passed": passed, "rows": rows}
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(json.dumps(out, indent=1))
    print(f"\n{'GATE PASSED' if passed else 'GATE FAILED'}: {out['ledgers']} ledgers, {out['payments']} payments, "
          f"{out['model_calls_compared']} model answers compared. Wrote {OUT.relative_to(Path.cwd()) if OUT.is_relative_to(Path.cwd()) else OUT}")


if __name__ == "__main__":
    main()
