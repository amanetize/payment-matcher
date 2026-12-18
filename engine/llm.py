"""Minimal OpenRouter client (OpenAI-compatible chat completions). Standard library only.

Configure with environment variables:
  LLM_PROVIDER         "openrouter" (default), "groq" or "cerebras"; all speak the OpenAI chat API
  OPENROUTER_API_KEY   key for OpenRouter
  OPENROUTER_MODEL     default "openrouter/free" (OpenRouter's free-model router)
  GROQ_API_KEY         key for Groq
  GROQ_MODEL           default "openai/gpt-oss-120b"
  CEREBRAS_API_KEY     key for Cerebras
  CEREBRAS_MODEL       default "gpt-oss-120b" (same model as the Groq default)
  LLM_MAX_CALLS        hard cap on calls per process (default 2000), a cost and abuse guard

Privacy: callers must pass text through mask() first. Only narrations (masked) and
customer names are sent. Account numbers, VPAs and long reference numbers are removed.
"""

from __future__ import annotations

import json
import os
import re
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field

URL = "https://openrouter.ai/api/v1/chat/completions"

PROVIDERS = {
    "openrouter": {"url": URL, "key": "OPENROUTER_API_KEY", "model_env": "OPENROUTER_MODEL",
                   "model": "openrouter/free", "interval": 3.2},
    "groq": {"url": "https://api.groq.com/openai/v1/chat/completions", "key": "GROQ_API_KEY",
             "model_env": "GROQ_MODEL", "model": "openai/gpt-oss-120b", "interval": 2.1},
    "cerebras": {"url": "https://api.cerebras.ai/v1/chat/completions", "key": "CEREBRAS_API_KEY",
                 "model_env": "CEREBRAS_MODEL", "model": "gpt-oss-120b", "interval": 2.1},
}


class LLMUnavailable(RuntimeError):
    pass


def mask(text: str) -> str:
    """Remove account numbers, UPI handles and long numeric references. Keeps invoice refs like INV-1043."""
    t = re.sub(r"\b[\w.\-]+@[\w.\-]+\b", "[vpa]", text)
    t = re.sub(r"X{2,}\d+", "[acct]", t, flags=re.I)
    t = re.sub(r"(?<!INV-)(?<!INV )(?<!INV)(?<!BILL )\b[A-Z]{0,5}\d{7,}\b", "[ref]", t)
    return t


@dataclass
class Usage:
    calls: int = 0
    failures: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    cost_usd: float = 0.0
    latencies: list = field(default_factory=list)
    models: dict = field(default_factory=dict)


class Client:
    def __init__(self, model: str | None = None, api_key: str | None = None, max_calls: int | None = None,
                 min_interval_s: float | None = None, provider: str | None = None):
        self.provider = provider or os.environ.get("LLM_PROVIDER", "openrouter")
        cfg = PROVIDERS[self.provider]
        self.url = cfg["url"]
        self.key_env = cfg["key"]
        self.api_key = api_key or os.environ.get(cfg["key"])
        self.model = model or os.environ.get(cfg["model_env"], cfg["model"])
        self.max_calls = max_calls or int(os.environ.get("LLM_MAX_CALLS", "2000"))
        # free tiers: OpenRouter about 20 requests a minute, Groq 30
        self.min_interval_s = cfg["interval"] if min_interval_s is None else min_interval_s
        self.usage = Usage()
        self._last = 0.0

    @property
    def available(self) -> bool:
        return bool(self.api_key)

    def chat_json(self, system: str, user: str, max_tokens: int = 400, temperature: float = 0.0) -> dict:
        """One chat call that must return a JSON object. Raises LLMUnavailable on failure."""
        if not self.api_key:
            raise LLMUnavailable(f"{self.key_env} not set")
        if self.usage.calls >= self.max_calls:
            raise LLMUnavailable("LLM call cap reached")
        body = {
            "model": self.model,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            "max_tokens": max_tokens,
            "temperature": temperature,
            "response_format": {"type": "json_object"},
        }
        if self.provider == "openrouter":
            body["usage"] = {"include": True}
        elif "gpt-oss" in self.model:
            body["reasoning_effort"] = "low"  # keep reasoning from eating the max_tokens budget
        data = json.dumps(body).encode()
        attempts = int(os.environ.get("LLM_MAX_ATTEMPTS", "5"))
        for attempt in range(attempts):
            wait = self.min_interval_s - (time.time() - self._last)
            if wait > 0:
                time.sleep(wait)
            self._last = time.time()
            req = urllib.request.Request(self.url, data=data, headers={
                "Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json",
                "X-Title": "Payment Matcher eval", "User-Agent": "payment-matcher-eval/0.1"})
            t0 = time.time()
            try:
                with urllib.request.urlopen(req, timeout=60) as resp:
                    out = json.loads(resp.read())
            except urllib.error.HTTPError as e:
                if e.code in (429, 502, 503, 504) and attempt < attempts - 1:
                    ra = e.headers.get("retry-after") if e.headers else None
                    try:
                        delay = float(ra) + 1 if ra else 5 * 2 ** attempt
                    except ValueError:
                        delay = 5 * 2 ** attempt
                    time.sleep(min(float(os.environ.get("LLM_MAX_WAIT_S", "60")), delay))
                    continue
                self.usage.failures += 1
                raise LLMUnavailable(f"HTTP {e.code}: {e.read()[:200]!r}") from e
            except (urllib.error.URLError, TimeoutError) as e:
                if attempt < attempts - 1:
                    time.sleep(5 * 2 ** attempt)
                    continue
                self.usage.failures += 1
                raise LLMUnavailable(str(e)) from e
            self.usage.calls += 1
            self.usage.latencies.append(time.time() - t0)
            u = out.get("usage") or {}
            self.usage.prompt_tokens += u.get("prompt_tokens", 0) or 0
            self.usage.completion_tokens += u.get("completion_tokens", 0) or 0
            self.usage.cost_usd += float(u.get("cost", 0) or 0)
            m = out.get("model", self.model)
            self.usage.models[m] = self.usage.models.get(m, 0) + 1
            try:
                text = out["choices"][0]["message"]["content"] or ""
            except (KeyError, IndexError):
                self.usage.failures += 1
                raise LLMUnavailable(f"bad response: {str(out)[:200]}")
            parsed = parse_json(text)
            if parsed is None:
                self.usage.failures += 1
                raise LLMUnavailable(f"non-JSON reply: {text[:200]!r}")
            return parsed
        raise LLMUnavailable("retries exhausted")


def parse_json(text: str) -> dict | None:
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.S).strip()
    text = re.sub(r"^```(?:json)?|```$", "", text.strip(), flags=re.M).strip()
    try:
        v = json.loads(text)
        return v if isinstance(v, dict) else None
    except json.JSONDecodeError:
        m = re.search(r"\{.*\}", text, flags=re.S)
        if m:
            try:
                v = json.loads(m.group(0))
                return v if isinstance(v, dict) else None
            except json.JSONDecodeError:
                return None
    return None
