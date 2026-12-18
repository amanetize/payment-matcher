"""Record and replay of model answers.

A cassette is a JSONL file of {"key", "model", "contract", "answer", ...}. The key hashes everything that
decides the answer: model id, contract name and version, system prompt, user prompt and max_tokens.
Same inputs, same key, so a replayed run gives the recorded answer without a network call.

Modes:
  live    always call the model; nothing is read or written
  record  call the model and save every answer
  replay  answers come only from the cassette; a miss fails closed (no network)
  auto    replay when the cassette has the key, otherwise call the model (used by the site's demo)
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

MODES = ("live", "record", "replay", "auto")


def call_key(model: str, contract: str, version: str, system: str, user: str, max_tokens: int) -> str:
    raw = json.dumps([model, contract, version, system, user, max_tokens], ensure_ascii=False)
    return hashlib.sha256(raw.encode()).hexdigest()


class Cassette:
    def __init__(self, path: str | Path | None = None, entries: dict | None = None):
        self.path = Path(path) if path else None
        self.entries: dict[str, dict] = dict(entries or {})
        if self.path and self.path.exists():
            with open(self.path, encoding="utf-8") as f:
                for line in f:
                    if line.strip():
                        e = json.loads(line)
                        self.entries[e["key"]] = e

    def get(self, key: str) -> dict | None:
        return self.entries.get(key)

    def put(self, key: str, entry: dict) -> None:
        entry = {"key": key, **entry}
        self.entries[key] = entry
        if self.path:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with open(self.path, "a", encoding="utf-8") as f:
                f.write(json.dumps(entry, ensure_ascii=False) + "\n")

    def __len__(self) -> int:
        return len(self.entries)
