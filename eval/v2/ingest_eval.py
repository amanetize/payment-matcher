"""Phase 3 gate: does ingest read every layout right, with no person, and catch wrong mappings?

  python -m eval.v2.ingest_eval --split val
  python -m eval.v2.ingest_eval --split val --real-kaggle /path/to/bank.csv

Per ledger (generator v2): the statement and the invoice export in their file layout, and the
statement again as .xlsx. Scored against layouts/layout.json:
  mapped with no person   status "mapped" (statements: an arithmetic check passed)
  roles right             mapped roles equal the true roles
  rows right              credits read equal the canonical bank.csv (date, narration, amount, in order)
  matching unchanged      engine2 on the ingested rows gives the same statuses and allocations
Broken mappings: from each true statement mapping, swap the money columns, flip day and month, and
shift every role by one column; each must be refused (not "strong"). Real families are scored separately.
No model calls (code mapping only). Writes eval/results/v2_ingest_<split>.json and .md.
"""

from __future__ import annotations

import argparse
import csv
import json
from collections import defaultdict
from datetime import datetime, timezone

from engine2 import run, strip_trace
from engine2.ingest import bank_rows, find_table, ingest, invoice_rows, write_xlsx
from engine2.ingest import table as table_mod
from engine2.ingest.mapping import Mapping
from engine2.ingest.validate import check_statement
from eval.gen2 import DATA_DIR, PROFILES
from eval.run_eval import RESULTS_DIR, read_csv
from eval.splits import SYNTH_V2, guard

MONEY_SWAPS = [("credit", "debit"), ("signed_amount", "balance"), ("amount", "balance"),
               ("amount_with_suffix", "balance_with_suffix")]


def breaks(roles: list[str], date_fmt: str) -> list[tuple[str, Mapping]]:
    out = []
    for a, b in MONEY_SWAPS:
        if a in roles and b in roles:
            r = [b if x == a else a if x == b else x for x in roles]
            out.append(("swap " + a + "/" + b, Mapping("statement", r, "broken")))
            break
    if date_fmt in ("dmy", "mdy"):
        out.append(("flip day and month", Mapping("statement", list(roles), "broken",
                                                  date_order="mdy" if date_fmt == "dmy" else "dmy")))
    out.append(("shift roles by one column", Mapping("statement", roles[-1:] + roles[:-1], "broken")))
    return out


def key(rows):
    return [(r["date"], r["narration"], r["amount"]) for r in rows]


def outcome(results):
    return [(r["payment_id"], r["status"], sorted((a["invoice_id"], a["amount"]) for a in r["allocations"]))
            for r in results]


def run_split(split: str) -> dict:
    per_layout = defaultdict(lambda: defaultdict(int))
    inv_layout = defaultdict(lambda: defaultdict(int))
    broken = defaultdict(lambda: {"tried": 0, "refused": 0, "corrected": 0, "accepted_wrong": 0})
    misses = []
    for prof in PROFILES:
        for s in SYNTH_V2[split]:
            d = DATA_DIR / f"{prof}_seed{s}"
            lay = json.load(open(d / "layouts" / "layout.json"))
            st, iv = lay["statement"], lay["invoices"]
            truth_roles = list(st["columns"].values())
            canon_bank, canon_inv = read_csv(d / "bank.csv"), read_csv(d / "invoices.csv")
            raw = (d / "layouts" / "statement.csv").read_bytes()
            L = per_layout[st["layout"]]
            L["files"] += 1
            L["has_balance"] = int(st["has_balance"])
            ing = ingest("statement.csv", raw, "statement")
            ok = ing.status == "mapped"
            L["mapped_no_person"] += ok
            L["roles_right"] += ing.mapping.roles == truth_roles
            L["rows_right"] += ok and key(bank_rows(ing)) == key(canon_bank)
            if not ok:
                misses.append({"ledger": d.name, "layout": st["layout"], "problems": ing.checked.problems})
            # the same statement as .xlsx
            with open(d / "layouts" / "statement.csv", newline="") as f:
                x = ingest("statement.xlsx", write_xlsx(list(csv.reader(f))), "statement")
            L["xlsx_rows_right"] += x.status == "mapped" and key(bank_rows(x)) == key(canon_bank)
            # invoices
            I = inv_layout[iv["layout"]]
            I["files"] += 1
            ii = ingest("invoices.csv", (d / "layouts" / "invoices.csv").read_bytes(), "invoices")
            I["mapped_no_person"] += ii.status == "mapped"
            I["rows_right"] += ii.status == "mapped" and [(r["invoice_id"], r["invoice_date"], r["amount"]) for r in invoice_rows(ii)] == \
                [(r["invoice_id"], r["invoice_date"], r["amount"]) for r in canon_inv]
            # matching unchanged on the ingested rows
            if ok and ii.status == "mapped":
                a = outcome(strip_trace(run(invoice_rows(ii), bank_rows(ing))["results"]))
                b = outcome(strip_trace(run(canon_inv, canon_bank)["results"]))
                L["matching_same"] += a == b
            # broken mappings
            t = find_table("statement.csv", raw)
            for name, m in breaks(truth_roles, st["date_format"]):
                c = check_statement(t, m)
                broken[name]["tried"] += 1
                if c.strength != "strong":
                    broken[name]["refused"] += 1
                else:
                    # accepted: fine only if code overrode the wrong part and read exactly the true credits
                    probe = type("P", (), {"checked": c, "mapping": m, "table": t})
                    right = key(bank_rows(probe)) == key(canon_bank)
                    broken[name]["corrected" if right else "accepted_wrong"] += 1
    files = sum(v["files"] for v in per_layout.values())
    with_bal = [v for v in per_layout.values() if v["has_balance"]]
    no_bal = [v for v in per_layout.values() if not v["has_balance"]]
    agg = lambda vs, k: sum(v[k] for v in vs)
    return {
        "split": split, "statement_files": files,
        "mapped_no_person": agg(per_layout.values(), "mapped_no_person"),
        "with_balance_column": {"files": agg(with_bal, "files"), "mapped_no_person": agg(with_bal, "mapped_no_person")},
        "without_balance_column": {"files": agg(no_bal, "files"), "mapped_no_person": agg(no_bal, "mapped_no_person")},
        "roles_right": agg(per_layout.values(), "roles_right"), "rows_right": agg(per_layout.values(), "rows_right"),
        "xlsx_rows_right": agg(per_layout.values(), "xlsx_rows_right"),
        "matching_same": agg(per_layout.values(), "matching_same"),
        "per_layout": {k: dict(v) for k, v in sorted(per_layout.items())},
        "invoices": {k: dict(v) for k, v in sorted(inv_layout.items())},
        "broken_mappings": {k: dict(v) for k, v in broken.items()},
        "wrong_mappings_accepted": sum(v["accepted_wrong"] for v in broken.values()),
        "broken_tried": sum(v["tried"] for v in broken.values()),
        "misses": misses[:20],
    }


def real_kaggle(path: str) -> dict:
    lab = json.load(open(RESULTS_DIR.parent / "real" / "layout_labels.json"))["kaggle_indfor_2015_19"]
    table_mod.MAX_ROWS = 200_000
    with open(path, "rb") as f:
        ing = ingest("bank.csv", f.read(), "statement")
    t = ing.table
    broke = {}
    for name, m in breaks(list(lab["columns"].values()), "ymd"):
        broke[name] = check_statement(t, m).strength != "strong"
    return {"family": "kaggle_indfor_2015_19", "split": "train", "status": ing.status, "source": ing.mapping.source,
            "roles_right": ing.mapping.roles == list(lab["columns"].values()), "checks": ing.checked.checks,
            "broken_refused": broke}


def report(res: dict) -> str:
    s = res["synthetic"]
    pct = lambda a, b: f"{a}/{b} ({100 * a / b:.0f}%)" if b else "n/a"
    lines = [f"# Ingest evaluation, {s['split']} ledgers", "", f"Run {res['created']}. Code mapping only (no model).", "",
             "| | Result |", "|---|---|",
             f"| Statement files mapped with no person | {pct(s['mapped_no_person'], s['statement_files'])} |",
             f"| ... with a balance column | {pct(s['with_balance_column']['mapped_no_person'], s['with_balance_column']['files'])} |",
             f"| ... without a balance column | {pct(s['without_balance_column']['mapped_no_person'], s['without_balance_column']['files'])} |",
             f"| Roles equal the truth | {pct(s['roles_right'], s['statement_files'])} |",
             f"| Credits equal the canonical file | {pct(s['rows_right'], s['statement_files'])} |",
             f"| Same statement as .xlsx, credits equal | {pct(s['xlsx_rows_right'], s['statement_files'])} |",
             f"| Matching unchanged on ingested files | {pct(s['matching_same'], s['statement_files'])} |", "",
             f"Deliberately broken mappings: {s['broken_tried']} tried, **{s['wrong_mappings_accepted']} wrong ones accepted**. "
             "Refused = not accepted without a person; corrected = accepted because code overrode the wrong part "
             "(for example an impossible date order) and read exactly the true credits.", ""]
    for k, v in s["broken_mappings"].items():
        lines.append(f"- {k}: {v['tried']} tried, {v['refused']} refused, {v['corrected']} corrected, "
                     f"{v['accepted_wrong']} accepted wrong")
    lines += ["", "Per statement layout:", "", "| Layout | Files | Mapped | Roles right | Credits right |", "|---|---|---|---|---|"]
    for k, v in s["per_layout"].items():
        lines.append(f"| {k} | {v['files']} | {v['mapped_no_person']} | {v['roles_right']} | {v['rows_right']} |")
    lines += ["", "Invoice exports:", ""]
    for k, v in s["invoices"].items():
        lines.append(f"- {k}: {v['mapped_no_person']}/{v['files']} mapped, {v['rows_right']} rows right")
    if res.get("real"):
        r = res["real"]
        lines += ["", f"Real family {r['family']} ({r['split']}): {r['status']} by {r['source']}, roles right {r['roles_right']}, "
                      f"running balance {r['checks'].get('running_balance')} on {r['checks'].get('rows')} rows; "
                      f"broken mappings refused {sum(r['broken_refused'].values())}/{len(r['broken_refused'])}."]
    return "\n".join(lines) + "\n"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", choices=["train", "val", "test"], default="val")
    ap.add_argument("--real-kaggle")
    ap.add_argument("--final-test", action="store_true")
    a = ap.parse_args()
    guard({a.split}, a.final_test, f"ingest_eval split {a.split}")
    res = {"created": datetime.now(timezone.utc).isoformat(timespec="seconds"), "synthetic": run_split(a.split)}
    if a.real_kaggle:
        res["real"] = real_kaggle(a.real_kaggle)
    RESULTS_DIR.mkdir(exist_ok=True)
    (RESULTS_DIR / f"v2_ingest_{a.split}.json").write_text(json.dumps(res, indent=1, default=str))
    (RESULTS_DIR / f"v2_ingest_{a.split}.md").write_text(report(res))
    print(report(res))


if __name__ == "__main__":
    main()
