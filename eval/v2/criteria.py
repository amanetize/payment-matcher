"""Pre-registered targets (plan section 15.8): show, or freeze once the owner has confirmed them.

  python -m eval.v2.criteria show
  python -m eval.v2.criteria freeze --confirmed-by "<name>"

Freezing records the confirmer and time, hashes the targets, and appends the hash to docs/v2-log.md.
It refuses if any test ledger already exists, or if the file is already frozen.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

from eval.gen2 import DATA_DIR
from eval.splits import SYNTH_V2

HERE = Path(__file__).parent
PATH = HERE / "criteria.json"
LOG = HERE.parents[1] / "docs" / "v2-log.md"


def targets_hash(c: dict) -> str:
    return hashlib.sha256(json.dumps(c["targets"], sort_keys=True).encode()).hexdigest()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("action", choices=["show", "freeze"])
    ap.add_argument("--confirmed-by")
    a = ap.parse_args()
    c = json.load(open(PATH))
    if a.action == "show":
        print(f"status: {c['status']}; targets hash {targets_hash(c)[:16]}")
        for t in c["targets"]:
            print(f"- {t['id']}: {t['metric']} {t['op']} {t.get('value', '')}"
                  + (f" (+{t['delta']:.0%} over {t['relative_to']})" if "delta" in t else ""))
        return
    if c["status"] == "frozen":
        raise SystemExit(f"already frozen at {c['frozen_at']} (sha256 {c['sha256'][:16]})")
    if not a.confirmed_by:
        raise SystemExit("--confirmed-by is required: targets are frozen only after the owner confirms them")
    existing = [p.name for p in DATA_DIR.glob("*_seed*") if int(p.name.rsplit("seed", 1)[1]) in SYNTH_V2["test"]]
    if existing:
        raise SystemExit(f"test ledgers already exist ({existing[:3]}...): targets must be frozen before test data")
    c.update(status="frozen", confirmed_by=a.confirmed_by,
             frozen_at=datetime.now(timezone.utc).isoformat(timespec="seconds"), sha256=targets_hash(c))
    PATH.write_text(json.dumps(c, indent=1) + "\n")
    with open(LOG, "a") as f:
        f.write(f"\n### Targets frozen\n\n`eval/v2/criteria.json` frozen {c['frozen_at']}, confirmed by {c['confirmed_by']}, "
                f"targets sha256 `{c['sha256']}`.\n")
    print(f"frozen; sha256 {c['sha256']}")


if __name__ == "__main__":
    main()
