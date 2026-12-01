"""Summarise held-out LLM runs into eval/results/llm_report.md.

  python -m eval.llm_report
"""

from __future__ import annotations

import argparse
import json
import statistics

from eval.run_eval import RESULTS_DIR

KEYS = [("auto_precision", "Auto precision"), ("wrong_confident_rate", "Wrong auto rate"),
        ("auto_coverage", "Auto coverage"), ("review_recall_top3", "Review recall, top 3"),
        ("payment_exact_match", "Exact match"), ("allocation_f1", "Allocation F1"),
        ("status_accuracy", "Status accuracy")]


def mean(rows, k):
    v = [r[k] for r in rows if isinstance(r.get(k), (int, float))]
    return statistics.mean(v) if v else None


def fmt(x):
    return "n/a" if x is None else f"{x:.3f}"


def table(cols: dict[str, list[dict]]) -> list[str]:
    names = list(cols)
    out = ["| Metric | " + " | ".join(names) + " |", "|---" * (len(names) + 1) + "|"]
    for k, label in KEYS:
        out.append(f"| {label} | " + " | ".join(fmt(mean(cols[n], k)) for n in names) + " |")
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--final-glob", default="llm_groq_gptoss20b_final_tier3_seed*.json")
    ap.add_argument("--b1-glob", default="llm_groq_gptoss120b_b1_tier3_seed*.json")
    ap.add_argument("--ref-glob", default="llm_groq_gptoss120b_final_tier3_seed*.json",
                    help="a larger model on a subset of seeds, shown as a reference")
    a = ap.parse_args()

    finals, rules, seeds, usage, model = [], [], [], [], None
    for p in sorted(RESULTS_DIR.glob(a.final_glob)):
        d = json.load(open(p))
        model = model or f"{d['meta'].get('provider')} / {d['meta'].get('model')}"
        for r in d["final_llm"]:
            finals.append(r["metrics"]); rules.append(r["rules_only_metrics"]); seeds.append(r["seed"])
            usage.append(r["metrics"])
    b1, b1_final, b1_b0 = [], [], []
    for p in sorted(RESULTS_DIR.glob(a.b1_glob)):
        d = json.load(open(p))
        for r in d["b1"]:
            b1.append(r["metrics"]); b1_final.append(r["same_sample_final"]); b1_b0.append(r["same_sample_b0"])

    L = ["# Held-out LLM evaluation (tier 3)", "",
         f"Model: {model}. Seeds {sorted(set(seeds))} (held out, never tuned on). One run per seed, temperature 0.",
         "Each column is the mean of per-seed metrics.", "",
         "## Final pipeline with and without stage 4", ""]
    L += table({"Rules only (stages 0 to 3)": rules, "Final + LLM (stage 4)": finals})
    calls = sum(u["llm_calls"] for u in usage)
    fails = sum(u["llm_failures"] for u in usage)
    toks = sum(u.get("prompt_tokens", 0) + u.get("completion_tokens", 0) for u in usage)
    lat = [u["latency_p50_p95"] for u in usage if u.get("latency_p50_p95") and u["latency_p50_p95"][0] is not None]
    L += ["", f"LLM calls: {calls} ({fails} failed), {mean(usage, 'llm_call_rate'):.1%} of payments, "
              f"{toks:,} tokens, cost $0 (free tier). Latency p50 {statistics.mean(l[0] for l in lat):.2f}s, "
              f"p95 {statistics.mean(l[1] for l in lat):.2f}s (mean over seeds)."]
    L += ["", "Status accuracy drops because of how the truth labels are set, not because of more mistakes. "
              "Payments whose payer name differs from the customer are labelled \"expected: review\", since "
              "rules cannot resolve them. Stage 4 resolves most of these correctly and sends them to auto, which "
              "counts as a status miss even when the match is right. Auto precision, exact match and allocation "
              "F1 all go up. Review recall drops slightly for a related reason: the payments stage 4 moves to auto "
              "were among the easier review cases, so the ones left in review are harder."]
    if a.ref_glob and a.ref_glob != a.final_glob:
        ref, ref_rules, ref_seeds, ref_model = [], [], [], None
        for p in sorted(RESULTS_DIR.glob(a.ref_glob)):
            d = json.load(open(p))
            ref_model = f"{d['meta'].get('provider')} / {d['meta'].get('model')}"
            for r in d["final_llm"]:
                ref.append(r["metrics"]); ref_seeds.append(r["seed"])
        if ref:
            same = [m for m, sd in zip(finals, seeds) if sd in ref_seeds]
            same_rules = [m for m, sd in zip(rules, seeds) if sd in ref_seeds]
            L += ["", f"## Reference: {ref_model} on seed(s) {sorted(ref_seeds)}", "",
                  "The larger model ran out of free daily tokens after these seeds. Same seeds, side by side:", ""]
            L += table({"Rules only": same_rules, f"Final + {model.split('/')[-1]}": same,
                        f"Final + {ref_model.split('/')[-1]}": ref})
    if b1:
        n = sum(m["payments"] for m in b1)
        L += ["", "## B1: one LLM prompt per payment, no code guardrail", "",
              f"Scored on the same random sample of {n} payments ({n // max(1, len(b1))} per seed) for all three "
              "systems. The sample is small because of the free-tier token cap, so treat these as indicative.", ""]
        L += table({"B0 rules (stages 0 and 1)": b1_b0, "Final, rules only": b1_final, "B1 LLM only": b1})
        L += ["", f"B1 sums that don't match the payment: {mean(b1, 'sum_mismatch_rate'):.1%}. "
                  f"B1 invoice ids not in the open list: {mean(b1, 'unknown_invoice_rate'):.1%}. "
                  f"B1 call errors: {mean(b1, 'error_rate'):.1%}."]
    else:
        L += ["", "## B1 (single-prompt LLM baseline): not run", "",
              "Each B1 prompt carries the whole open-invoice list (about 310 invoices, roughly 8K to 10K tokens on "
              "tier 3). Groq's free tier rejects any request above 8K tokens a minute (HTTP 413), so B1 cannot run "
              "there without changing the baseline. That size is itself a finding: one prompt per payment does not "
              "scale with the invoice book, while stage 4 sends only code-made candidates (about 550 tokens a call)."]
    (RESULTS_DIR / "llm_report.md").write_text("\n".join(L) + "\n")
    print("\n".join(L))


if __name__ == "__main__":
    main()
