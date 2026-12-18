"""Phase 2 gate check: does generator v2's hard profile look like the real train families?

  python -m eval.v2.gen_check

Compares, on hard train ledgers (seeds 101 to 120), the statistics generator v2 was set from:
transfer-line narration length (NEFT, RTGS, IMPS rows, the channels the real family has), payer
length on NEFT and RTGS lines (per row), and reference (UTR) length. Tolerances are fixed
here, before looking at the result. Writes eval/results/v2_gen_check.json.
"""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone

from eval.gen2 import DATA_DIR, STATS
from eval.real.stats import quantiles
from eval.run_eval import RESULTS_DIR, read_csv
from eval.splits import SYNTH_V2

TOL = {"narration_p50": 3, "narration_p90": 4, "payer_p50": 1, "payer_p90": 2, "utr_p50": 0}


def main() -> None:
    real = json.load(open(STATS))["per_family"]
    r = real[sorted(real)[0]]
    narr, payers, utrs = [], [], []
    for s in SYNTH_V2["train"]:
        d = DATA_DIR / f"hard_seed{s}"
        truth = json.load(open(d / "truth.json"))["payments"]
        for row in read_csv(d / "bank.csv"):
            t = truth[row["payment_id"]]
            ch = t.get("channel")
            if ch in ("NEFT", "RTGS", "IMPS"):
                narr.append(len(row["narration"]))
            if ch in ("NEFT", "RTGS"):
                payers.append(t["payer_shown"])
                utrs += [len(x) for x in re.findall(r"\b[A-Z]{4}[A-Z0-9]{6,}\b", row["narration"])]
    gen = {"narration": quantiles(narr), "payer": quantiles([len(p) for p in payers]), "utr": quantiles(utrs)}
    ref = {"narration": r["wire_narration_length"], "payer": r["wire_payer_length"], "utr": r["utr_length"]}
    checks = {
        "narration_p50": (gen["narration"]["p50"], ref["narration"]["p50"]),
        "narration_p90": (gen["narration"]["p90"], ref["narration"]["p90"]),
        "payer_p50": (gen["payer"]["p50"], ref["payer"]["p50"]),
        "payer_p90": (gen["payer"]["p90"], ref["payer"]["p90"]),
        "utr_p50": (gen["utr"]["p50"], ref["utr"]["p50"]),
    }
    rows = {k: {"generated": g, "real": rr, "tolerance": TOL[k], "ok": abs(g - rr) <= TOL[k]} for k, (g, rr) in checks.items()}
    passed = all(v["ok"] for v in rows.values())
    out = {"created": datetime.now(timezone.utc).isoformat(timespec="seconds"), "profile": "hard",
           "ledgers": len(SYNTH_V2["train"]), "checks": rows, "generated": gen, "real": ref, "passed": passed}
    RESULTS_DIR.mkdir(exist_ok=True)
    (RESULTS_DIR / "v2_gen_check.json").write_text(json.dumps(out, indent=1))
    for k, v in rows.items():
        print(f"{k}: generated {v['generated']}, real {v['real']}, tolerance {v['tolerance']}: {'ok' if v['ok'] else 'OFF'}")
    print("PASSED" if passed else "FAILED")


if __name__ == "__main__":
    main()
