"""Call, token and time budgets per tier for one run. Only live calls count: replayed answers are free.

A budget breach raises BudgetExceeded, a kind of LLMUnavailable, so every caller already treats it as
"no model answer": the payment keeps the code's result and goes to review (fail closed).
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field

from engine.llm import LLMUnavailable

# Same text v1 used, so the app's "could have used it but stayed code-only" count keeps working.
CALL_CAP_MESSAGE = "LLM call cap reached"


class BudgetExceeded(LLMUnavailable):
    pass


@dataclass
class Limits:
    max_calls: int | None = None
    max_tokens: int | None = None
    max_seconds: float | None = None


@dataclass
class Budget:
    """Limits per tier name ("T1", "T2", ...) and for the whole run ("run")."""
    limits: dict[str, Limits] = field(default_factory=dict)
    started: float = field(default_factory=time.time)
    calls: dict[str, int] = field(default_factory=dict)
    tokens: dict[str, int] = field(default_factory=dict)

    def _check_one(self, scope: str) -> None:
        lim = self.limits.get(scope)
        if lim is None:
            return
        if lim.max_calls is not None and self.calls.get(scope, 0) >= lim.max_calls:
            raise BudgetExceeded(CALL_CAP_MESSAGE)
        if lim.max_tokens is not None and self.tokens.get(scope, 0) >= lim.max_tokens:
            raise BudgetExceeded("LLM token budget reached")
        if lim.max_seconds is not None and time.time() - self.started > lim.max_seconds:
            raise BudgetExceeded(CALL_CAP_MESSAGE)

    def check(self, tier: str) -> None:
        self._check_one("run")
        self._check_one(tier)

    def charge(self, tier: str) -> None:
        """Count one live attempt, before it is made, so failed attempts use up the budget too."""
        for scope in ("run", tier):
            self.calls[scope] = self.calls.get(scope, 0) + 1

    def add_tokens(self, tier: str, tokens: int) -> None:
        for scope in ("run", tier):
            self.tokens[scope] = self.tokens.get(scope, 0) + tokens
