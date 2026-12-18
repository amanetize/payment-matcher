"""Markdown report from saved eval output. Shows the range over seeds, not just the mean."""

from __future__ import annotations

import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROWS = [
    ("Auto-tier precision (headline)", "auto_precision"),
    ("Wrong-confident rate", "wrong_confident_rate"),
    ("Auto coverage", "auto_coverage"),
    ("Payment exact match", "payment_exact_match"),
    ("Allocation F1", "allocation_f1"),
    ("Trap handling (sent to review)", "trap_handling"),
    ("Review recall, top 3", "review_recall_top3"),
    ("Non-invoice credits left unmatched", "non_invoice_unmatched"),
    ("Projected LLM call rate", "llm_call_rate_projected"),
]


def _cell(vals: list) -> str:
    vals = [v for v in vals if v is not None]
    if not vals:
        return "n/a"
    mean = sum(vals) / len(vals)
    lo, hi = min(vals), max(vals)
    if hi - lo < 0.0005:
        return f"{mean * 100:.1f}%"
    return f"{mean * 100:.1f}% ({lo * 100:.1f} to {hi * 100:.1f})"


def render(out: dict) -> str:
    runs = out["runs"]
    systems = list(dict.fromkeys(r["system"] for r in runs))
    lines = ["# Payment Matcher evaluation", ""]
    meta = out.get("meta", {})
    lines += [f"Run: {meta.get('created', '')}. Code version: {meta.get('git') or 'not under git'}.",
              "Cells show the mean over seeds, with the min to max range in brackets.",
              "Synthetic data designed by the author. Small N. Real bank data will behave differently.", ""]
    for split in ("test", "val", "train"):
        split_runs = [r for r in runs if r["split"] == split]
        if not split_runs:
            continue
        seeds = sorted({r["seed"] for r in split_runs})
        title = {"test": "Test seeds (final run)", "val": "Val seeds (checked, not tuned case by case)",
                 "train": "Train seeds (used for tuning, do not report)"}[split]
        lines += [f"## {title}: {', '.join(map(str, seeds))}", ""]
        for tier in (1, 2, 3):
            tr = [r for r in split_runs if r["tier"] == tier]
            if not tr:
                continue
            n = sum(r["metrics"]["payments"] for r in tr if r["system"] == systems[0])
            lines += [f"### Tier {tier} ({n} payments)", "", "| Metric | " + " | ".join(systems) + " |",
                      "|---|" + "---|" * len(systems)]
            for label, key in ROWS:
                cells = [_cell([r["metrics"][key] for r in tr if r["system"] == s]) for s in systems]
                lines.append(f"| {label} | " + " | ".join(cells) + " |")
            lines.append("")
    fails = out.get("failures", [])
    if fails:
        lines += ["## Error analysis", ""]
        for split in ("train", "val", "test"):
            for system in systems:
                fs = [f for f in fails if f["split"] == split and f["system"] == system]
                if not fs:
                    continue
                lines += [f"### {system}, {split} seeds: top failure categories", ""]
                by_cat = defaultdict(list)
                for f in fs:
                    by_cat[f["category"]].append(f)
                for cat, items in sorted(by_cat.items(), key=lambda kv: -len(kv[1]))[:6]:
                    lines.append(f"- **{cat}**: {len(items)}")
                    for ex in (items[:2] if split != "val" else []):  # val: counts only, no cases to tune on
                        lines.append(f"  - tier {ex['tier']} seed {ex['seed']} {ex['payment_id']}: "
                                     f"`{ex['narration']}` {ex['amount'] / 100:,.2f}. Truth: {_al(ex['truth'])}"
                                     f" ({ex['truth_note'] or 'no note'}). Predicted: {_al(ex['predicted'])}.")
                lines.append("")
    return "\n".join(lines)


def _al(pairs) -> str:
    if not pairs:
        return "none"
    return ", ".join(f"{i} {a / 100:,.2f}" for i, a in pairs)


if __name__ == "__main__":
    base = Path(__file__).parent / "results"
    m = json.load(open(base / "metrics.json"))
    f = json.load(open(base / "failures.json"))
    print(render({"meta": m["meta"], "runs": m["runs"], "failures": f}))
