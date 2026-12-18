"""Reader v2: what a bank line says about who paid.

On top of v1's parser (engine.normalize.parse_narration, unchanged) it reads:
  - the UPI ID's local part, even when the bank cut the line ('pateltrade@' -> 'pateltrade')
  - the last 4 account digits when the line shows them ('XXXXXX7892')
  - 'FT <reference> <payer>' fund-transfer lines, seen in real statements
  - with a model (T1) only when code finds no payer: the payer span, which must appear in the line itself
Model answers are cached by the line's shape (letter and digit runs), so a repeated layout costs one call.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from engine.llm import LLMUnavailable, mask
from dataclasses import replace

from engine.normalize import Narration, parse_narration

from ..harness.contracts import Contract

_VPA = re.compile(r"([A-Za-z0-9._\-]{3,})@([A-Za-z]*)")
_LAST4 = re.compile(r"X{2,}(\d{4})\b", re.I)
_FT = re.compile(r"^FT\s+[A-Z0-9]{8,}\s+([A-Z][A-Z .&]{1,40})$")
_HONORIFIC = re.compile(r"^(M\s*/?\s*S|MS|MR|MRS|SMT|SHRI|DR)\b\.?\s*")
# Non-invoice credits seen in real train lines that v1 does not flag: cash pickup services, card acquiring.
_NON_INVOICE_V2 = re.compile(r"CASH\s*PICK|CSH\s*PKP|\bPICKUP\b|MSTR\s*ACQ|MASTRACQ|\bACQ\s*DOM\b")

READ_CONTRACT = Contract(name="read_payer", version="v1", enforce=True,
                         schema={"type": "object", "required": ["payer"],
                                 "properties": {"payer": {"type": ["string", "null"]}}})
READ_SYSTEM = ("You read Indian bank statement lines. Return only the part of the line that names who sent the money, "
               "copied exactly as it appears, or null if no sender is named. Never expand abbreviations or guess. "
               "Reply with one JSON object only.")


@dataclass
class Reading:
    narr: Narration          # v1's reading, unchanged
    payer: str               # payer text used from here on (upper case)
    vpa: str                 # UPI ID local part, lower case, '' if none
    last4: str               # last 4 account digits shown, '' if none
    source: str              # "regex", "regex+ft", "T1", "cache", "none"


def pattern(raw: str) -> str:
    return re.sub(r"\d", "#", raw.upper()).strip()


def layout_key(raw: str) -> str:
    """Cache key: the line's shape (letter runs, digit runs, separators), so lines that differ only in the
    payer and the numbers share one model answer. The stored template then checks the words around the payer."""
    return re.sub(r"[A-Z]+", "A", re.sub(r"\d+", "#", raw.upper())).strip()


def strip_honorific(p: str) -> str:
    return _HONORIFIC.sub("", p.upper()).strip()


def read(raw: str, router=None, cache: dict | None = None, payment_id: str | None = None) -> Reading:
    narr = parse_narration(raw)
    text = (raw or "").strip()
    if not narr.non_invoice and not narr.refs and _NON_INVOICE_V2.search(text.upper()):
        narr = replace(narr, non_invoice=True, payer="")
    elif narr.payer and any(c.isdigit() for c in narr.payer):
        narr = replace(narr, payer="")  # a code or a whole line with numbers in it, not a name
    m = _VPA.search(text)
    vpa = re.sub(r"[^a-z0-9]", "", m.group(1).lower()) if m else ""
    if not vpa and narr.channel == "UPI":
        # 'UPI/<ref>/<payer>/<upi id>...': the bank may cut the line before the '@'. Lower case marks an id.
        parts = text.split("/")
        if len(parts) >= 4 and re.fullmatch(r"[a-z0-9._\-]{5,}", parts[3]):
            vpa = re.sub(r"[^a-z0-9]", "", parts[3])
    m4 = _LAST4.search(text)
    last4 = m4.group(1) if m4 else ""
    payer, source = narr.payer, "regex" if narr.payer else "none"
    if not payer:
        mf = _FT.match(text.upper())
        if mf:
            payer, source = mf.group(1).strip(), "regex+ft"
    if not payer and not narr.non_invoice and router is not None and router.available("T1"):
        key = layout_key(text)
        if cache is not None and key in cache:
            payer, source = _apply_cached(cache[key], text), "cache"
        else:
            got = _ask(text, router, payment_id)
            if cache is not None:
                cache[key] = _template(got, text) if got else None
            if got:
                payer, source = got, "T1"
    return Reading(narr=narr, payer=(payer or "").upper(), vpa=vpa, last4=last4, source=source if payer else source)


def _ask(text: str, router, payment_id) -> str | None:
    masked = mask(text)
    try:
        ans = router.call("T1", READ_CONTRACT, READ_SYSTEM, f"Bank line: {masked}\n" + 'Reply as {"payer": "..." or null}',
                          max_tokens=120, payment_id=payment_id)
    except LLMUnavailable:
        return None
    p = (ans.get("payer") or "").strip()
    # grounding: the payer must be letters copied from the line itself, not a name the model knows
    if not p or sum(c.isalpha() for c in p) < 2 or p.upper() not in masked.upper() or any(c.isdigit() for c in p):
        return None
    return p


def _template(payer: str, text: str) -> dict:
    """Where the payer sat in the line, so lines with the same pattern can be read without a call."""
    i = text.upper().find(payer.upper())
    return {"before": pattern(text[:i])[-12:], "after": pattern(text[i + len(payer):])[:12]}


def _apply_cached(tpl: dict | None, text: str) -> str:
    if not tpl:
        return ""
    pat = pattern(text)
    i = pat.find(tpl["before"]) if tpl["before"] else 0
    if i < 0:
        return ""
    start = i + len(tpl["before"])
    end = pat.find(tpl["after"], start) if tpl["after"] else len(pat)
    if end < 0:
        return ""
    cand = text[start:end].strip(" /-")
    return cand if sum(c.isalpha() for c in cand) >= 2 and not any(c.isdigit() for c in cand) else ""
