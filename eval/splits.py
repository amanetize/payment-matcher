"""The one place that says which data is train, val and test.

Rules:
- train: look at anything, tune anything.
- val: run metrics to check a change. Read aggregate numbers only; do not tune on single cases.
- test: never generated, read or scored until the final run. Opening it needs --final-test,
  and every opening is logged in eval/results/test_access.log.

Synthetic seeds 4 to 8 were the held-out set until 17 Dec 2026. Their numbers and failure cases
had been read by then, so they are val now. Test seeds 9 to 13 had never been generated.

Real narrations (eval/real_narrations.py) are split by bank account, so no account is in two
splits. Accounts are named by the first 10 hex characters of sha256(account number). Before this
split was made, aggregate counts and about 100 sample narrations had been read across all accounts
(docs/real-data-research.md, section 6). The real test split is therefore not fully unseen.
"""

from __future__ import annotations

import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

SYNTH = {"train": [1, 2, 3], "val": [4, 5, 6, 7, 8], "test": [9, 10, 11, 12, 13]}

# Generator v2 (eval/gen2.py, easy, medium and hard profiles). Unit: one ledger, a whole business, so a
# split never cuts a match. Test ledgers are generated only in the final run (--final-test).
SYNTH_V2 = {"train": list(range(101, 121)), "val": list(range(201, 211)), "test": list(range(301, 311))}

REAL_ACCOUNTS = {
    "train": ["227cc86e11", "309c132f3b", "fcc8e06eda"],
    "val": ["df2be65b29", "799b49072e", "b84c986b29"],
    "test": ["71d08e53b7", "fb0521471e", "1da7210280", "a85ce99c0e"],
}

ACCESS_LOG = Path(__file__).parent / "results" / "test_access.log"


def split_of_seed(seed: int) -> str:
    for table in (SYNTH, SYNTH_V2):
        for name, seeds in table.items():
            if seed in seeds:
                return name
    raise ValueError(f"seed {seed} is in no split; add it to eval/splits.py first")


def guard(splits_used: set[str], final_test: bool, what: str) -> None:
    """Stop unless test is explicitly unlocked. Log every unlocked use."""
    if "test" not in splits_used:
        return
    if not final_test:
        sys.exit(f"Refusing to touch the test split ({what}). It is for the final run only. "
                 "Pass --final-test when that run is agreed.")
    try:
        rev = subprocess.check_output(["git", "rev-parse", "--short", "HEAD"], stderr=subprocess.DEVNULL,
                                      cwd=Path(__file__).parent).decode().strip()
    except Exception:
        rev = "unknown"
    ACCESS_LOG.parent.mkdir(exist_ok=True)
    with open(ACCESS_LOG, "a") as f:
        f.write(f"{datetime.now(timezone.utc).isoformat(timespec='seconds')}\tgit {rev}\t{what}\n")
    print(f"TEST SPLIT UNLOCKED: {what} (logged to {ACCESS_LOG.name})", file=sys.stderr)
