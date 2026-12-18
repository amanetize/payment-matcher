"""Ingest one uploaded file: find the table, map its columns, check the mapping, output canonical rows.

Order of attempts, stopping at the first mapping that passes the code checks:
  person mapping (if sent)  ->  canonical v1 format  ->  saved template  ->  T0 code  ->  T1 model  ->  T2 model
A statement mapping must be "strong" (an arithmetic check passed) to be used without a person; a "weak"
or failed one comes back with the best proposal for a person to confirm or fix. A person-confirmed
mapping is used once its parse checks pass, and is saved as a template for that layout.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from engine.llm import LLMUnavailable

from ..harness.log import EventLog
from .mapping import INVOICE_ROLES, STATEMENT_ROLES, Mapping, canonical, propose_model, propose_t0
from .table import Table, find_table
from .validate import Checked, check_invoices, check_statement


class TemplateStore:
    """Layout fingerprint -> mapping that passed. Kept by the caller (browser, file), passed in and out."""

    def __init__(self, items: list[dict] | None = None):
        self.items: dict[str, dict] = {}
        for it in items or []:
            if isinstance(it, dict) and isinstance(it.get("fingerprint"), str) and isinstance(it.get("roles"), list):
                self.items[it["fingerprint"]] = it

    def get(self, fp: str, kind: str, width: int) -> Mapping | None:
        it = self.items.get(fp)
        allowed = STATEMENT_ROLES if kind == "statement" else INVOICE_ROLES
        if not it or it.get("kind") != kind or len(it["roles"]) != width or any(r not in allowed for r in it["roles"]):
            return None
        return Mapping(kind=kind, roles=list(it["roles"]), source="template", date_order=it.get("date_order"))

    def put(self, fp: str, m: Mapping, strength: str, header: list[str]) -> dict:
        prev = self.items.get(fp, {})
        origin = prev.get("learned_from") if m.source == "template" and prev else m.source
        it = {"fingerprint": fp, "kind": m.kind, "roles": m.roles, "date_order": m.date_order,
              "learned_from": origin, "strength": strength, "header": header}
        self.items[fp] = it
        return it


@dataclass
class Ingested:
    kind: str
    status: str                    # "mapped" or "needs_person"
    table: Table
    mapping: Mapping
    checked: Checked
    tried: list[dict] = field(default_factory=list)
    template: dict | None = None   # a new template to keep, if any

    def summary(self) -> dict:
        return {"kind": self.kind, "status": self.status, "fingerprint": self.table.fingerprint,
                "mapping": self.mapping.as_dict(self.table.header), "strength": self.checked.strength,
                "checks": self.checked.checks, "problems": self.checked.problems, "tried": self.tried,
                "rows_read": len(self.checked.records)}

    def preview(self) -> dict:
        """What the mapping screen shows: headers, first rows, the proposal and why it stopped."""
        return {**self.summary(), "header": self.table.header, "sample": self.table.rows[:6],
                "title": self.table.title[:4], "roles": STATEMENT_ROLES if self.kind == "statement" else INVOICE_ROLES}


def _check(t: Table, m: Mapping) -> Checked:
    return check_statement(t, m) if m.kind == "statement" else check_invoices(t, m)


def ingest(name: str, data: bytes | str, kind: str, router=None, templates: TemplateStore | None = None,
           person: dict | None = None, log: EventLog | None = None, tiers: tuple[str, ...] = ("T1", "T2")) -> Ingested:
    t = find_table(name, data)
    templates = templates if templates is not None else TemplateStore()
    tried: list[dict] = []
    best: tuple[Mapping, Checked] | None = None

    def attempt(m: Mapping | None, accept_weak: bool = False) -> Ingested | None:
        nonlocal best
        if m is None:
            return None
        c = _check(t, m)
        m.date_order = c.date_order or m.date_order
        tried.append({"source": m.source, "strength": c.strength, "problems": c.problems[:3]})
        if log is not None:
            log.append("ingest_attempt", file_kind=kind, source=m.source, fingerprint=t.fingerprint, strength=c.strength,
                       problems=c.problems[:3])
        rank = {"strong": 2, "weak": 1, "fail": 0}
        if best is None or rank[c.strength] > rank[best[1].strength]:
            best = (m, c)
        if c.strength == "strong" or (accept_weak and c.ok):
            tpl = None
            if m.source in ("T0", "T1", "T2", "person") and m.kind == "statement" or m.source in ("T1", "T2", "person"):
                tpl = templates.put(t.fingerprint, m, c.strength, t.header)
            return Ingested(kind, "mapped", t, m, c, tried, tpl)
        return None

    if person:
        roles = person.get("roles")
        allowed = STATEMENT_ROLES if kind == "statement" else INVOICE_ROLES
        if isinstance(roles, list) and len(roles) == len(t.header) and all(r in allowed for r in roles):
            order = person.get("date_order") if person.get("date_order") in ("ymd", "dmy", "mdy") else None
            got = attempt(Mapping(kind, list(roles), "person", order), accept_weak=True)
            if got:
                return got
    tpl = templates.get(t.fingerprint, kind, len(t.header))
    # A layout a person confirmed is trusted when its parse checks pass: the person settled credit and debit.
    person_tpl = bool(tpl) and templates.items[t.fingerprint].get("learned_from") == "person"
    got = attempt(canonical(t, kind), accept_weak=True) or attempt(tpl, accept_weak=person_tpl)
    if got:
        return got
    got = attempt(propose_t0(t, kind))
    if got:
        return got
    if router is not None:
        for tier in tiers:
            if not router.available(tier):
                continue
            problems = best[1].problems if best else None
            try:
                m = propose_model(t, kind, router, tier, problems)
            except (LLMUnavailable, ValueError, KeyError, TypeError) as e:
                tried.append({"source": tier, "strength": "fail", "problems": [str(e)[:120]]})
                continue
            got = attempt(m)
            if got:
                return got
    m, c = best
    return Ingested(kind, "needs_person", t, m, c, tried)


# ---------- canonical rows for the matcher ----------

def _slug(name: str) -> str:
    return re.sub(r"[^A-Z0-9]+", "", name.upper())[:24] or "UNKNOWN"


def bank_rows(ing: Ingested) -> list[dict]:
    """Credits only, oldest first, as v1's bank.csv: payment_id, date, narration, amount (rupees)."""
    recs = ing.checked.records
    if len(recs) > 1 and recs[0]["date"] > recs[-1]["date"]:
        recs = list(reversed(recs))
    out = []
    pid_col = ing.mapping.col("payment_id")
    for r in recs:
        if r["credit"] <= 0:
            continue
        pid = ing.table.rows[r["row"]][pid_col].strip() if pid_col is not None else ""
        out.append({"payment_id": pid or f"P{len(out) + 1:04d}", "date": r["date"].isoformat(),
                    "narration": r["narration"], "amount": f"{r['credit'] / 100:.2f}"})
    return out


def invoice_rows(ing: Ingested) -> list[dict]:
    """As v1's invoices.csv. A missing customer id is derived from the customer name."""
    out = []
    for r in ing.checked.records:
        row = {"invoice_id": r["invoice_id"], "customer_id": r["customer_id"] or "N-" + _slug(r["customer_name"]),
               "customer_name": r["customer_name"], "invoice_date": r["invoice_date"].isoformat(),
               "due_date": r["due_date"].isoformat() if r.get("due_date") else "",
               "amount": f"{r['amount'] / 100:.2f}"}
        if r.get("taxable") is not None:
            row["taxable"] = f"{r['taxable'] / 100:.2f}"
        out.append(row)
    return out
