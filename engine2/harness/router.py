"""The model router: the only way engine2 reaches a model.

Every call goes through the same steps, in order:
  kill switch -> replay lookup -> (live only) budget check and charge -> live call -> contract check -> event log
Any failure raises LLMUnavailable, so callers keep the code result (fail closed).
"""

from __future__ import annotations

import os
import time
from dataclasses import dataclass, field

from engine.llm import LLMUnavailable

from .budget import Budget
from .contracts import Contract
from .log import EventLog
from .replay import MODES, Cassette, call_key

DEFAULT_TIERS = {"T1": "openai/gpt-oss-20b", "T2": "openai/gpt-oss-120b"}


def models_off_from_env() -> bool:
    """Kill switch: MODELS_OFF=1 turns every model tier off (code-only mode)."""
    return os.environ.get("MODELS_OFF", "").strip().lower() in ("1", "true", "yes", "on")


@dataclass
class TierUsage:
    calls: int = 0          # answers returned (live or replayed)
    live: int = 0
    replayed: int = 0
    failures: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    latencies: list = field(default_factory=list)

    def as_dict(self) -> dict:
        lat = sorted(self.latencies)
        p = lambda q: round(lat[min(len(lat) - 1, int(q * len(lat)))], 3) if lat else None
        return {"calls": self.calls, "live": self.live, "replayed": self.replayed, "failures": self.failures,
                "prompt_tokens": self.prompt_tokens, "completion_tokens": self.completion_tokens,
                "latency_p50": p(0.5), "latency_p95": p(0.95)}


class ModelRouter:
    def __init__(self, clients: dict, log: EventLog | None = None, budget: Budget | None = None,
                 cassette: Cassette | None = None, mode: str = "live", models_off: bool | None = None,
                 models: dict[str, str] | None = None):
        """clients maps a tier name to an object with .model, .available and .chat_json(system, user, max_tokens)
        (engine.llm.Client or a test fake). A tier may be missing; calling it then fails closed.
        models names the model id per tier when there is no client (replay); it is part of the replay key."""
        if mode not in MODES:
            raise ValueError(f"mode must be one of {MODES}")
        self.clients = clients
        self.log = log if log is not None else EventLog()
        self.budget = budget if budget is not None else Budget()
        self.cassette = cassette if cassette is not None else Cassette()  # an empty cassette is falsy
        self.mode = mode
        self.models_off = models_off_from_env() if models_off is None else models_off
        self.usage: dict[str, TierUsage] = {}
        self.models = {**DEFAULT_TIERS, **(models or {})}

    def model_of(self, tier: str) -> str:
        c = self.clients.get(tier)
        return getattr(c, "model", None) or self.models.get(tier, tier)

    def available(self, tier: str) -> bool:
        if self.models_off:
            return False
        if self.mode == "replay" or (self.mode == "auto" and len(self.cassette) > 0):
            return True  # answers may come from the cassette; a miss with no client fails closed
        c = self.clients.get(tier)
        return c is not None and bool(getattr(c, "available", True))

    def call(self, tier: str, contract: Contract, system: str, user: str, max_tokens: int = 400,
             payment_id: str | None = None, temperature: float = 0.0, sample: int = 0) -> dict:
        """temperature above 0 is for self-consistency samples; each sample number gets its own replay key."""
        u = self.usage.setdefault(tier, TierUsage())
        model = self.model_of(tier)
        event = {"payment_id": payment_id, "tier": tier, "model": model, "contract": contract.name,
                 "version": contract.version}
        try:
            if self.models_off:
                raise LLMUnavailable("models switched off")
            key = call_key(model, contract.name, contract.version, system, user, max_tokens)
            if temperature:
                key = call_key(model, contract.name, contract.version, system, user + f"\n#t={temperature}#s={sample}", max_tokens)
            event["key"] = key[:16]
            hit = self.cassette.get(key) if self.mode in ("replay", "auto") else None
            if hit is not None:
                answer, source, latency = hit["answer"], "replay", 0.0
                ptok, ctok = 0, 0
            elif self.mode == "replay":
                raise LLMUnavailable("replay miss")
            else:
                client = self.clients.get(tier)
                if client is None or not getattr(client, "available", True):
                    raise LLMUnavailable(f"no client for {tier}")
                self.budget.check(tier)
                self.budget.charge(tier)
                cu = getattr(client, "usage", None)
                before = (getattr(cu, "prompt_tokens", 0), getattr(cu, "completion_tokens", 0))
                t0 = time.time()
                answer = (client.chat_json(system, user, max_tokens, temperature=temperature) if temperature
                          else client.chat_json(system, user, max_tokens))
                latency = time.time() - t0
                ptok = getattr(cu, "prompt_tokens", 0) - before[0]
                ctok = getattr(cu, "completion_tokens", 0) - before[1]
                source = "live"
                if self.mode in ("record", "auto"):
                    self.cassette.put(key, {"model": model, "contract": contract.name, "version": contract.version,
                                            "answer": answer})
            if not isinstance(answer, dict):
                raise LLMUnavailable("answer is not a JSON object")
            problems = contract.check(answer)
            if problems and contract.enforce:
                raise LLMUnavailable("contract: " + "; ".join(problems[:3]))
            self.budget.add_tokens(tier, ptok + ctok)
            u.calls += 1
            u.live += source == "live"
            u.replayed += source == "replay"
            u.prompt_tokens += ptok
            u.completion_tokens += ctok
            if source == "live":
                u.latencies.append(latency)
            self.log.append("model_call", **event, source=source, ok=True, latency_s=round(latency, 3),
                            prompt_tokens=ptok, completion_tokens=ctok, schema_ok=not problems,
                            schema_errors=problems[:3])
            return answer
        except LLMUnavailable as e:
            u.failures += 1
            self.log.append("model_call", **event, ok=False, error=str(e)[:200])
            raise

    def summary(self) -> dict:
        return {tier: u.as_dict() for tier, u in self.usage.items()}
