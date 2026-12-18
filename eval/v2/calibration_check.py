"""Out-of-sample calibration of the scorer on val ledgers: is a proposal given 90% right about 90% of the time?

  python -m eval.v2.calibration_check

Proposals come from engine2 with scoring off (as in training). Reports calibration error (10 bins) for
all proposals and for the top proposal of each payment that can be applied (exact-sum sets), and the
reliability table. Writes eval/results/v2_calibration_val.json. Evaluation only; nothing is tuned here.
"""

from __future__ import annotations

import json

from engine2.score.features import eligible
from engine2.score.model import Scorer
from eval.run_eval import RESULTS_DIR
from eval.splits import SYNTH_V2, guard
from eval.v2.train_ranker import ece, rows_for


def main() -> None:
    guard({"val"}, False, "calibration_check")
    sc = Scorer.load()
    rows = rows_for(SYNTH_V2["val"])
    ps = [sc.prob(f) for f, _, _, _ in rows]
    ys = [y for _, y, _, _ in rows]
    el = [(p, y) for p, (_, y, e, _) in zip(ps, rows) if e]
    table = []
    for b in range(10):
        sel = [(p, y) for p, y in zip(ps, ys) if b / 10 <= p < (b + 1) / 10 or (b == 9 and p == 1.0)]
        if sel:
            table.append({"bin": f"{b / 10:.1f} to {(b + 1) / 10:.1f}", "n": len(sel),
                          "mean_p": sum(p for p, _ in sel) / len(sel), "right": sum(y for _, y in sel) / len(sel)})
    out = {"proposals": len(rows), "ece_all": ece(ps, ys), "eligible": len(el),
           "ece_eligible": ece([p for p, _ in el], [y for _, y in el]), "reliability": table}
    RESULTS_DIR.mkdir(exist_ok=True)
    (RESULTS_DIR / "v2_calibration_val.json").write_text(json.dumps(out, indent=1))
    print(f"val proposals {out['proposals']}: calibration error {out['ece_all']:.3f}; eligible {out['eligible']}: {out['ece_eligible']:.3f}")
    for t in table:
        print(f"  {t['bin']}: n {t['n']}, mean p {t['mean_p']:.3f}, right {t['right']:.3f}")


if __name__ == "__main__":
    main()
