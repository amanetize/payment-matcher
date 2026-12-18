"""Append-only, hash-chained event log for one run.

Same chain format as engine.guardian.AppendOnlyLog ({"prev", "rec", "hash"}, sha256 over prev + sorted
JSON of rec), so either verifier works on either file. Kept in memory because the Vercel function has
no writable disk; pass a path to also append every row to a JSONL file (eval runs).
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

GENESIS = "0" * 64


def _hash(prev: str, rec: dict) -> str:
    body = json.dumps(rec, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256((prev + body).encode()).hexdigest()


class EventLog:
    def __init__(self, path: str | Path | None = None):
        self.rows: list[dict] = []
        self.prev = GENESIS
        self.path = Path(path) if path else None
        if self.path:
            self.path.parent.mkdir(parents=True, exist_ok=True)

    def append(self, kind: str, **data) -> int:
        """Add one event. Returns its sequence number."""
        rec = {"seq": len(self.rows), "kind": kind, **data}
        h = _hash(self.prev, rec)
        row = {"prev": self.prev, "rec": rec, "hash": h}
        self.rows.append(row)
        self.prev = h
        if self.path:
            with open(self.path, "a", encoding="utf-8") as f:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
        return rec["seq"]

    @property
    def head(self) -> str:
        return self.prev

    def events(self, start: int = 0, kind: str | None = None) -> list[dict]:
        return [r["rec"] for r in self.rows[start:] if kind is None or r["rec"]["kind"] == kind]

    @staticmethod
    def verify(rows: list[dict]) -> tuple[bool, int]:
        """True if every row chains to the one before it. Returns (ok, rows checked before a break)."""
        prev, n = GENESIS, 0
        for row in rows:
            if row["prev"] != prev or _hash(prev, row["rec"]) != row["hash"]:
                return False, n
            prev, n = row["hash"], n + 1
        return True, n

    @staticmethod
    def verify_file(path: str | Path) -> tuple[bool, int]:
        with open(path, encoding="utf-8") as f:
            return EventLog.verify([json.loads(line) for line in f if line.strip()])
