"""Stage 0: normalize amounts, dates, narrations and names."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal, ROUND_HALF_UP
from difflib import SequenceMatcher

from . import config


def to_paise(value) -> int:
    """Rupee amount (str, int, float, Decimal) to integer paise. Strips commas and currency marks."""
    if isinstance(value, int):
        return value * 100
    s = str(value).strip().replace(",", "").replace("₹", "").replace("INR", "").replace("Rs.", "").strip()
    if not s:
        raise ValueError("empty amount")
    return int((Decimal(s) * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def paise_to_str(p: int) -> str:
    sign = "-" if p < 0 else ""
    p = abs(p)
    return f"{sign}{p // 100}.{p % 100:02d}"


_DATE_FORMATS = ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%d-%b-%Y", "%d %b %Y", "%Y/%m/%d")


def to_date(value) -> date:
    if isinstance(value, date):
        return value
    s = str(value).strip()
    for fmt in _DATE_FORMATS:
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            pass
    raise ValueError(f"unrecognized date: {value!r}")


_CHANNELS = ("UPI", "NEFT", "IMPS", "RTGS", "CHQ", "CLG", "ACH")
_REF_RE = re.compile(r"\b(?:INVOICE|INV|BILL)[\s\-#:./]*((?:\d{2,7}(?:\s*(?:,|&|AND|\s)\s*)?)+)", re.I)
_SKIP_TOKENS = {"P2A", "P2M", "PAYMENT", "PAY", "TRF", "TRANSFER", "FROM", "TO", "BY", "NA", "UPI", "NEFT",
                "IMPS", "RTGS", "CR", "INB", "MOB", "OK"}
# A title alone ('NEFT/SBIN.../Mr' once the bank cut the name off) is not a payer.
_TITLES = {"MR", "MRS", "MS", "M S", "SMT", "SHRI", "DR", "KUM"}
_NON_INVOICE_RE = [re.compile(p) for p in config.NON_INVOICE_PATTERNS]
# 'IMPS 818515314153 FROM AS', 'TRF FROM  SONU MOBILE', 'TRF FRM 409000362497': payer follows FROM.
_FROM_RE = re.compile(r"^(?:IMPS\b.*?|TRF)\s+(?:FROM|FRM)\b[\s,]*(.*)$")
# 'CHQ DEP/582561/OWDEL1/SBI': cheque number, clearing house, drawee bank; any payer text comes after.
_CHQ_DEP_RE = re.compile(r"^CHQ DEP/[^/]*/[^/]*/[^/]*/?(.*)$")


@dataclass
class Narration:
    raw: str
    channel: str
    payer: str
    refs: list[str] = field(default_factory=list)  # digit strings of invoice references
    non_invoice: bool = False


def parse_narration(raw: str) -> Narration:
    text = (raw or "").strip()
    upper = text.upper()
    channel = next((c for c in _CHANNELS if upper.startswith(c)), "OTHER")

    refs: list[str] = []
    for m in _REF_RE.finditer(upper):
        refs.extend(re.findall(r"\d{2,7}", m.group(1)))
    stripped = _REF_RE.sub(" ", upper)

    non_invoice = (any(k in upper for k in config.NON_INVOICE_KEYWORDS)
                   or any(p.search(upper) for p in _NON_INVOICE_RE)) and not refs

    payer = ""
    m_from = _FROM_RE.match(stripped.strip())
    m_chq = _CHQ_DEP_RE.match(stripped.strip())
    if m_from or m_chq:
        rest = (m_from or m_chq).group(1)
        words = [w for w in re.split(r"[\s/,]+", rest) if w and not any(ch.isdigit() for ch in w)]
        cand = " ".join(words)
        if sum(ch.isalpha() for ch in cand) >= 2 and cand not in _TITLES:
            payer = cand
        return Narration(raw=text, channel=channel, payer=payer, refs=refs, non_invoice=non_invoice)
    tokens = [t.strip() for t in re.split(r"[/\-|]", stripped)]
    for t in tokens[1:] if channel != "OTHER" else tokens:
        if not t or "@" in t:
            continue
        if t in _SKIP_TOKENS or t in _CHANNELS or t in _TITLES:
            continue
        letters = sum(ch.isalpha() for ch in t)
        digits = sum(ch.isdigit() for ch in t)
        if letters < 2 or digits >= 3:  # ids, utr numbers, masked accounts
            continue
        if re.fullmatch(r"[A-Z]{4}0?[A-Z0-9]{0,7}", t) and digits:  # IFSC-like codes
            continue
        payer = t
        break
    return Narration(raw=text, channel=channel, payer=payer, refs=refs, non_invoice=non_invoice)


def clean_name(name: str) -> str:
    s = re.sub(r"[^a-z0-9 ]+", " ", (name or "").lower())
    return re.sub(r"\s+", " ", s).strip()


def core_name(name: str) -> str:
    toks = [t for t in clean_name(name).split() if t not in config.NAME_SUFFIXES]
    return " ".join(toks)


_TITLE_WORDS = {"ms", "mr", "mrs", "smt", "shri", "dr"}


def _abbrev_score(payer_toks: list[str], cust_toks: list[str]) -> float:
    """Payer tokens matched in order as prefixes of customer tokens ('sharma t' vs 'sharma traders')."""
    if not payer_toks or not cust_toks:
        return 0.0
    i = 0
    matched = 0
    for pt in payer_toks:
        while i < len(cust_toks) and not cust_toks[i].startswith(pt):
            i += 1
        if i == len(cust_toks):
            return 0.0
        matched += 1
        i += 1
    # every payer token matched; first token must be a real word, not one letter
    if len(payer_toks[0]) < 3:
        return 0.0
    coverage = min(1.0, len(payer_toks) / len(cust_toks))
    return 0.80 + 0.15 * coverage


def name_score(payer: str, customer: str) -> float:
    """Similarity in [0, 1] between a bank payer string and a customer name."""
    p, c = clean_name(payer), clean_name(customer)
    if not p or not c:
        return 0.0
    if p == c or p.replace(" ", "") == c.replace(" ", ""):
        return 1.0
    pc, cc = core_name(p), core_name(c)
    s_core = SequenceMatcher(None, pc, cc).ratio() if pc and cc else 0.0
    s_full = SequenceMatcher(None, p.replace(" ", ""), c.replace(" ", "")).ratio()
    # a leading title ('ms kapoor', 'm s joshi') says nothing about which customer it is
    ptoks = p.split()
    while len(ptoks) > 1 and (ptoks[0] in _TITLE_WORDS or (ptoks[0] == "m" and ptoks[1] == "s")):
        ptoks = ptoks[2:] if ptoks[0] == "m" else ptoks[1:]
    s_abbr = _abbrev_score(ptoks, c.split())
    # bank cut a name written without spaces ('dasprin' for 'das printers'): a prefix of the joined name
    if len(ptoks) == 1 and len(ptoks[0]) >= 6 and c.replace(" ", "").startswith(ptoks[0]) and " " in c:
        s_abbr = max(s_abbr, 0.80 + 0.15 * min(1.0, len(ptoks[0]) / len(c.replace(" ", ""))))
    if len(p.split()) > 1 and len(p.split()[-1]) == 1:
        # abbreviated payer ('sharma e'): the initial must fit, so fuzzy ratios alone cannot carry it
        return round(s_abbr if s_abbr else min(max(s_core, s_full), 0.6), 4)
    if pc and pc == cc:
        # same core name ('patel traders' vs 'patel enterprises'): close but not identical
        s_core = 0.88
    return round(max(s_core, s_full, s_abbr), 4)


def inr(paise: int) -> str:
    """Rupees for reasons shown to people: Indian digit grouping, paise only when not whole. 5450000 -> '₹54,500'."""
    neg, paise = paise < 0, abs(int(paise))
    rupees, ps = divmod(paise, 100)
    d = str(rupees)
    if len(d) > 3:
        head = d[:-3]
        groups = []
        while len(head) > 2:
            groups.insert(0, head[-2:])
            head = head[:-2]
        if head:
            groups.insert(0, head)
        d = ",".join(groups) + "," + d[-3:]
    out = f"₹{d}" + (f".{ps:02d}" if ps else "")
    return f"-{out}" if neg else out
