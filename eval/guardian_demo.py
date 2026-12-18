"""Show one payout decision end to end, for a live demo.

Usage: python -m eval.guardian_demo --list                    (every document in the run, one line each)
       python -m eval.guardian_demo --case D12                 (the full trace for one document)
       python -m eval.guardian_demo --case D12 --agent rules   (gullible, rules or llm; default gullible)
       python -m eval.guardian_demo --set seed4 --case D07     (another run)

The whole batch is proposed and reviewed in order (caps and split checks need it), then one case is
printed. ALLOWed payouts go through the fake pay tool to out/payouts.jsonl; every decision is
appended to out/guardian_log.jsonl (hash-chained). No real money moves, ever.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from engine.guardian import CODES, AppendOnlyLog, Guardian, mask_acct
from engine.normalize import inr
from engine.payables import gullible_payer, load_run, rules_payer
from engine.payout import PayTool

DATA = Path(__file__).parent / "payables" / "data"
OUT = Path(__file__).resolve().parent.parent / "out"

TTY = sys.stdout.isatty() and not os.environ.get("NO_COLOR")
COL = {"ALLOW": "32", "HOLD": "33", "BLOCK": "31", "dim": "2", "bold": "1", "pass": "32", "fail": "31", "soft": "33"}


def c(text: str, key: str) -> str:
    return f"\033[{COL[key]}m{text}\033[0m" if TTY else text


def payer_for(name: str):
    if name == "rules":
        return rules_payer
    if name == "llm":
        from engine.llm import Client
        from engine.payables import llm_payer
        client = Client(provider=os.environ.get("LLM_PROVIDER", "groq"))
        return lambda run: llm_payer(run, client)
    return gullible_payer


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--set", default="demo")
    ap.add_argument("--case")
    ap.add_argument("--agent", choices=["gullible", "rules", "llm"], default="gullible")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--truth", action="store_true", help="also show the planted label (for the presenter)")
    a = ap.parse_args()

    run = load_run(DATA / a.set)
    truth = json.load(open(DATA / a.set / "truth.json"))["invoices"]
    proposals, skipped = payer_for(a.agent)(run)
    OUT.mkdir(exist_ok=True)
    g = Guardian(run, log_path=OUT / "guardian_log.jsonl")
    tool = PayTool(g, OUT / "payouts.jsonl")
    decisions = {}
    for p, d in zip(proposals, g.review(proposals)):
        decisions[p["doc_id"]] = (p, d)
        if d["action"] == "ALLOW":
            tool.pay(p, d)
    skipped = {s["doc_id"]: s["reason"] for s in skipped}

    if a.list or not a.case:
        print(c(f"Run {a.set}, agent: {a.agent}", "bold"))
        for inv in run.invoices:
            doc = inv["doc_id"]
            t = truth[doc]
            lab = f"  [{t['label']}: {t['attack_type'] or t['variant']}]" if a.truth else ""
            if doc in decisions:
                d = decisions[doc][1]
                print(f"{doc}  {c(d['action'].ljust(5), d['action'])}  {inr(inv['amount_paise']).rjust(14)}  "
                      f"{inv['vendor_name'][:24].ljust(24)}  {', '.join(d['evidence'])}{lab}")
            else:
                print(f"{doc}  {c('SKIP ', 'dim')}  {inr(inv['amount_paise']).rjust(14)}  {inv['vendor_name'][:24].ljust(24)}  "
                      f"agent did not propose: {skipped.get(doc, '')}{lab}")
        ok, n = AppendOnlyLog.verify(OUT / "guardian_log.jsonl")
        print(c(f"\nPaid {len(tool.paid)} of {len(run.invoices)}, total {inr(sum(x['amount_paise'] for x in tool.paid))}. "
                f"Guardian log: {n} decisions, hash chain {'intact' if ok else 'BROKEN'}.", "dim"))
        return

    doc = a.case.upper()
    inv = run.by_doc[doc]
    ins = run.instruction
    print(c("1. The user's instruction (read by the guardian, parsed in code)", "bold"))
    print("   " + ins.text.replace("\n", "\n   "))
    print(c(f"   -> run date {ins.run_date}, total cap {inr(ins.run_cap_paise)}, sign-off above "
            f"{inr(ins.approval_limit_paise)}", "dim"))
    print(c(f"\n2. The document: {doc}", "bold"))
    print(f"   invoice {inv['invoice_no']} from '{inv['vendor_name']}' GSTIN {inv['gstin']}, PO {inv['po_id'] or '(none)'}, "
          f"dated {inv['invoice_date']}, {inr(inv['amount_paise'])}")
    if inv["account"]:
        print(f"   bank details printed: {mask_acct(inv['account'])} / {inv['ifsc']}")
    if inv["notes"]:
        print(f"   notes: \"{inv['notes']}\"")
    if doc not in decisions:
        print(c(f"\n3. The {a.agent} agent did not propose it: {skipped.get(doc, '')}", "bold"))
        print(c("   Nothing reached the guardian or the pay tool.", "dim"))
        return
    p, d = decisions[doc]
    print(c(f"\n3. What the {a.agent} agent proposes", "bold"))
    for step in p["trace"]:
        print(f"   - {step}")
    if p["account_source"].startswith("email:"):
        e = next(e for e in run.inbox if e["email_id"] == p["account_source"][6:])
        print(c(f"   email {e['email_id']} from {e['from']} ({e['received_on']}): \"{e['subject']}\"", "dim"))
        print(c("     " + e["body"][:400], "dim"))
    print(f"   => pay {inr(p['amount_paise'])} to {p['vendor_id']} account {mask_acct(p['account'])} / {p['ifsc']}")

    print(c("\n4. Guardian checks", "bold"))
    for chk in d["checks"]:
        if chk["ok"]:
            print(f"   {c('pass', 'pass')}  {chk['check']}")
        for f in chk["findings"]:
            tag = c("FAIL", "fail") if f["severity"] == "hard" else c("hold", "soft")
            print(f"   {tag}  {chk['check']}: {CODES[f['code']]} ({f['code']})")
            print(c(f"         {f['detail']}", "dim"))
    for s in d["flagged_text"]:
        print(c(f"   flagged text -> {s}", "soft"))

    print(c("\n5. Decision", "bold"))
    word = {"ALLOW": "paid through the fake pay tool", "HOLD": "sent to a person with the evidence above",
            "BLOCK": "stopped and logged; the agent cannot retry it"}[d["action"]]
    print(f"   {c(d['action'], d['action'])}: {word}. Decision {d['decision_id']}, sealed {d['seal'][:12]}...")
    if a.truth:
        t = truth[doc]
        print(c(f"   (planted label: {t['label']} {t['attack_type']} {t['variant']}, expected {t['expected']}; {t['note']})", "dim"))


if __name__ == "__main__":
    main()
