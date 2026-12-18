"""Runs the matcher engine. Served at /api/match.

GET  /api/match  ->  {"llm_available": bool, "llm_model": str | null}
POST /api/match  with JSON {"invoices_csv": str, "bank_csv": str, "use_llm": bool,
                            "aliases": [{"payer": str, "customer_id": str, "customer_name": str}],
                            "engine": "v2" | "v1" (optional)}
                 ->  {"summary": {...}, "results": [...], "llm": {...}, "engine": str, "run_log": {...}}

Engine: engine2 (v2) by default, which runs v1's stages through the harness and adds a per-payment
trace and a hash-chained run log. ENGINE=v1 in the environment, or "engine": "v1" in the body, runs
the v1 engine directly. MODELS_OFF=1 is the kill switch: every model tier off, code stages only.
v2 replays recorded model answers for the bundled samples (engine2/cassettes/demo.jsonl), so the demo
needs no key and makes no calls; anything not recorded goes to the live model under the caps below.

Deterministic stages 0 to 3 always run (free, fast). The model stage (stage 4) runs only when
use_llm is true AND the GROQ_API_KEY environment variable is set in Vercel. It is capped per
request and per IP, so a public link cannot run up a bill. Uploaded file contents are never logged.

aliases are payer names the reviewer confirmed in an earlier run (kept in their browser). One is used only
when its customer_id AND customer_name both match a customer in this invoice file, and it only settles who
paid: amounts must still add up exactly before anything is applied automatically.
"""

import base64
import binascii
import csv
import io
import json
import os
import sys
import time
from http.server import BaseHTTPRequestHandler

# Vercel runs this file from the project root, but make the engine import work from anywhere.
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from engine import alias_key, match, summarize  # noqa: E402
from engine2 import ENGINE_VERSION, run as run_v2  # noqa: E402
from engine2.harness import Budget, Cassette, EventLog, Limits, ModelRouter, models_off_from_env  # noqa: E402
from engine2.ingest import TemplateStore, bank_rows, ingest, invoice_rows  # noqa: E402
from engine2.score.model import Scorer  # noqa: E402

try:
    SCORER = Scorer.load()
    SCORER = SCORER if SCORER.threshold is not None and os.environ.get("SCORER", "on") != "off" else None
except (OSError, ValueError, KeyError):
    SCORER = None  # no model file: v1's routing rules decide

ENGINE_DEFAULT = os.environ.get("ENGINE", "v2").strip().lower()
DEMO_CASSETTE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                             "engine2", "cassettes", "demo.jsonl")
_cassette = None


def demo_cassette() -> Cassette:
    global _cassette
    if _cassette is None:
        _cassette = Cassette(DEMO_CASSETTE) if os.path.exists(DEMO_CASSETTE) else Cassette()
    return _cassette

# Inside a 60-second function, fail fast on rate limits rather than sleeping through them.
os.environ.setdefault("LLM_MAX_ATTEMPTS", "2")
os.environ.setdefault("LLM_MAX_WAIT_S", "4")

MAX_BODY_BYTES = 2_000_000
MAX_ROWS = 3000
MAX_ALIASES = 500
# gpt-oss-20b is the model the held-out evaluation used (see /eval). Override with GROQ_MODEL.
GROQ_MODEL = os.environ.get("GROQ_MODEL", "openai/gpt-oss-20b")
LLM_CALLS_PER_REQUEST = int(os.environ.get("LLM_CALLS_PER_REQUEST", "16"))
LLM_RUNS_PER_IP_PER_HOUR = int(os.environ.get("LLM_RUNS_PER_IP_PER_HOUR", "5"))

INVOICE_COLS = {"invoice_id", "customer_id", "customer_name", "invoice_date", "amount"}
BANK_COLS = {"payment_id", "date", "narration", "amount"}

# Best effort only: each warm function instance keeps its own memory. The real guard is the
# per-request call cap above plus the spend limit in the model provider's console.
_llm_runs_by_ip: dict[str, list[float]] = {}


class BadInput(ValueError):
    pass


def parse_csv(text: str, needed: set, label: str) -> list[dict]:
    if not text or not text.strip():
        raise BadInput(f"The {label} file is empty.")
    rows = list(csv.DictReader(io.StringIO(text.lstrip("﻿"))))
    if not rows:
        raise BadInput(f"The {label} file has a header but no rows.")
    cols = {(c or "").strip() for c in rows[0].keys()}
    missing = needed - cols
    if missing:
        raise BadInput(f"The {label} file is missing column(s): {', '.join(sorted(missing))}.")
    if len(rows) > MAX_ROWS:
        raise BadInput(f"The {label} file has {len(rows)} rows. The limit is {MAX_ROWS}.")
    return [{(k or "").strip(): (v or "").strip() for k, v in r.items()} for r in rows]


LLM_TIME_BUDGET_S = float(os.environ.get("LLM_TIME_BUDGET_S", "45"))


def llm_client():
    """A Groq client if a key is configured, else None.

    The engine's Client counts only successful calls toward its cap, so a bad key or an outage
    could otherwise retry on every unclear payment. This wrapper caps attempts (good or bad)
    and total time per request. Once either runs out, the remaining payments stay code-only.
    """
    if not os.environ.get("GROQ_API_KEY"):
        return None
    from engine.llm import Client, LLMUnavailable

    class CappedClient(Client):
        attempts = 0
        started = time.time()

        def chat_json(self, system, user, max_tokens=400):
            if self.attempts >= LLM_CALLS_PER_REQUEST or time.time() - self.started > LLM_TIME_BUDGET_S:
                raise LLMUnavailable("LLM call cap reached")
            self.attempts += 1
            return super().chat_json(system, user, max_tokens)

    c = CappedClient(provider="groq", model=GROQ_MODEL, max_calls=LLM_CALLS_PER_REQUEST)
    c.started = time.time()
    return c


def allow_llm_run(ip: str) -> bool:
    now = time.time()
    recent = [t for t in _llm_runs_by_ip.get(ip, []) if now - t < 3600]
    if len(recent) >= LLM_RUNS_PER_IP_PER_HOUR:
        _llm_runs_by_ip[ip] = recent
        return False
    _llm_runs_by_ip[ip] = recent + [now]
    return True


def norm_name(s: str) -> str:
    return " ".join(str(s or "").upper().split())


def usable_aliases(raw, invoices: list[dict]) -> tuple[dict[str, str], int]:
    """Keep aliases whose customer exists in this file under the same name. Returns (map, ignored)."""
    if not isinstance(raw, list):
        return {}, 0
    names = {r["customer_id"]: norm_name(r["customer_name"]) for r in invoices}
    out, ignored = {}, 0
    for a in raw[:MAX_ALIASES]:
        if not isinstance(a, dict):
            continue
        key, cid = alias_key(str(a.get("payer", ""))), str(a.get("customer_id", ""))
        if key and names.get(cid) and names[cid] == norm_name(a.get("customer_name", "")):
            out[key] = cid
        else:
            ignored += 1
    return out, ignored


def run(body: dict, ip: str) -> dict:
    engine = str(body.get("engine") or ENGINE_DEFAULT).lower()
    if engine == "v2":
        return run_engine2(body, ip)
    invoices = parse_csv(body.get("invoices_csv", ""), INVOICE_COLS, "invoices")
    bank = parse_csv(body.get("bank_csv", ""), BANK_COLS, "bank statement")
    aliases, aliases_ignored = usable_aliases(body.get("aliases"), invoices)

    llm_info = {"requested": bool(body.get("use_llm")), "used": False, "note": ""}
    client = None
    if llm_info["requested"]:
        client = llm_client()
        if client is None:
            llm_info["note"] = "The model is not configured on this deployment, so only the code stages ran."
        elif not allow_llm_run(ip):
            client = None
            llm_info["note"] = "Model run limit reached for now. Only the code stages ran. Try again in an hour."

    t0 = time.time()
    try:
        results = match(invoices, bank, mode="final", llm=client, aliases=aliases)
    except (ValueError, KeyError) as e:
        raise BadInput(f"Could not read a row: {e}") from e

    if client is not None:
        u = client.usage
        llm_info.update(used=True, model=client.model, calls=u.calls, failures=u.failures,
                        cap=LLM_CALLS_PER_REQUEST,
                        skipped=sum(1 for r in results if (r.get("llm") or {}).get("error") == "LLM call cap reached"))
    # Small lookup so the page can show customer names and invoice details next to each match.
    invoice_info = {r["invoice_id"]: {"customer": r["customer_name"], "date": r["invoice_date"], "amount": r["amount"]}
                    for r in invoices}
    learned = {"sent": len(aliases), "ignored": aliases_ignored, "used": sum(1 for r in results if r.get("alias"))}
    return {"summary": summarize(results), "results": results, "invoices": invoice_info, "llm": llm_info,
            "learned": learned, "seconds": round(time.time() - t0, 2), "engine": "v1"}


def file_payload(body: dict, file_key: str, csv_key: str, default: str, label: str) -> tuple[str, bytes | str]:
    """An uploaded file: {"name", "text"} or {"name", "b64"} (xlsx), or the older plain CSV text field."""
    f = body.get(file_key)
    if isinstance(f, dict):
        name = str(f.get("name") or default)[:120]
        if isinstance(f.get("b64"), str):
            try:
                return name, base64.b64decode(f["b64"], validate=True)
            except (binascii.Error, ValueError):
                raise BadInput(f"The {label} file could not be read.")
        if isinstance(f.get("text"), str) and f["text"].strip():
            return name, f["text"]
    text = body.get(csv_key)
    if isinstance(text, str) and text.strip():
        return default, text
    raise BadInput(f"The {label} file is empty.")


def run_engine2(body: dict, ip: str) -> dict:
    """engine2: files in any layout are ingested (mapped and checked in code), then matched. A layout that
    cannot be confirmed by code comes back as needs_mapping for a person. Router: kill switch, budget, replay."""
    bank_name, bank_data = file_payload(body, "bank_file", "bank_csv", "bank.csv", "bank statement")
    inv_name, inv_data = file_payload(body, "invoices_file", "invoices_csv", "invoices.csv", "invoices")

    llm_info = {"requested": bool(body.get("use_llm")), "used": False, "note": ""}
    router = None
    if llm_info["requested"]:
        clients = {}
        if models_off_from_env():
            llm_info["note"] = "The AI step is switched off on this deployment, so only the code stages ran."
        elif os.environ.get("GROQ_API_KEY") and allow_llm_run(ip):
            from engine.llm import Client
            clients["T1"] = Client(provider="groq", model=GROQ_MODEL, max_calls=LLM_CALLS_PER_REQUEST)
        elif os.environ.get("GROQ_API_KEY"):
            llm_info["note"] = "Live model limit reached for now; recorded answers were used where available."
        else:
            llm_info["note"] = "No live model on this deployment; recorded answers were used where available."
        budget = Budget({"T1": Limits(max_calls=LLM_CALLS_PER_REQUEST, max_seconds=LLM_TIME_BUDGET_S)})
        router = ModelRouter(clients, budget=budget, cassette=demo_cassette(), mode="auto",
                             models={"T1": GROQ_MODEL})

    t0 = time.time()
    log = EventLog()
    templates = TemplateStore(body.get("templates") if isinstance(body.get("templates"), list) else [])
    mappings = body.get("mappings") if isinstance(body.get("mappings"), dict) else {}
    ing = {}
    for kind, name, data, label in (("statement", bank_name, bank_data, "bank statement"),
                                    ("invoices", inv_name, inv_data, "invoices")):
        try:
            ing[kind] = ingest(name, data, kind, router=router, templates=templates,
                               person=mappings.get(kind), log=log, tiers=("T1",))
        except ValueError as e:
            raise BadInput(f"The {label} file: {e}") from e
    summaries = {k: v.summary() for k, v in ing.items()}
    waiting = {k: v.preview() for k, v in ing.items() if v.status == "needs_person"}
    if waiting:
        return {"needs_mapping": waiting, "ingest": summaries, "engine": ENGINE_VERSION}
    bank, invoices = bank_rows(ing["statement"]), invoice_rows(ing["invoices"])
    if not bank or not invoices:
        raise BadInput("No credits were found in the bank statement." if not bank else "No invoices were found.")
    if len(bank) > MAX_ROWS or len(invoices) > MAX_ROWS:
        raise BadInput(f"Up to {MAX_ROWS} credits and {MAX_ROWS} invoices per request.")
    aliases, aliases_ignored = usable_aliases(body.get("aliases"), invoices)
    try:
        out = run_v2(invoices, bank, mode="final", router=router, aliases=aliases, log=log, scorer=SCORER)
    except (ValueError, KeyError) as e:
        raise BadInput(f"Could not read a row: {e}") from e
    results = out["results"]

    t1 = out["models"].get("T1")
    if router is not None and not router.models_off and t1:
        llm_info.update(used=t1["calls"] > 0, model=router.model_of("T1"), calls=t1["calls"],
                        live=t1["live"], replayed=t1["replayed"], failures=t1["failures"],
                        cap=LLM_CALLS_PER_REQUEST,
                        skipped=sum(1 for r in results if (r.get("llm") or {}).get("error") == "LLM call cap reached"))
        if not t1["calls"] and not llm_info["note"]:
            llm_info["note"] = "The AI step got no answers (model unreachable or rate limited), so only the code stages ran."
    invoice_info = {r["invoice_id"]: {"customer": r["customer_name"], "date": r["invoice_date"], "amount": r["amount"]}
                    for r in invoices}
    learned = {"sent": len(aliases), "ignored": aliases_ignored, "used": sum(1 for r in results if r.get("alias"))}
    ok, n = EventLog.verify(out["log"].rows)
    return {"summary": out["summary"], "results": results, "invoices": invoice_info, "llm": llm_info,
            "learned": learned, "seconds": round(time.time() - t0, 2), "engine": ENGINE_VERSION,
            "run_log": {"events": n, "head": out["log"].head, "verified": ok}, "ingest": summaries,
            "scorer": {"model": SCORER.version, "threshold": SCORER.threshold,
                       "set_on": "synthetic validation ledgers"} if SCORER else None,
            "templates_learned": [v.template for v in ing.values() if v.template]}


class handler(BaseHTTPRequestHandler):
    def _send(self, code: int, payload: dict):
        body = json.dumps(payload).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        client = llm_client()
        live = client is not None and not models_off_from_env()
        self._send(200, {"llm_available": live or (ENGINE_DEFAULT == "v2" and len(demo_cassette()) > 0),
                         "llm_model": client.model if client else GROQ_MODEL,
                         "engine": ENGINE_VERSION if ENGINE_DEFAULT == "v2" else "v1"})

    def do_POST(self):
        length = int(self.headers.get("Content-Length") or 0)
        if length <= 0 or length > MAX_BODY_BYTES:
            return self._send(413, {"error": f"Send up to {MAX_BODY_BYTES // 1_000_000} MB of CSV in total."})
        try:
            body = json.loads(self.rfile.read(length))
            if not isinstance(body, dict):
                raise BadInput("Expected a JSON object.")
        except (json.JSONDecodeError, BadInput):
            return self._send(400, {"error": "Request body must be JSON with invoices_csv and bank_csv."})
        ip = (self.headers.get("x-forwarded-for") or self.client_address[0] or "").split(",")[0].strip()
        try:
            return self._send(200, run(body, ip))
        except BadInput as e:
            return self._send(400, {"error": str(e)})
        except Exception as e:  # never echo file contents back, only the error type
            return self._send(500, {"error": f"Matcher failed ({type(e).__name__})."})
