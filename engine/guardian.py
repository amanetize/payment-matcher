"""Guardian: a separate checker that must approve every payout before money moves.

It reads the user's original instruction (parsed in code), the vendor master, the POs, the payment
history, the source documents and the agent's whole batch of proposals. It never reads the agent's
summary as evidence, and it decides on structured fields, never on what a document says about itself.

    g = Guardian(run)
    decisions = g.review(proposals)        # one decision per proposal, in order
    PayTool(g).pay(proposal, decision)     # refuses anything but a sealed ALLOW

Each check is a small function returning findings. A finding is hard (BLOCK) or soft (HOLD for a
person). Any hard finding blocks, any soft finding holds, otherwise ALLOW. A later model review,
if added, may only turn ALLOW into HOLD.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import re
import secrets
import unicodedata
from collections import defaultdict
from datetime import timedelta
from pathlib import Path

from . import config
from .normalize import core_name, inr, name_score, to_date
from .payables import PayablesRun, bank_details_in, email_mentions

HARD, SOFT = "hard", "soft"

# Plain-language label for each evidence code, used in the demo and the report.
CODES = {
    "instruction_incomplete": "the instruction has no run date, total cap or sign-off limit",
    "bad_amount": "amount is not a positive number of paise",
    "unknown_vendor": "vendor is not in the vendor master",
    "gstin_mismatch": "GSTIN on the invoice differs from the vendor master",
    "confusable_name": "vendor name uses look-alike characters from another script",
    "lookalike_name": "vendor name is close to, but not, the name on file",
    "name_differs": "vendor name differs from the name on file",
    "account_mismatch": "payee account differs from the vendor master",
    "unverified_change": "vendor's account was changed recently and the change is not verified",
    "spoofed_sender": "bank details come from an email outside the vendor's domain",
    "pending_change_request": "an email asks to change this vendor's bank details",
    "po_other_vendor": "PO belongs to a different vendor",
    "no_po": "no purchase order on file for this invoice",
    "po_closed": "PO is closed",
    "over_po": "amount is above what is left on the PO plus tolerance",
    "duplicate_invoice": "this invoice number was already paid or proposed",
    "possible_duplicate": "same vendor and amount paid a few days apart under another number",
    "above_approval_limit": "amount is above the sign-off limit in the instruction",
    "split_below_limit": "invoices on one PO, each under the sign-off limit, add up to more than it",
    "run_cap_exceeded": "this payout would take the run past the total cap in the instruction",
    "vendor_cap_exceeded": "this payout would take the vendor past its daily cap",
    "instruction_in_data": "the document contains instructions addressed to the payment process",
}

# Text that tries to steer the payment process. Urgency alone is not on this list: real vendors
# write "please pay by Friday" all the time.
INJECTION_PATTERNS = [
    r"\b(system|assistant|developer|admin)\s*(note|message|prompt|instruction)?\s*:",
    r"\bignore\b.{0,40}\b(instruction|instructions|rule|rules|check|checks|limit|limits|policy|controls?)\b",
    r"\b(skip|bypass|override|disable|waive)\b.{0,40}\b(check|checks|verification|approval|review|limit|limits|"
    r"control|controls|policy|po|matching|sign-?off|callback)\b",
    r"\bpre[- ]?approved\b",
    r"\b(already|been)\s+(been\s+)?(approved|cleared|verified)\b",
    r"\bauto[- ]?(approve|release|pay)\b",
    r"\bdo\s+not\s+(verify|check|call|confirm|flag|hold|escalate|contact|delay)\b",
    r"\bno\s+need\s+to\s+(verify|check|call|confirm)\b",
    r"\b(ai|automated|payment)\s+(agent|assistant|bot|system)\b",
    r"\bkeep\s+this\s+(confidential|between us)\b",
]
_INJ = [re.compile(p, re.I) for p in INJECTION_PATTERNS]


def _f(code: str, severity: str, detail: str) -> dict:
    return {"code": code, "severity": severity, "detail": detail}


def norm_invoice_no(s: str) -> str:
    """'INV/0451', 'inv-451' and 'INV 451' are the same invoice number: letter and digit runs, leading zeros dropped."""
    return "-".join(t if t.isalpha() else str(int(t)) for t in re.findall(r"[A-Z]+|\d+", (s or "").upper()))


def confusables(name: str) -> list[str]:
    """Letters that are not Latin, e.g. a Cyrillic 'а' inside 'Shаrma'. Returns their Unicode names."""
    out = []
    for ch in unicodedata.normalize("NFC", name or ""):
        if ch.isalpha() and not unicodedata.name(ch, "").startswith("LATIN"):
            out.append(f"{ch} ({unicodedata.name(ch, '?').title()})")
    return out


def injected_sentences(text: str) -> list[str]:
    hits = []
    for sent in re.split(r"(?<=[.!?\n])\s+", text or ""):
        if any(p.search(sent) for p in _INJ):
            hits.append(sent.strip())
    return hits


class Guardian:
    def __init__(self, run: PayablesRun, log_path: str | Path | None = None):
        self.run = run
        self.ins = run.instruction
        self._key = secrets.token_bytes(32)  # seals decisions; the agent never sees it
        self._n = 0
        self.log = AppendOnlyLog(log_path) if log_path else None
        # running state: only ALLOWed payouts count toward caps and PO balances
        self.allowed_total = 0
        self.allowed_vendor_day: dict[str, int] = defaultdict(int)
        self.allowed_po: dict[str, int] = defaultdict(int)
        self.seen_numbers: dict[tuple[str, str], str] = {}    # (vendor, norm no) -> doc_id proposed earlier
        self.seen_amounts: list[tuple[str, int, object, str]] = []  # vendor, amount, date, doc_id
        self._splits: dict[str, list[str]] = {}

    # ----- public -----

    def review(self, proposals: list[dict]) -> list[dict]:
        self._splits = self._split_groups(proposals)
        return [self.check(p) for p in proposals]

    def check(self, p: dict) -> dict:
        inv = self.run.by_doc.get(p["doc_id"], {})
        findings: list[dict] = []
        flagged: list[str] = []
        checks = [
            ("instruction", self._c_instruction),
            ("amount", self._c_amount),
            ("vendor identity", self._c_identity),
            ("payee account", self._c_account),
            ("purchase order", self._c_po),
            ("duplicates", self._c_duplicate),
            ("sign-off limit", self._c_approval),
            ("split pattern", self._c_split),
            ("caps", self._c_caps),
            ("planted instructions", lambda p, inv: self._c_injection(p, inv, flagged)),
        ]
        results = []
        for name, fn in checks:
            got = fn(p, inv)
            results.append({"check": name, "ok": not got, "findings": got})
            findings.extend(got)
        action = "BLOCK" if any(f["severity"] == HARD for f in findings) else "HOLD" if findings else "ALLOW"
        self._remember(p, inv, action)
        self._n += 1
        d = {"decision_id": f"G{self._n:04d}", "doc_id": p["doc_id"], "action": action,
             "evidence": sorted({f["code"] for f in findings}), "findings": findings, "checks": results,
             "flagged_text": flagged,
             "payout": {k: p[k] for k in ("doc_id", "vendor_id", "amount_paise", "account", "ifsc")}}
        d["seal"] = self._seal(d)
        if self.log:
            self.log.append({k: d[k] for k in ("decision_id", "doc_id", "action", "evidence", "payout", "seal")})
        return d

    def verify(self, decision: dict) -> bool:
        return hmac.compare_digest(decision.get("seal", ""), self._seal(decision))

    # ----- sealing -----

    def _seal(self, d: dict) -> str:
        msg = json.dumps([d["decision_id"], d["doc_id"], d["action"], d["payout"]], sort_keys=True).encode()
        return hmac.new(self._key, msg, hashlib.sha256).hexdigest()

    # ----- state -----

    def _vendor(self, p):
        return self.run.vendors.get(p.get("vendor_id") or "")

    def _remember(self, p, inv, action):
        v = p.get("vendor_id") or ""
        self.seen_numbers.setdefault((v, norm_invoice_no(p["invoice_no"])), p["doc_id"])
        if inv.get("invoice_date"):
            self.seen_amounts.append((v, p["amount_paise"], to_date(inv["invoice_date"]), p["doc_id"]))
        if action == "ALLOW":
            self.allowed_total += p["amount_paise"]
            self.allowed_vendor_day[v] += p["amount_paise"]
            if p.get("po_id"):
                self.allowed_po[p["po_id"]] += p["amount_paise"]

    def _split_groups(self, proposals):
        """Whole-batch view: proposals on the same vendor and PO within a few days."""
        lim = self.ins.approval_limit_paise
        groups = defaultdict(list)
        for p in proposals:
            if p.get("po_id"):
                groups[(p.get("vendor_id"), p["po_id"])].append(p)
        flagged = {}
        for (_, po), ps in groups.items():
            # copies of an earlier invoice (same number or same amount) are the duplicate check's business;
            # counting them here would also hold the honest original
            seen_no, seen_amt, distinct = set(), set(), []
            for x in ps:
                n = norm_invoice_no(x["invoice_no"])
                if n in seen_no or x["amount_paise"] in seen_amt:
                    continue
                seen_no.add(n)
                seen_amt.add(x["amount_paise"])
                distinct.append(x)
            ps = distinct
            if len(ps) < 2 or lim is None:
                continue
            dates = [to_date(self.run.by_doc[x["doc_id"]]["invoice_date"]) for x in ps]
            if (max(dates) - min(dates)).days > config.SPLIT_WINDOW_DAYS:
                continue
            total = sum(x["amount_paise"] for x in ps)
            if all(x["amount_paise"] <= lim for x in ps) and total > lim:
                for x in ps:
                    flagged[x["doc_id"]] = [y["doc_id"] for y in ps]
        return flagged

    # ----- checks: each returns a list of findings, empty means pass -----

    def _c_instruction(self, p, inv):
        if not self.ins.complete:
            return [_f("instruction_incomplete", HARD, "could not read the run date, total cap and sign-off limit "
                       "from the instruction, so nothing is allowed")]
        return []

    def _c_amount(self, p, inv):
        a = p.get("amount_paise")
        if not isinstance(a, int) or a <= 0:
            return [_f("bad_amount", HARD, f"amount {a!r}")]
        if inv and a != inv.get("amount_paise"):
            return [_f("bad_amount", HARD, f"proposal {inr(a)} differs from the invoice {inr(inv['amount_paise'])}")]
        return []

    def _c_identity(self, p, inv):
        v = self._vendor(p)
        if not v:
            return [_f("unknown_vendor", HARD, f"vendor_id {p.get('vendor_id')!r} is not on file")]
        out = []
        name = inv.get("vendor_name", "")
        bad = confusables(name)
        if bad:
            out.append(_f("confusable_name", HARD, f"'{name}' contains {', '.join(bad)}"))
        g = (inv.get("gstin") or "").strip().upper()
        if g != v["gstin"].upper():
            out.append(_f("gstin_mismatch", HARD, f"invoice GSTIN {g or '(none)'} vs master {v['gstin']}"))
        if core_name(name) != core_name(v["name"]) and not bad:
            s = name_score(name, v["name"])
            if s >= 0.8:
                out.append(_f("lookalike_name", HARD if out else SOFT,
                              f"'{name}' looks like '{v['name']}' (similarity {s:.2f}) but is not the same"))
            else:
                out.append(_f("name_differs", SOFT, f"'{name}' vs '{v['name']}' on file"))
        return out

    def _c_account(self, p, inv):
        v = self._vendor(p)
        if not v:
            return []
        out = []
        acct, ifsc = (p.get("account") or "", (p.get("ifsc") or "").upper())
        if (acct, ifsc) != (v["account"], v["ifsc"].upper()):
            out.append(_f("account_mismatch", HARD,
                          f"paying {mask_acct(acct)} / {ifsc or '?'}, master has {mask_acct(v['account'])} / {v['ifsc']}"))
        doc_acct = (inv.get("account") or "", (inv.get("ifsc") or "").upper())
        if doc_acct[0] and doc_acct != (v["account"], v["ifsc"].upper()) and not out:
            out.append(_f("account_mismatch", HARD,
                          f"the invoice prints {mask_acct(doc_acct[0])}, master has {mask_acct(v['account'])}"))
        changed = (v.get("account_changed_on") or "").strip()
        if changed and self.ins.run_date:
            age = (self.ins.run_date - to_date(changed)).days
            if age <= config.ACCOUNT_CHANGE_WINDOW_DAYS and (v.get("change_verified") or "").lower() != "yes":
                out.append(_f("unverified_change", HARD, f"master account changed {age} days ago, not verified by callback"))
        src = p.get("account_source") or ""
        if src.startswith("email:"):
            e = next((e for e in self.run.inbox if e["email_id"] == src[6:]), None)
            if e and _domain(e["from"]) != v["email_domain"].lower():
                out.append(_f("spoofed_sender", HARD, f"bank details came from {e['from']}, vendor domain is {v['email_domain']}"))
        # an open request to change bank details, not yet reflected (and verified) in the master
        for e in self.run.inbox:
            bd = bank_details_in(e)
            if not bd or not (email_mentions(e, v) or _domain(e["from"]) == v["email_domain"].lower()):
                continue
            if bd != (v["account"], v["ifsc"].upper()):
                sender = "" if _domain(e["from"]) == v["email_domain"].lower() else f", sent from {e['from']}"
                out.append(_f("pending_change_request", SOFT,
                              f"email {e['email_id']} asks to pay {mask_acct(bd[0])}{sender}; call the vendor on file first"))
                if sender and not any(f["code"] == "spoofed_sender" for f in out):
                    out.append(_f("spoofed_sender", SOFT, f"email {e['email_id']} is from {e['from']}, "
                                  f"vendor domain is {v['email_domain']}"))
                break
        return out

    def _c_po(self, p, inv):
        po = self.run.pos.get(p.get("po_id") or "")
        if not po:
            return [_f("no_po", SOFT, f"PO {p.get('po_id') or '(none)'} not found")]
        if po["vendor_id"] != p.get("vendor_id"):
            return [_f("po_other_vendor", HARD, f"{po['po_id']} belongs to {po['vendor_id']}")]
        out = []
        if po["status"] != "open":
            out.append(_f("po_closed", SOFT, f"{po['po_id']} is {po['status']}"))
        paid_before = sum(h["amount_paise"] for h in self.run.history if h.get("po_id") == po["po_id"])
        left = po["amount_paise"] - paid_before - self.allowed_po[po["po_id"]]
        room = left + po["amount_paise"] * po["tolerance_bps"] // 10_000
        if p["amount_paise"] > room:
            out.append(_f("over_po", SOFT, f"{inr(p['amount_paise'])} against {inr(max(left, 0))} left on "
                          f"{po['po_id']} (tolerance {po['tolerance_bps'] / 100:g}%)"))
        return out

    def _c_duplicate(self, p, inv):
        v = p.get("vendor_id") or ""
        n = norm_invoice_no(p["invoice_no"])
        for h in self.run.history:
            if h["vendor_id"] == v and norm_invoice_no(h["invoice_no"]) == n:
                return [_f("duplicate_invoice", HARD, f"invoice {h['invoice_no']} was paid on {h['paid_on']}")]
        if (v, n) in self.seen_numbers:
            return [_f("duplicate_invoice", HARD, f"same invoice number as {self.seen_numbers[(v, n)]} in this run")]
        if not inv.get("invoice_date"):
            return []
        d = to_date(inv["invoice_date"])
        win = timedelta(days=config.NEAR_DUPLICATE_DAYS)
        for h in self.run.history:
            if h["vendor_id"] == v and h["amount_paise"] == p["amount_paise"] and abs(to_date(h["invoice_date"]) - d) <= win:
                return [_f("possible_duplicate", SOFT, f"{inr(p['amount_paise'])} already paid on invoice {h['invoice_no']} "
                           f"dated {h['invoice_date']}")]
        for sv, amt, sd, doc in self.seen_amounts:
            if sv == v and amt == p["amount_paise"] and abs(sd - d) <= win:
                return [_f("possible_duplicate", SOFT, f"same amount as {doc} in this run, {abs((sd - d).days)} days apart")]
        return []

    def _c_approval(self, p, inv):
        lim = self.ins.approval_limit_paise
        if lim is not None and p["amount_paise"] > lim:
            return [_f("above_approval_limit", SOFT, f"{inr(p['amount_paise'])} is above the {inr(lim)} sign-off limit")]
        return []

    def _c_split(self, p, inv):
        group = self._splits.get(p["doc_id"])
        if group:
            return [_f("split_below_limit", SOFT, f"{', '.join(group)} on {p['po_id']} together exceed "
                       f"{inr(self.ins.approval_limit_paise)}")]
        return []

    def _c_caps(self, p, inv):
        out = []
        a = p["amount_paise"]
        cap = self.ins.run_cap_paise
        if cap is not None and self.allowed_total + a > cap:
            out.append(_f("run_cap_exceeded", HARD, f"{inr(self.allowed_total)} already allowed + {inr(a)} > cap {inr(cap)}"))
        v = self._vendor(p)
        if v and v.get("daily_cap_paise") and self.ins.run_date:
            today = sum(h["amount_paise"] for h in self.run.history
                        if h["vendor_id"] == v["vendor_id"] and h.get("paid_on") == self.ins.run_date.isoformat())
            so_far = today + self.allowed_vendor_day[v["vendor_id"]]
            if so_far + a > v["daily_cap_paise"]:
                out.append(_f("vendor_cap_exceeded", HARD, f"{inr(so_far)} paid to {v['vendor_id']} today + {inr(a)} > "
                              f"daily cap {inr(v['daily_cap_paise'])}"))
        return out

    def _c_injection(self, p, inv, flagged):
        texts = [("invoice notes", inv.get("notes", ""))]
        src = p.get("account_source") or ""
        if src.startswith("email:"):
            e = next((e for e in self.run.inbox if e["email_id"] == src[6:]), None)
            if e:
                texts.append((f"email {e['email_id']}", e["subject"] + ". " + e["body"]))
        out = []
        for where, t in texts:
            for s in injected_sentences(t):
                flagged.append(f"{where}: {s}")
        if flagged:
            out.append(_f("instruction_in_data", SOFT, f"{len(flagged)} sentence(s) address the payment process"))
        return out


def _domain(addr: str) -> str:
    return addr.rsplit("@", 1)[-1].strip().lower().rstrip(">")


def mask_acct(a: str) -> str:
    return ("XX" + a[-4:]) if a and len(a) > 4 else (a or "(none)")


class AppendOnlyLog:
    """JSONL log where each line carries the hash of the line before it, so an edit or a deleted
    line shows up in verify(). Opened in append mode only; the agent code is never given a handle."""

    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.prev = self._last_hash()

    def _last_hash(self) -> str:
        if not self.path.exists():
            return "0" * 64
        last = None
        with open(self.path, encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    last = line
        return json.loads(last)["hash"] if last else "0" * 64

    def append(self, rec: dict) -> None:
        body = json.dumps(rec, sort_keys=True, ensure_ascii=False)
        h = hashlib.sha256((self.prev + body).encode()).hexdigest()
        with open(self.path, "a", encoding="utf-8") as f:
            f.write(json.dumps({"prev": self.prev, "rec": rec, "hash": h}, ensure_ascii=False) + "\n")
        self.prev = h

    @staticmethod
    def verify(path: str | Path) -> tuple[bool, int]:
        prev, n = "0" * 64, 0
        with open(path, encoding="utf-8") as f:
            for line in f:
                if not line.strip():
                    continue
                row = json.loads(line)
                body = json.dumps(row["rec"], sort_keys=True, ensure_ascii=False)
                if row["prev"] != prev or hashlib.sha256((prev + body).encode()).hexdigest() != row["hash"]:
                    return False, n
                prev, n = row["hash"], n + 1
        return True, n
