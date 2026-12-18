"""LLM evaluation: Final with stage 4, and the B1 single-prompt baseline.

Needs OPENROUTER_API_KEY, or LLM_PROVIDER=groq with GROQ_API_KEY. Free models are rate limited, so this runs a bounded sample.

  python -m eval.run_llm_eval --dry-run                    # count calls, no network
  python -m eval.run_llm_eval --tier 3 --runs 3 --b1-sample 40   # val seeds by default
  Test seeds need --final-test (see eval/splits.py).

Writes eval/results/llm_<tag>.json with per-run metrics, usage and raw outputs.
B1 and the comparison rows for Final and B0 are scored on the same sampled payments.
"""

from __future__ import annotations

import argparse
import json
import random
import statistics
from datetime import datetime, timezone
from pathlib import Path

from engine import match
from engine.llm import Client
from eval.baselines.b1 import run_b1
from eval.run_eval import DATA_DIR, RESULTS_DIR, evaluate, read_csv
from eval.splits import SYNTH, guard, split_of_seed


def load(tier: int, seed: int):
    d = DATA_DIR / f"tier{tier}_seed{seed}"
    return read_csv(d / "invoices.csv"), read_csv(d / "bank.csv"), json.load(open(d / "truth.json"))["payments"]


def subset(results: list[dict], ids: set[str]) -> list[dict]:
    return [r for r in results if r["payment_id"] in ids]


def pct(vals):
    vals = sorted(vals)
    if not vals:
        return None, None
    p = lambda q: vals[min(len(vals) - 1, int(q * len(vals)))]
    return round(p(0.5), 2), round(p(0.95), 2)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tier", type=int, default=3)
    ap.add_argument("--seeds", type=int, nargs="+", default=SYNTH["val"])
    ap.add_argument("--final-test", action="store_true", help="unlock the test split (final run only)")
    ap.add_argument("--runs", type=int, default=1, help="repeats of the LLM stages per seed")
    ap.add_argument("--b1-sample", type=int, default=40, help="payments per seed for B1 (0 to skip)")
    ap.add_argument("--b1-runs", type=int, default=1)
    ap.add_argument("--model", default=None)
    ap.add_argument("--tag", default=None)
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    guard({split_of_seed(s) for s in a.seeds}, a.final_test, f"run_llm_eval seeds {a.seeds}")

    planned = 0
    for seed in a.seeds:
        inv, bank, truth = load(a.tier, seed)
        base = match(inv, bank, "final")
        planned += a.runs * sum(1 for r in base if r["needs_llm"]) + a.b1_runs * min(a.b1_sample, len(bank))
    print(f"Planned LLM calls: about {planned} (tier {a.tier}, seeds {a.seeds}, runs {a.runs}, "
          f"B1 sample {a.b1_sample} x {a.b1_runs})")
    if a.dry_run:
        return

    out = {"meta": {"created": datetime.now(timezone.utc).isoformat(timespec="seconds"), "tier": a.tier,
                    "seeds": a.seeds, "provider": Client().provider, "model": Client(model=a.model).model, "runs": a.runs, "b1_sample": a.b1_sample, "b1_runs": a.b1_runs},
           "final_llm": [], "b1": []}
    for seed in a.seeds:
        inv, bank, truth = load(a.tier, seed)
        rules = match(inv, bank, "final")
        b0 = match(inv, bank, "b0")
        for run in range(a.runs):
            client = Client(model=a.model)
            res = match(inv, bank, "final", llm=client)
            m, fails = evaluate(res, truth)
            u = client.usage
            m.update(llm_calls=u.calls, llm_failures=u.failures, latency_p50_p95=pct(u.latencies),
                     cost_usd=round(u.cost_usd, 4), prompt_tokens=u.prompt_tokens,
                     completion_tokens=u.completion_tokens, models=u.models,
                     llm_call_rate=u.calls / len(bank))
            out["final_llm"].append({"seed": seed, "run": run, "metrics": m,
                                     "rules_only_metrics": evaluate(rules, truth)[0],
                                     "llm_outputs": [{k: r.get(k) for k in ("payment_id", "status", "reason", "llm", "narration",
                                                                       "amount", "payer", "allocations", "suggestions")}
                                                     for r in res if r.get("llm")]})
            print(f"seed {seed} run {run}: Final+LLM auto precision {m['auto_precision']}, "
                  f"coverage {m['auto_coverage']:.3f}, calls {u.calls}, failures {u.failures}")
        if a.b1_sample:
            rng = random.Random(1000 + seed)
            ids = set(rng.sample([b["payment_id"] for b in bank], min(a.b1_sample, len(bank))))
            sub_truth = {k: v for k, v in truth.items() if k in ids}
            for run in range(a.b1_runs):
                client = Client(model=a.model)
                res = run_b1(inv, bank, ids, client)
                m, _ = evaluate(res, sub_truth)
                u = client.usage
                m.update(llm_calls=u.calls, llm_failures=u.failures, latency_p50_p95=pct(u.latencies),
                         cost_usd=round(u.cost_usd, 4), models=u.models,
                         sum_mismatch_rate=sum(1 for r in res if r.get("allocations") or r.get("suggestions")
                                               if not r.get("sum_matches", True)) / len(res),
                         unknown_invoice_rate=sum(1 for r in res if r.get("unknown_invoice")) / len(res),
                         error_rate=sum(1 for r in res if r.get("error")) / len(res))
                out["b1"].append({"seed": seed, "run": run, "metrics": m, "sample_ids": sorted(ids),
                                  "same_sample_final": evaluate(subset(rules, ids), sub_truth)[0],
                                  "same_sample_b0": evaluate(subset(b0, ids), sub_truth)[0],
                                  "outputs": res})
                print(f"seed {seed} B1 run {run}: auto precision {m['auto_precision']}, "
                      f"coverage {m['auto_coverage']:.3f}, sum mismatches {m['sum_mismatch_rate']:.2f}")

    tag = a.tag or f"tier{a.tier}_" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M")
    RESULTS_DIR.mkdir(exist_ok=True)
    path = RESULTS_DIR / f"llm_{tag}.json"
    json.dump(out, open(path, "w"), indent=1, default=str)
    print(f"saved {path}")


if __name__ == "__main__":
    main()
