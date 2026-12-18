"""Payer -> customer. Code first; every rule is a retrieval rule, none decides an amount.

Evidence, strongest first:
  1. identity memory      a UPI ID, payer text or account digits seen before for one customer
  2. UPI ID prefix        the UPI ID's local part (5+ letters) starts exactly one customer's name
  3. payer prefix         the payer text (3+ letters, honorific removed) starts exactly one customer's name,
                          or its first word
  4. v1 name score        v1's similarity (SequenceMatcher and abbreviations), with v1's confidence rule
Candidates also get an acronym check (initials) and a character 3-gram TF-IDF score, for ranking only.
Confident only on a unique hit from 1, 2 or 3, or on v1's own rule when 2 and 3 do not point elsewhere.
"""

from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass

from engine.candidates import Customer, payer_confident, rank_customers

from ..read.narration import Reading, strip_honorific
from .memory import MemoryStore

SUFFIXES = re.compile(r"\b(PVT|LTD|LLP|PRIVATE|LIMITED|CO|AND|THE|MS|M S)\b")


def nospace(s: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", s.upper())


def _grams(s: str) -> Counter:
    s = f"  {nospace(s)} "
    return Counter(s[i:i + 3] for i in range(len(s) - 2))


@dataclass
class Resolution:
    ranked: list[tuple[float, Customer]]
    confident: bool
    how: str            # memory:vpa, memory:payer, memory:acct, upi_prefix, payer_prefix, v1, none
    detail: str = ""


class Resolver:
    def __init__(self, customers: list[Customer], memory: MemoryStore | None = None):
        self.customers = customers
        self.memory = memory
        self.by_id = {c.customer_id: c for c in customers}
        self.names = {c.customer_id: nospace(SUFFIXES.sub(" ", c.name.upper())) for c in customers}
        self.first = {c.customer_id: nospace(c.name.split()[0]) if c.name.split() else "" for c in customers}
        self.initials = {c.customer_id: "".join(w[0] for w in SUFFIXES.sub(" ", c.name.upper()).split()) for c in customers}
        grams = {cid: _grams(n) for cid, n in self.names.items()}
        df = Counter(g for v in grams.values() for g in v)
        n = len(customers) or 1
        self.idf = {g: math.log((1 + n) / (1 + d)) + 1 for g, d in df.items()}
        self.vecs = {cid: self._vec(v) for cid, v in grams.items()}

    def _vec(self, grams: Counter) -> dict:
        v = {g: c * self.idf.get(g, math.log(1 + len(self.customers)) + 1) for g, c in grams.items()}
        norm = math.sqrt(sum(x * x for x in v.values())) or 1.0
        return {g: x / norm for g, x in v.items()}

    def tfidf(self, text: str) -> dict[str, float]:
        q = self._vec(_grams(text))
        return {cid: sum(q.get(g, 0) * w for g, w in vec.items()) for cid, vec in self.vecs.items()}

    def prefix_hits(self, text: str, min_len: int) -> set[str]:
        t = nospace(text)
        if len(t) < min_len:
            return set()
        return {cid for cid, n in self.names.items() if n.startswith(t)} | \
               {cid for cid, f in self.first.items() if len(t) >= 4 and f.startswith(t) and len(t) >= len(f) - 1}

    def resolve(self, r: Reading) -> Resolution:
        v1_ranked = rank_customers(r.narr.payer, self.customers)
        v1_conf = payer_confident(v1_ranked)
        payer = strip_honorific(r.payer)

        def ranked_with(top_cid: str, score: float) -> list[tuple[float, Customer]]:
            rest = [(s, c) for s, c in v1_ranked if c.customer_id != top_cid]
            return [(score, self.by_id[top_cid])] + rest

        upi = self.prefix_hits(r.vpa.upper(), 5) if r.vpa else set()
        pre = self.prefix_hits(payer, 3) if payer else set()
        if self.memory is not None:
            hit = self.memory.lookup(payer, r.vpa, r.last4)
            # memory never overrides what the line itself points at
            if hit and hit[0] in self.by_id and hit[0] in (upi or pre or {hit[0]}):
                return Resolution(ranked_with(hit[0], 1.0), True, f"memory:{hit[1]}")
        if len(upi) == 1:
            cid = next(iter(upi))
            if not pre or cid in pre:
                return Resolution(ranked_with(cid, 0.95), True, "upi_prefix", r.vpa)
        if len(pre) == 1 and (not upi or pre <= upi):
            cid = next(iter(pre))
            return Resolution(ranked_with(cid, 0.95 if len(nospace(payer)) >= 4 else 0.9), True, "payer_prefix", payer)
        evidence = upi or pre
        if v1_conf and (not evidence or v1_ranked[0][1].customer_id in evidence):
            return Resolution(v1_ranked, True, "v1")
        # not confident: rank prefix hits first, then by TF-IDF plus v1 score, so the right one is in the top 3
        tf = self.tfidf(r.vpa or payer) if (r.vpa or payer) else {}
        acr = nospace(payer)
        boost = {cid: (0.5 if cid in evidence else 0.0) + (0.2 if acr and self.initials[cid] == acr else 0.0)
                 for cid in self.by_id}
        ranked = sorted(v1_ranked, key=lambda sc: -(sc[0] + boost[sc[1].customer_id] + 0.3 * tf.get(sc[1].customer_id, 0)))
        how = "ambiguous_prefix" if evidence else ("v1" if r.narr.payer else "none")
        return Resolution(ranked, False, how, ",".join(sorted(evidence)))
