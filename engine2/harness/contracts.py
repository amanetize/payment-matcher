"""Typed contracts for model calls: a name, a version and the JSON shape the answer must have.

The validator covers the small JSON-schema subset these contracts use: type (one or a list),
enum, required, properties and array items. `enforce` decides whether a shape error fails the call
(the harness rule from Phase 6 on) or is only recorded (Phase 1 keeps v1's permissive parsing so
results stay identical to v1; see docs/v2-log.md).
"""

from __future__ import annotations

from dataclasses import dataclass, field

_TYPES = {
    "object": dict, "array": list, "string": str, "boolean": bool, "null": type(None),
    "integer": int, "number": (int, float),
}


def _type_ok(value, t) -> bool:
    names = t if isinstance(t, list) else [t]
    for n in names:
        if n in ("integer", "number") and isinstance(value, bool):
            continue
        if isinstance(value, _TYPES[n]):
            return True
    return False


def validate(value, schema: dict, path: str = "$") -> list[str]:
    errors: list[str] = []
    if "type" in schema and not _type_ok(value, schema["type"]):
        return [f"{path}: expected {schema['type']}, got {type(value).__name__}"]
    if "enum" in schema and value not in schema["enum"]:
        errors.append(f"{path}: {value!r} not in {schema['enum']}")
    if isinstance(value, dict):
        for k in schema.get("required", []):
            if k not in value:
                errors.append(f"{path}.{k}: missing")
        for k, sub in schema.get("properties", {}).items():
            if k in value:
                errors += validate(value[k], sub, f"{path}.{k}")
    if isinstance(value, list) and "items" in schema:
        for i, v in enumerate(value):
            errors += validate(v, schema["items"], f"{path}[{i}]")
    return errors


@dataclass(frozen=True)
class Contract:
    name: str
    version: str
    schema: dict = field(default_factory=lambda: {"type": "object"})
    enforce: bool = True

    def check(self, answer) -> list[str]:
        return validate(answer, self.schema)


# v1 stage 4 jobs, as v1's prompts ask for them (engine/stage4.py).
PAYER_RESOLUTION_V1 = Contract(
    name="payer_resolution", version="v1", enforce=False,
    schema={"type": "object", "required": ["customer_id", "confidence", "reason"],
            "properties": {"customer_id": {"type": ["string", "null"]},
                           "confidence": {"enum": ["high", "medium", "low"]},
                           "reason": {"type": "string"}}})

TIE_BREAK_V1 = Contract(
    name="tie_break", version="v1", enforce=False,
    schema={"type": "object", "required": ["ranking", "distinguishable", "reason"],
            "properties": {"ranking": {"type": "array", "items": {"type": "integer"}},
                           "distinguishable": {"type": "boolean"},
                           "reason": {"type": "string"}}})

STAGE4_V1 = {"payer_resolution": PAYER_RESOLUTION_V1, "tie_break": TIE_BREAK_V1}
