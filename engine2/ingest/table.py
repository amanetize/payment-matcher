"""Find the table in an uploaded file: read rows, find the header row, keep title rows for checks."""

from __future__ import annotations

import csv
import hashlib
import io
import re
from dataclasses import dataclass, field

from .parse import is_amount, is_date
from .xlsx import read_xlsx

MAX_ROWS = 20_000


@dataclass
class Table:
    header: list[str]
    rows: list[list[str]]                       # data rows, same width as header
    title: list[list[str]] = field(default_factory=list)   # rows above the header
    header_row: int = 0
    fingerprint: str = ""


def read_rows(name: str, data: bytes | str) -> list[list[str]]:
    if isinstance(data, bytes) and (name.lower().endswith((".xlsx", ".xlsm")) or data[:2] == b"PK"):
        rows = read_xlsx(data)
    else:
        text = data if isinstance(data, str) else _decode(data)
        text = text.lstrip("\ufeff")
        sample = "\n".join(text.splitlines()[:30])
        delim = max([",", ";", "\t", "|"], key=lambda d: sample.count(d))
        rows = list(csv.reader(io.StringIO(text), delimiter=delim))
    if len(rows) > MAX_ROWS:
        raise ValueError(f"file has {len(rows)} rows; the limit is {MAX_ROWS}")
    return [[(c or "").strip() for c in r] for r in rows]


def _decode(b: bytes) -> str:
    for enc in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            return b.decode(enc)
        except UnicodeDecodeError:
            continue
    return b.decode("latin-1", errors="replace")


def _label_like(c: str) -> bool:
    return bool(c) and not is_amount(c) and not is_date(c) and sum(ch.isalpha() for ch in c) >= 2 and len(c) <= 40


def _data_like(r: list[str]) -> bool:
    return any(is_date(c) for c in r) and sum(is_amount(c) for c in r) >= 1


def find_header(rows: list[list[str]]) -> int | None:
    """First row (within the first 30) that reads like column labels, followed by rows of dates and amounts."""
    for i, r in enumerate(rows[:30]):
        labels = sum(_label_like(c) for c in r)
        if labels < 2 or labels < 0.6 * sum(1 for c in r if c):
            continue
        nxt = [x for x in rows[i + 1: i + 8] if any(x)]
        if nxt and sum(_data_like(x) for x in nxt) >= min(3, len(nxt)):
            return i
    return None


def norm_label(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", s.lower()).strip()


def fingerprint(header: list[str]) -> str:
    raw = "|".join(norm_label(h) for h in header)
    return hashlib.sha256(raw.encode()).hexdigest()[:16]


def find_table(name: str, data: bytes | str) -> Table:
    rows = read_rows(name, data)
    h = find_header(rows)
    if h is None:
        raise ValueError("Could not find a header row followed by rows with dates and amounts.")
    header = rows[h]
    # drop empty columns at the right end of the header
    while header and not header[-1]:
        header = header[:-1]
    width = len(header)
    body = []
    for r in rows[h + 1:]:
        if not any(r):
            continue
        body.append((r + [""] * width)[:width])
    return Table(header=header, rows=body, title=[r for r in rows[:h] if any(r)], header_row=h,
                 fingerprint=fingerprint(header))
