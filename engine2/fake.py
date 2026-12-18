"""A deterministic stand-in for a model, for tests and the offline Phase 1 gate. No network.

Answers are a pure function of the prompt, so the same prompt always gets the same answer, whichever
engine asks. About one answer in five says "High" instead of "high", which v1 accepts (it lower-cases)
but the contract schema flags, so tests can see schema checks being recorded without changing results.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field


@dataclass
class _Usage:
    calls: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    failures: int = 0
    latencies: list = field(default_factory=list)


class FakeModel:
    def __init__(self, model: str = "fake/model", available: bool = True):
        self.model = model
        self.available = available
        self.usage = _Usage()

    def chat_json(self, system: str, user: str, max_tokens: int = 400) -> dict:
        h = int(hashlib.sha256(user.encode()).hexdigest(), 16)
        self.usage.calls += 1
        self.usage.prompt_tokens += (len(system) + len(user)) // 4
        self.usage.completion_tokens += 20
        if '"ranking"' in user:
            n = len(re.findall(r"(?m)^\d+\. customer:", user))
            return {"ranking": list(range(n))[::-1], "distinguishable": bool(h % 2), "reason": "fake tie break"}
        names = dict(re.findall(r"(?m)^(C\d+): (.+)$", user))
        cands = user.split("found by code:", 1)[-1]
        pick = next((cid for cid, name in names.items() if name.strip() in cands), None)
        conf = "High" if h % 5 == 0 else ("high" if h % 3 else "medium")
        return {"customer_id": pick, "confidence": conf, "reason": "fake payer pick"}
