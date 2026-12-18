"""Minimal .xlsx reading (and writing, for tests) with the standard library.

An .xlsx file is a zip of XML parts. Reading takes the first worksheet: shared strings, inline strings,
numbers and booleans. Dates stay as Excel serial numbers; the date parser understands them. Formulas
give their cached value. Enough for bank and accounting exports; not a general spreadsheet reader.
"""

from __future__ import annotations

import io
import re
import zipfile
from xml.etree import ElementTree as ET

NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main",
      "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
      "rel": "http://schemas.openxmlformats.org/package/2006/relationships"}
MAX_CELLS = 2_000_000


def _col(ref: str) -> int:
    n = 0
    for ch in re.match(r"[A-Z]+", ref).group(0):
        n = n * 26 + ord(ch) - 64
    return n - 1


def _num(v: str) -> str:
    try:
        f = float(v)
    except ValueError:
        return v
    return str(int(f)) if f.is_integer() and abs(f) < 1e15 else repr(f)


def read_xlsx(data: bytes) -> list[list[str]]:
    z = zipfile.ZipFile(io.BytesIO(data))
    names = set(z.namelist())
    shared: list[str] = []
    if "xl/sharedStrings.xml" in names:
        root = ET.fromstring(z.read("xl/sharedStrings.xml"))
        for si in root.findall("m:si", NS):
            shared.append("".join(t.text or "" for t in si.iter(f"{{{NS['m']}}}t")))
    sheet = "xl/worksheets/sheet1.xml"
    if "xl/workbook.xml" in names and "xl/_rels/workbook.xml.rels" in names:
        wb = ET.fromstring(z.read("xl/workbook.xml"))
        first = wb.find("m:sheets/m:sheet", NS)
        rels = ET.fromstring(z.read("xl/_rels/workbook.xml.rels"))
        if first is not None:
            rid = first.get(f"{{{NS['r']}}}id")
            for rel in rels.findall("rel:Relationship", NS):
                if rel.get("Id") == rid:
                    target = rel.get("Target").lstrip("/")
                    sheet = target if target.startswith("xl/") else "xl/" + target
    root = ET.fromstring(z.read(sheet))
    rows: list[list[str]] = []
    cells = 0
    for row in root.iter(f"{{{NS['m']}}}row"):
        vals: dict[int, str] = {}
        for c in row.findall("m:c", NS):
            cells += 1
            if cells > MAX_CELLS:
                raise ValueError("spreadsheet too large")
            t = c.get("t")
            v = c.find("m:v", NS)
            if t == "s" and v is not None:
                text = shared[int(v.text)]
            elif t == "inlineStr":
                text = "".join(x.text or "" for x in c.iter(f"{{{NS['m']}}}t"))
            elif v is not None and v.text is not None:
                text = v.text if t in ("str", "e") else ("TRUE" if t == "b" and v.text == "1" else
                                                       "FALSE" if t == "b" else _num(v.text))
            else:
                text = ""
            vals[_col(c.get("r"))] = text.strip()
        width = max(vals) + 1 if vals else 0
        rows.append([vals.get(i, "") for i in range(width)])
    return rows


def write_xlsx(rows: list[list[str]]) -> bytes:
    """Inline-string workbook, one sheet. For tests and sample files."""
    def esc(s: str) -> str:
        return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

    def ref(i: int, j: int) -> str:
        s, j = "", j + 1
        while j:
            j, r = divmod(j - 1, 26)
            s = chr(65 + r) + s
        return f"{s}{i + 1}"

    body = "".join(
        f'<row r="{i + 1}">' + "".join(
            (f'<c r="{ref(i, j)}"><v>{v}</v></c>' if re.fullmatch(r"-?\d+(\.\d+)?", v) and not v.startswith("0")
             else f'<c r="{ref(i, j)}" t="inlineStr"><is><t>{esc(v)}</t></is></c>')
            for j, v in enumerate(r) if v != "") + "</row>"
        for i, r in enumerate(rows))
    parts = {
        "[Content_Types].xml": '<?xml version="1.0" encoding="UTF-8"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/><Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/></Types>',
        "_rels/.rels": '<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>',
        "xl/workbook.xml": '<?xml version="1.0" encoding="UTF-8"?><workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets><sheet name="Sheet1" sheetId="1" r:id="rId1"/></sheets></workbook>',
        "xl/_rels/workbook.xml.rels": '<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/></Relationships>',
        "xl/worksheets/sheet1.xml": f'<?xml version="1.0" encoding="UTF-8"?><worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>{body}</sheetData></worksheet>',
    }
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for name, xml in parts.items():
            z.writestr(name, xml)
    return buf.getvalue()
