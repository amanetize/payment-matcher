"""Copy Phase 2 results into the app: demo samples and the eval page summary.

  python -m eval.v2.publish

- public/samples/tier1, tier2, tier3: generator v2 val ledger 201 of the easy, medium and hard profiles
  (canonical files, so the current app can read them) with answers.json as the answer key.
- app/eval/v2-summary.json: v1 on v2 val ledgers with ledger-level intervals, the generator check,
  stress curves and the targets, for app/eval/page.tsx.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path

from eval.gen2 import DATA_DIR
from eval.run_eval import RESULTS_DIR
from eval.v2.bootstrap import METRICS

ROOT = Path(__file__).resolve().parents[2]
SAMPLE_SEED = 201
SAMPLES = {"tier1": "easy", "tier2": "medium", "tier3": "hard"}


def samples() -> None:
    for tier_dir, prof in SAMPLES.items():
        src, dst = DATA_DIR / f"{prof}_seed{SAMPLE_SEED}", ROOT / "public" / "samples" / tier_dir
        dst.mkdir(parents=True, exist_ok=True)
        for f in ("invoices.csv", "bank.csv"):
            shutil.copyfile(src / f, dst / f)
        truth = json.load(open(src / "truth.json"))["payments"]
        answers = {"source": f"generator v2, {prof} profile, ledger {SAMPLE_SEED} (validation)",
                   "payments": {pid: {"scenario": t["scenario"], "expected_status": t["expected_status"],
                                      "allocations": [{"invoice_id": i, "amount": a} for i, a in t["allocations"]],
                                      "note": t["note"]} for pid, t in truth.items()}}
        (dst / "answers.json").write_text(json.dumps(answers))
        print(f"{tier_dir}: {prof} ledger {SAMPLE_SEED}")


def summary() -> None:
    val = json.load(open(RESULTS_DIR / "v2_val.json"))
    gen = json.load(open(RESULTS_DIR / "v2_gen_check.json"))
    stress = json.load(open(RESULTS_DIR / "v2_stress.json"))
    crit = json.load(open(Path(__file__).parent / "criteria.json"))
    out = {"run": val["created"], "split": "val", "profiles": {}, "gen_check": gen["checks"], "stress": {},
           "criteria": {"status": crit["status"], "sha256": crit["sha256"], "targets": crit["targets"]}}
    for prof, p in val["profiles"].items():
        out["profiles"][prof] = {"ledgers": p["ledgers"], "payments": p["payments"],
                                 "systems": {s: {m: {k: v[k] for k in ("value", "lo", "hi", "num", "den") if k in v}
                                                 for m, v in p["systems"][s].items()} for s in ("v1-rules", "v1-code", "v2-read", "v2-scored")
                                             if s in p["systems"]}}
    for knob, pts in stress["curves"].items():
        out["stress"][knob] = [{"level": x["level"], "precision": x["auto_precision"]["value"],
                                "coverage": x["auto_coverage"]["value"]} for x in pts]
    ing_path = RESULTS_DIR / "v2_ingest_val.json"
    if ing_path.exists():
        ing = json.load(open(ing_path))
        s = ing["synthetic"]
        out["ingest"] = {k: s[k] for k in ("statement_files", "mapped_no_person", "roles_right", "rows_right",
                                           "xlsx_rows_right", "matching_same", "broken_tried", "wrong_mappings_accepted")}
        out["ingest"]["layouts"] = len(s["per_layout"])
        if ing.get("real"):
            r = ing["real"]
            out["ingest"]["real"] = {"family": r["family"], "split": r["split"], "status": r["status"],
                                     "roles_right": r["roles_right"], "rows": r["checks"].get("rows"),
                                     "running_balance": r["checks"].get("running_balance")}
    rd_path = RESULTS_DIR / "v2_read_val.json"
    if rd_path.exists():
        rd = json.load(open(rd_path))
        sh, real = rd["synthetic_hard"], rd.get("real", {}).get("total", {})
        out["reading"] = {"hard_payments": sh["payments"],
                          **{f"{k}_{v}": sh[f"{v}_{k}"] / sh["payments"] for k in ("top1", "confident", "confident_wrong") for v in ("v1", "v2")},
                          **({"real_rows": real["rows"], "real_clean_v1": real["v1_clean"] / real["rows"],
                              "real_clean_v2": real["v2_clean"] / real["rows"], "real_wrong_v1": real["v1_wrong"] / real["rows"],
                              "real_wrong_v2": real["v2_wrong"] / real["rows"]} if real else {})}
    curve_path = RESULTS_DIR / "v2_threshold_curve.json"
    if curve_path.exists():
        cv = json.load(open(curve_path))
        out["curve"] = {"chosen": cv["chosen"], "rule": cv["rule"],
                        "points": [{"t": c["threshold"], "precision": c["hard"]["auto_precision"]["value"],
                                    "lo": c["hard"]["auto_precision"]["lo"], "coverage": c["hard"]["auto_coverage"]["value"],
                                    "wrong": c["hard"]["wrong_confident_rate"]["value"]} for c in cv["curve"]]}
    cal_path = RESULTS_DIR / "v2_calibration_val.json"
    if cal_path.exists():
        cal = json.load(open(cal_path))
        out["calibration"] = {"ece": cal["ece_all"], "proposals": cal["proposals"]}
    (ROOT / "app" / "eval" / "v2-summary.json").write_text(json.dumps(out, indent=1))
    print("app/eval/v2-summary.json written")


if __name__ == "__main__":
    samples()
    summary()
