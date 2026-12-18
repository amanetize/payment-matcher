"""engine2 orchestrator, Phase 1: v1's matcher on the new backbone.

The control flow is code. Phase 1 runs the v1 stages unchanged (engine.pipeline.match_payment and
engine.stage4.refine) in v1's order, so results are identical to engine.match for the same model answers.
What is new: every model call goes through the harness router (kill switch, budget, replay, contract
check), every step is written to a hash-chained event log, and each result carries a short trace.
"""

from __future__ import annotations

import hashlib
import json

from engine.pipeline import AUTO, load_invoices, match_payment, summarize
from engine.normalize import to_date

from . import stages
from .harness.contracts import STAGE4_V1
from .read.narration import read
from .resolve.memory import MemoryStore
from .resolve.retrieval import Resolver
from .score.model import Scorer, route
from .harness.log import EventLog
from .harness.router import ModelRouter

ENGINE_VERSION = "v2-phase5"
STAGE4_TIER = "T1"  # v1 evaluated stage 4 on gpt-oss-20b, which is tier T1


class _Stage4Client:
    """Gives v1's refine() the client interface it expects (available, model, chat_json), while every call
    goes through the router. The job decides the contract: refine() handles payer_resolution first, and
    tie_break only when payer_resolution is not flagged, so the same order is used here."""

    def __init__(self, router: ModelRouter, payment_id: str, needs_llm: list[str]):
        self.router = router
        self.payment_id = payment_id
        self.job = "payer_resolution" if "payer_resolution" in needs_llm else "tie_break"
        self.model = router.model_of(STAGE4_TIER)

    @property
    def available(self) -> bool:
        return self.router.available(STAGE4_TIER)

    def chat_json(self, system: str, user: str, max_tokens: int = 400) -> dict:
        return self.router.call(STAGE4_TIER, STAGE4_V1[self.job], system, user, max_tokens, self.payment_id)


def _inputs_hash(invoice_rows: list[dict], bank_rows: list[dict]) -> str:
    raw = json.dumps([invoice_rows, bank_rows], sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(raw.encode()).hexdigest()


def _trace(log: EventLog, start: int) -> dict:
    ev = log.events(start)
    stage = next((e for e in ev if e["kind"] == "stages"), {})
    calls = [{k: e.get(k) for k in ("tier", "model", "contract", "source", "ok", "latency_s",
                                    "prompt_tokens", "completion_tokens", "schema_ok", "error") if k in e}
             for e in ev if e["kind"] == "model_call"]
    return {"code_status": stage.get("status"), "code_stage": stage.get("stage"),
            "flagged": stage.get("needs_llm", []), "model_calls": calls,
            "applied": any(e["kind"] == "commit" for e in ev), "events": [start, start + len(ev)]}


def run(invoice_rows: list[dict], bank_rows: list[dict], mode: str = "final", router: ModelRouter | None = None,
        aliases: dict[str, str] | None = None, log: EventLog | None = None, resolve: str = "v2",
        memory: MemoryStore | None = None, learn_from_auto: bool = False, read_cache: dict | None = None,
        scorer: Scorer | None = None, threshold: float | None = None) -> dict:
    """Match a statement against invoices. Same inputs and outputs as engine.match, plus a per-payment
    "trace" and the run's event log. Returns {"results", "summary", "log", "models", "memory"}.

    resolve="v1" is exactly v1 (the Phase 1 parity path). resolve="v2" (Phase 4) reads each line with
    reader v2 and decides who paid with the resolver (identity memory, UPI ID and payer prefixes, v1's
    score); a model reads the payer only when code finds none and a router is given. Memory is read here;
    learn_from_auto (off by default: no gain on train ledgers, a small loss on medium; docs/v2-log.md)
    writes identifiers of auto matches for later payments in the same run.

    With a scorer (Phase 5), every suggestion gets a calibrated probability and the status is decided by
    the threshold (default: the one stored with the model): auto only for an exact-sum set whose
    probability clears it. Without one, v1's rules decide, as before."""
    if resolve not in ("v1", "v2"):
        raise ValueError("resolve must be 'v1' or 'v2'")
    if mode not in ("b0", "final"):
        raise ValueError("mode must be 'b0' or 'final'")
    log = log or (router.log if router else EventLog())
    if router is not None and router.log is not log:
        router.log = log
    log.append("run_start", engine=ENGINE_VERSION, mode=mode, inputs=_inputs_hash(invoice_rows, bank_rows),
               invoices=len(invoice_rows), payments=len(bank_rows), models_off=bool(router and router.models_off),
               replay_mode=router.mode if router else None, aliases=len(aliases or {}))

    invoices, customers = load_invoices(invoice_rows)
    by_id = {i.invoice_id: i for i in invoices}
    if resolve == "v2" and memory is None:
        memory = MemoryStore()
    resolver = Resolver(customers, memory) if resolve == "v2" else None
    read_cache = read_cache if read_cache is not None else {}
    if scorer is not None:
        threshold = threshold if threshold is not None else scorer.threshold
        if threshold is None:
            raise ValueError("the scorer has no threshold yet: pass one (eval/v2/choose_threshold.py)")
        names = {c.customer_id: c.name for c in customers}
        hits = (resolver or Resolver(customers)).prefix_hits
    results = []
    for pay in sorted(bank_rows, key=lambda r: (to_date(r["date"]), r["payment_id"])):
        start = len(log.rows)
        if resolver is not None:
            reading = read(pay["narration"], router=router if mode == "final" else None, cache=read_cache,
                           payment_id=pay["payment_id"])
            r = stages.match_payment(pay, invoices, customers, mode, aliases if mode == "final" else None,
                                     resolver=resolver, reading=reading)
        else:
            reading = None
            r = match_payment(pay, invoices, customers, mode, aliases if mode == "final" else None)
        log.append("stages", payment_id=r["payment_id"], status=r["status"], stage=r["stage"],
                   needs_llm=list(r["needs_llm"]), payer=r["payer"], channel=r["channel"])
        if router is not None and mode == "final" and r["needs_llm"]:
            from engine.stage4 import refine
            r = refine(r, invoices, customers, _Stage4Client(router, r["payment_id"], r["needs_llm"]))
            log.append("stage4", payment_id=r["payment_id"], status=r["status"],
                       verdict=(r.get("llm") or {}).get("verdict"), error=(r.get("llm") or {}).get("error"))
        if scorer is not None:
            r = route(r, scorer, threshold, by_id, names, hits)
            if r.get("score"):
                log.append("score", payment_id=r["payment_id"], p=r["score"]["p"], threshold=threshold,
                           eligible=r["score"]["eligible"], code_status=r["code_status"], status=r["status"])
        if r["status"] == AUTO:
            for a in r["allocations"]:
                by_id[a["invoice_id"]].balance -= a["amount"]
            log.append("commit", payment_id=r["payment_id"], stage=r["stage"],
                       allocations=[[a["invoice_id"], a["amount"]] for a in r["allocations"]])
            owners = {by_id[a["invoice_id"]].customer_id for a in r["allocations"]}
            if reading is not None and memory is not None and learn_from_auto and len(owners) == 1:
                memory.learn(reading.payer, reading.vpa, reading.last4, owners.pop(), "auto")
                log.append("memory_learn", payment_id=r["payment_id"], source="auto")
        log.append("route", payment_id=r["payment_id"], status=r["status"], confidence=r["confidence"])
        r["trace"] = _trace(log, start)
        results.append(r)

    summary = summarize(results)
    log.append("run_end", summary=summary)
    return {"results": results, "summary": summary, "log": log,
            "models": router.summary() if router else {}, "memory": memory}


def strip_trace(results: list[dict]) -> list[dict]:
    """Results without engine2's trace, for comparing with engine.match."""
    return [{k: v for k, v in r.items() if k != "trace"} for r in results]
