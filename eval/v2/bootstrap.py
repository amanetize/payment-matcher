"""Ledger-level counts, pooled metrics and bootstrap intervals.

Payments inside one ledger are related (same customers, same open invoices), so intervals resample
whole ledgers, not payments. A metric is pooled over the resampled ledgers: sum of numerators over
sum of denominators.
"""

from __future__ import annotations

import random

from eval.run_eval import evaluate

# metric -> (numerator count, denominator count)
METRICS = {
    "auto_precision": ("auto_correct", "auto"),
    "wrong_confident_rate": ("wrong_auto", "payments"),
    "auto_coverage": ("auto", "payments"),
    "payment_exact_match": ("exact", "payments"),
    "trap_handling": ("traps_review", "traps"),
    "review_recall_top3": ("rev_hit3", "review"),
}


def ledger_counts(results: list[dict], truth: dict) -> dict:
    m, _ = evaluate(results, truth)
    c, n = m["counts"], m["payments"]
    return {
        "payments": n, "auto": c["auto"], "auto_correct": c["auto_correct"], "wrong_auto": c["auto"] - c["auto_correct"],
        "review": c["review"], "unmatched": c["unmatched"], "traps": c["traps"],
        "exact": round(m["payment_exact_match"] * n),
        "traps_review": round((m["trap_handling"] or 0) * c["traps"]),
        "rev_hit3": round((m["review_recall_top3"] or 0) * c["review"]),
    }


def pooled(rows: list[dict], metric: str) -> float | None:
    num, den = METRICS[metric]
    d = sum(r[den] for r in rows)
    return sum(r[num] for r in rows) / d if d else None


def interval(rows: list[dict], metric: str, b: int = 2000, seed: int = 0, level: float = 0.95) -> dict:
    """Point estimate and percentile bootstrap interval over ledgers."""
    point = pooled(rows, metric)
    if not rows or point is None:
        return {"value": point, "lo": None, "hi": None, "ledgers": len(rows)}
    rng = random.Random(seed)
    stats = []
    for _ in range(b):
        v = pooled([rows[rng.randrange(len(rows))] for _ in rows], metric)
        if v is not None:
            stats.append(v)
    stats.sort()
    a = (1 - level) / 2
    return {"value": point, "lo": stats[int(a * len(stats))], "hi": stats[min(len(stats) - 1, int((1 - a) * len(stats)))],
            "ledgers": len(rows), "num": sum(r[METRICS[metric][0]] for r in rows),
            "den": sum(r[METRICS[metric][1]] for r in rows)}


def paired_difference(rows_a: list[dict], rows_b: list[dict], metric: str, b: int = 2000, seed: int = 0) -> dict:
    """b minus a on the same ledgers, resampling ledgers together (for ablations)."""
    assert len(rows_a) == len(rows_b)
    point_a, point_b = pooled(rows_a, metric), pooled(rows_b, metric)
    if point_a is None or point_b is None:
        return {"diff": None, "lo": None, "hi": None}
    rng = random.Random(seed)
    diffs = []
    for _ in range(b):
        idx = [rng.randrange(len(rows_a)) for _ in rows_a]
        va, vb = pooled([rows_a[i] for i in idx], metric), pooled([rows_b[i] for i in idx], metric)
        if va is not None and vb is not None:
            diffs.append(vb - va)
    diffs.sort()
    return {"diff": point_b - point_a, "lo": diffs[int(0.025 * len(diffs))], "hi": diffs[int(0.975 * len(diffs)) - 1]}
