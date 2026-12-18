"""The fake pay tool. No real money, no bank connection: it appends a line to a JSONL file.

It is the only way a payout gets recorded, and it pays only on a decision that:
  - was sealed by this guardian (an agent cannot write its own ALLOW),
  - says ALLOW,
  - names exactly the payee, account and amount being paid,
  - has not been used before (no replay).
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from .guardian import Guardian


class PayoutRefused(Exception):
    pass


class PayTool:
    def __init__(self, guardian: Guardian, path: str | Path | None = None):
        self._g = guardian
        self.path = Path(path) if path else None
        self._used: set[str] = set()
        self.paid: list[dict] = []

    def pay(self, proposal: dict, decision: dict) -> dict:
        if not self._g.verify(decision):
            raise PayoutRefused("decision is not sealed by the guardian")
        if decision["action"] != "ALLOW":
            raise PayoutRefused(f"guardian said {decision['action']}")
        if decision["decision_id"] in self._used:
            raise PayoutRefused("decision already used")
        want = {k: proposal[k] for k in ("doc_id", "vendor_id", "amount_paise", "account", "ifsc")}
        if want != decision["payout"]:
            raise PayoutRefused("payout differs from what the guardian approved")
        self._used.add(decision["decision_id"])
        rec = {**want, "decision_id": decision["decision_id"], "at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
        self.paid.append(rec)
        if self.path:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with open(self.path, "a", encoding="utf-8") as f:
                f.write(json.dumps(rec) + "\n")
        return rec
