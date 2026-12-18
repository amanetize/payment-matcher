"""Parsing cell text into amounts (integer paise) and dates, with no guessing about meaning."""

from __future__ import annotations

import re
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation

MONTHS = {m: i + 1 for i, m in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"])}
DATE_ORDERS = ("ymd", "dmy", "mdy")
_SUFFIX = re.compile(r"\s*(CR|DR|C|D)\.?$", re.I)


def parse_amount(s: str) -> int | None:
    """'1,23,456.78' -> 12345678. '(100.00)' and '-100' are negative. Empty or non-numeric -> None."""
    t = (s or "").strip().replace("\u20b9", "").replace("INR", "").replace("Rs.", "").replace("Rs", "")
    t = t.replace(",", "").replace(" ", "")
    if not t or t in ("-", "--"):
        return None
    neg = t.startswith("(") and t.endswith(")")
    t = t.strip("()")
    try:
        v = Decimal(t)
    except InvalidOperation:
        return None
    if not v.is_finite():
        return None
    p = int((v * 100).to_integral_value())
    return -p if neg else p


def parse_amount_suffix(s: str) -> tuple[int, str] | None:
    """'12,345.00 Cr' -> (1234500, 'CR'). Needs the suffix."""
    m = _SUFFIX.search((s or "").strip())
    if not m:
        return None
    v = parse_amount(s[: m.start()])
    if v is None:
        return None
    return v, "CR" if m.group(1).upper().startswith("C") else "DR"


def drcr(s: str) -> str | None:
    t = (s or "").strip().upper().rstrip(".")
    if t in ("CR", "C", "CREDIT", "DEP", "DEPOSIT"):
        return "CR"
    if t in ("DR", "D", "DEBIT", "WDL", "WITHDRAWAL"):
        return "DR"
    return None


def _year(y: str) -> int:
    n = int(y)
    return n + 2000 if n < 100 else n


def parse_date(s: str, order: str) -> date | None:
    """order is 'ymd', 'dmy' or 'mdy'; month names and Excel serial numbers work in every order."""
    t = (s or "").strip()
    if not t:
        return None
    t = re.sub(r"[T ]\d{1,2}:\d{2}(:\d{2})?(\s*[AP]M)?$", "", t, flags=re.I).strip()
    if re.fullmatch(r"\d{5}(\.0+)?", t):  # Excel serial
        n = int(float(t))
        if 20000 <= n <= 80000:
            return date(1899, 12, 30) + timedelta(days=n)
        return None
    m = re.fullmatch(r"(\d{1,2})[-/. ]([A-Za-z]{3,9})[-/. ,]*(\d{2,4})", t)
    if m and m.group(2)[:3].lower() in MONTHS:
        try:
            return date(_year(m.group(3)), MONTHS[m.group(2)[:3].lower()], int(m.group(1)))
        except ValueError:
            return None
    m = re.fullmatch(r"([A-Za-z]{3,9})[-/. ](\d{1,2}),?[-/. ](\d{2,4})", t)
    if m and m.group(1)[:3].lower() in MONTHS:
        try:
            return date(_year(m.group(3)), MONTHS[m.group(1)[:3].lower()], int(m.group(2)))
        except ValueError:
            return None
    m = re.fullmatch(r"(\d{1,4})[-/.](\d{1,2})[-/.](\d{1,4})", t)
    if not m:
        m8 = re.fullmatch(r"(\d{4})(\d{2})(\d{2})", t)
        if m8 and order == "ymd":
            try:
                return date(int(m8.group(1)), int(m8.group(2)), int(m8.group(3)))
            except ValueError:
                return None
        return None
    a, b, c = m.groups()
    try:
        if len(a) == 4:
            return date(int(a), int(b), int(c))  # year first is unambiguous
        if order == "dmy":
            return date(_year(c), int(b), int(a))
        if order == "mdy":
            return date(_year(c), int(a), int(b))
    except ValueError:
        return None
    return None


def is_date(s: str) -> bool:
    return any(parse_date(s, o) for o in DATE_ORDERS)


def is_amount(s: str) -> bool:
    return parse_amount(s) is not None or parse_amount_suffix(s) is not None


def date_order_candidates(values: list[str]) -> list[str]:
    """Orders under which every non-empty value parses."""
    vals = [v for v in values if v.strip()]
    return [o for o in DATE_ORDERS if vals and all(parse_date(v, o) for v in vals)]
