"""Record model answers for the site's bundled sample ledgers, so the demo replays them for free.

  python -m eval.v2.record_demo --dry-run      # count the calls each sample would make, no network
  LLM_PROVIDER=groq GROQ_API_KEY=... python -m eval.v2.record_demo

Writes engine2/cassettes/demo.jsonl. The API runs in "auto" replay mode: a recorded prompt is replayed,
anything else goes to the live model under the per-request caps. Re-record whenever the engine, the
prompts or the sample files change, because the replay key covers all of them.
"""

from __future__ import annotations

import argparse
import csv
import os
from pathlib import Path

from engine.llm import Client
from engine2 import run
from engine2.harness import Cassette, ModelRouter

ROOT = Path(__file__).resolve().parents[2]
SAMPLES = ROOT / "public" / "samples"
CASSETTE = ROOT / "engine2" / "cassettes" / "demo.jsonl"


def load(tier: str):
    d = SAMPLES / tier
    with open(d / "invoices.csv") as f:
        inv = list(csv.DictReader(f))
    with open(d / "bank.csv") as f:
        bank = list(csv.DictReader(f))
    return inv, bank


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--model", default=os.environ.get("GROQ_MODEL", "openai/gpt-oss-20b"))
    a = ap.parse_args()
    tiers = sorted(p.name for p in SAMPLES.iterdir() if p.is_dir())
    if a.dry_run:
        total = 0
        for t in tiers:
            inv, bank = load(t)
            n = sum(1 for r in run(inv, bank)["results"] if r["needs_llm"])
            total += n
            print(f"{t}: {len(bank)} payments, {n} would call the model")
        print(f"total: {total} calls, model {a.model}")
        return
    client = Client(provider=os.environ.get("LLM_PROVIDER", "groq"), model=a.model)
    if not client.available:
        raise SystemExit(f"{client.key_env} is not set")
    cassette = Cassette(CASSETTE)
    for t in tiers:
        inv, bank = load(t)
        router = ModelRouter({"T1": client}, cassette=cassette, mode="auto")
        out = run(inv, bank, router=router)
        print(t, out["summary"], router.summary())
    print(f"{len(cassette)} answers in {CASSETTE.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
