"""Stress curves: turn one generator knob over 5 levels and watch auto precision and coverage.

  python -m eval.v2.stress                      (hard profile, val seeds 201 to 205, all knobs)
  python -m eval.v2.stress --system v1-code --knob field_width

Ledgers are generated in memory from val seeds with the knob overridden; nothing is written to
eval/data. Writes eval/results/v2_stress.json. No model calls.
"""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone

from eval.gen2 import generate
from eval.run_eval import RESULTS_DIR
from eval.splits import SYNTH_V2
from eval.v2.bootstrap import interval, ledger_counts
from eval.v2.systems import SYSTEMS

# knob -> list of (label, overrides). The middle level is the hard profile as generated.
KNOBS = {
    "field_width": [(str(w), {"field_width": w}) for w in (48, 40, 32, 26, 20)],
    "no_ref_share": [(f"{x:.0%}", {"mix": {"ref_1to1": 0.40 * (1 - x), "noref_1to1": 0.40 * x}})
                     for x in (0.0, 0.25, 0.5, 0.75, 1.0)],
    "lump_share": [(f"{x:.0%}", {"mix": {"lump": x}}) for x in (0.05, 0.10, 0.20, 0.30, 0.40)],
    "trap_share": [(f"{x:.0%}", {"mix": {"trap": x}}) for x in (0.0, 0.03, 0.06, 0.12, 0.20)],
}


def curve(system: str, knob: str, seeds: list[int], profile: str = "hard") -> list[dict]:
    pts = []
    for label, ov in KNOBS[knob]:
        rows = []
        for s in seeds:
            ds = generate(profile, s, overrides=ov)
            rows.append(ledger_counts(SYSTEMS[system](ds["invoices"], ds["bank"]), ds["truth"]))
        pts.append({"level": label, "payments": sum(r["payments"] for r in rows),
                    "auto_precision": interval(rows, "auto_precision", b=500),
                    "auto_coverage": interval(rows, "auto_coverage", b=500),
                    "wrong_confident_rate": interval(rows, "wrong_confident_rate", b=500)})
    return pts


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--system", default="v1-code", choices=list(SYSTEMS))
    ap.add_argument("--knob", choices=list(KNOBS))
    ap.add_argument("--ledgers", type=int, default=5)
    a = ap.parse_args()
    seeds = SYNTH_V2["val"][: a.ledgers]
    out = {"created": datetime.now(timezone.utc).isoformat(timespec="seconds"), "system": a.system,
           "profile": "hard", "seeds": seeds, "curves": {}}
    for knob in ([a.knob] if a.knob else list(KNOBS)):
        out["curves"][knob] = curve(a.system, knob, seeds)
        print(knob + ": " + "; ".join(f"{p['level']} prec {100 * (p['auto_precision']['value'] or 0):.1f}% "
                                       f"cov {100 * p['auto_coverage']['value']:.1f}%" for p in out["curves"][knob]))
    RESULTS_DIR.mkdir(exist_ok=True)
    (RESULTS_DIR / "v2_stress.json").write_text(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
