"""Identity memory: payer identifiers seen before -> customer.

Keys are hashed with a per-business salt before they are stored, so the store never holds a UPI ID or
account digits in clear. Three kinds of key:
  vpa     the UPI ID's local part as the line shows it
  payer   the payer text (upper case, letters and digits)
  acct    the last 4 account digits together with the first 3 payer letters (4 digits alone collide)
A hit settles who paid, never how much. Each entry keeps counts and where it was learned, and can be removed.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field


def _norm(s: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", (s or "").upper())


@dataclass
class MemoryStore:
    salt: str = "default"
    entries: dict[str, dict] = field(default_factory=dict)   # hashed key -> {customer_id, kind, count, source}

    def _h(self, kind: str, value: str) -> str:
        return kind + ":" + hashlib.sha256(f"{self.salt}|{kind}|{value}".encode()).hexdigest()[:20]

    def keys_for(self, payer: str, vpa: str, last4: str) -> list[tuple[str, str]]:
        out = []
        if len(vpa) >= 6:
            out.append(("vpa", self._h("vpa", vpa.lower())))
        p = _norm(payer)
        if len(p) >= 5:  # short codes like 'PAT' fit several customers; they are never remembered
            out.append(("payer", self._h("payer", p)))
        if last4 and len(p) >= 3:
            out.append(("acct", self._h("acct", last4 + p[:3])))
        return out

    def learn(self, payer: str, vpa: str, last4: str, customer_id: str, source: str) -> None:
        for kind, k in self.keys_for(payer, vpa, last4):
            e = self.entries.get(k)
            if e and e["customer_id"] != customer_id:
                e["conflicts"] = e.get("conflicts", 0) + 1  # the same identifier for two customers: stop trusting it
                continue
            self.entries[k] = {"customer_id": customer_id, "kind": kind, "count": (e or {}).get("count", 0) + 1,
                               "source": (e or {}).get("source", source), "conflicts": (e or {}).get("conflicts", 0)}

    def lookup(self, payer: str, vpa: str, last4: str) -> tuple[str, str] | None:
        """(customer_id, key kind) from the strongest key that is known and never conflicted."""
        for kind, k in self.keys_for(payer, vpa, last4):
            e = self.entries.get(k)
            if e and not e.get("conflicts"):
                return e["customer_id"], kind
        return None

    def forget(self, customer_id: str | None = None) -> int:
        drop = [k for k, e in self.entries.items() if customer_id is None or e["customer_id"] == customer_id]
        for k in drop:
            del self.entries[k]
        return len(drop)

    def to_list(self) -> list[dict]:
        return [{"key": k, **e} for k, e in self.entries.items()]

    @classmethod
    def from_list(cls, items: list[dict] | None, salt: str = "default") -> "MemoryStore":
        m = cls(salt=salt)
        for it in items or []:
            if isinstance(it, dict) and isinstance(it.get("key"), str) and isinstance(it.get("customer_id"), str):
                m.entries[it["key"]] = {k: it[k] for k in ("customer_id", "kind", "count", "source", "conflicts") if k in it}
        return m
